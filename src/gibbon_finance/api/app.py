import os
import threading
from collections.abc import Collection
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Body, Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from gibbon_finance import dashboard
from gibbon_finance.analytics import exposure as analytics_exposure
from gibbon_finance.analytics.market import DividendSummary
from gibbon_finance.api.models import (
    ApiError,
    Candidate,
    Comparison,
    DashboardResponse,
    Distribution,
    DistributionRow,
    Dividends,
    DividendYear,
    ExposureResponse,
    ExposureShare,
    ExposureView,
    FundCandidate,
    FundExposure,
    Goal,
    GoalImageUploaded,
    GoalResponse,
    GoalSettings,
    Health,
    HoldingRow,
    ImportFailure,
    ImportResponse,
    MemberStatus,
    Performance,
    PlanResponse,
    PlanTrade,
    Projection,
    ScopeInfo,
    ScopeResponse,
    StrategiesResponse,
    StrategyDefinition,
    StrategyMember,
    StrategyOverview,
    Summary,
    Trades,
    ValuePoint,
)
from gibbon_finance.core.checks import Check
from gibbon_finance.core.errors import ChecksumError, ParseError, UnsupportedDocumentError
from gibbon_finance.exposure.config import SECTORS, ExposureError, parse_exposure
from gibbon_finance.goals.config import GoalError, parse_goal
from gibbon_finance.goals.images import MAX_IMAGE_BYTES, MEDIA_TYPES, image_path, save_image
from gibbon_finance.ledger.adjustments import AdjustmentsError
from gibbon_finance.ledger.fifo import LedgerError
from gibbon_finance.market.benchmarks import BenchmarksError
from gibbon_finance.market.cache import CacheError
from gibbon_finance.market.securities import SecuritiesError
from gibbon_finance.refresh import refresh
from gibbon_finance.store import StoreConflictError, StoreError
from gibbon_finance.strategies.config import StrategiesError, parse_strategies

# A larger amount to invest is a typo, and would overflow the rounding.
MAX_PLAN_AMOUNT = Decimal("1000000000000")
# The origins a write may come from: the Vite dev server, which `just dev` pins to port 5173.
# A browser always writes through it. A request without an Origin (not a browser) is allowed.
ALLOWED_ORIGINS = frozenset({"http://localhost:5173", "http://127.0.0.1:5173"})

# One import at a time: two would write the same files and ask the network twice.
_import_lock = threading.Lock()
# One goal save at a time: two would each read the other's file as the previous goal.
_goal_lock = threading.Lock()

# No docs pages: they load scripts from a CDN, and nothing here uses them.
app = FastAPI(title="Gibbon Finance", docs_url=None, redoc_url=None, openapi_url=None)
# Only this machine's names: a DNS-rebinding page reaches the API under its own host name.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


def error_response(
    kind: str, message: str, status: int, checks: list[Check] | None = None
) -> JSONResponse:
    body = ApiError(kind=kind, message=message, checks=checks or [])
    return JSONResponse(body.model_dump(mode="json"), status_code=status)


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}


def _data_dir() -> Path:
    return Path(os.environ.get("GIBBON_FINANCE_DATA_DIR", "data"))


def _from[M: BaseModel](model: type[M], item: object) -> M:
    """The response model of a result: its fields by name. The model rounds the money."""
    return model.model_validate(item, from_attributes=True)


def _optional[M: BaseModel](model: type[M], item: object | None) -> M | None:
    return None if item is None else _from(model, item)


def _dividends(summary: DividendSummary | None) -> Dividends | None:
    if summary is None:
        return None
    return Dividends(
        total=summary.total,
        per_year=[
            DividendYear(year=year, amount=amount) for year, amount in summary.per_year.items()
        ],
        not_converted_count=summary.not_converted_count,
        uncertain_count=summary.uncertain_count,
    )


def _exposure_view(item: analytics_exposure.ExposureView) -> ExposureView:
    return ExposureView(
        slices=[_from(DistributionRow, row) for row in item.slices],
        oldest_as_of=item.oldest_as_of,
        covered_pct=item.covered_pct,
        missing_count=len(item.missing_isins),
    )


def _strategy(view: dashboard.StrategyView) -> StrategyOverview:
    return StrategyOverview(
        id=view.strategy.id,
        name=view.strategy.name,
        band_pp=view.strategy.band_pp,
        market_value=view.market_value,
        weight_pct=view.weight_pct,
        cost=view.cost,
        gain=view.gain,
        gain_pct=view.gain_pct,
        countries=_exposure_view(view.countries),
        sectors=_exposure_view(view.sectors),
        unavailable=view.status.unavailable,
        needs_rebalancing=view.status.needs_rebalancing,
        valued_from=view.valued_from,
        to_band=view.to_band,
        exact=view.exact,
        members=[_from(MemberStatus, member) for member in view.status.members],
    )


class ForbiddenWrite(Exception):
    pass


def _media_type(request: Request) -> str:
    return request.headers.get("content-type", "").split(";")[0].strip().lower()


def _local_write(request: Request, media_types: Collection[str]) -> None:
    """Refuse a write that another web page could make a browser send: it must be of a type that
    needs a preflight (which this API never allows) and, with an Origin, come from the dev
    server."""
    origin = request.headers.get("origin")
    if _media_type(request) not in media_types or (
        origin is not None and origin not in ALLOWED_ORIGINS
    ):
        raise ForbiddenWrite


def _local_json_write(request: Request) -> None:
    _local_write(request, ("application/json",))


def _local_image_write(request: Request) -> None:
    _local_write(request, MEDIA_TYPES.values())


# The write guard also keeps another web page from starting a price fetch.
@app.post("/api/import", response_model=ImportResponse, dependencies=[Depends(_local_json_write)])
def post_import() -> ImportResponse:
    """Import the PDFs of the data folder, then fetch prices. With `GIBBON_FINANCE_DEMO=1` it only
    imports."""
    demo = os.environ.get("GIBBON_FINANCE_DEMO") == "1"
    with _import_lock:
        report = refresh(_data_dir(), demo)
    failures = [
        ImportFailure(file=file, error=error, message=message)
        for file, error, message in report.failures
    ]
    return ImportResponse(**{**vars(report), "failures": failures})


def _editor() -> StrategiesResponse:
    editor = dashboard.load_editor(_data_dir())
    return StrategiesResponse(
        strategies=[
            StrategyDefinition(
                id=item.id,
                name=item.name,
                band_pp=item.band_pp,
                members=[
                    StrategyMember(isin=member.isin, target_pct=member.target_pct)
                    for member in item.members
                ],
            )
            for item in editor.strategies
        ],
        candidates=[
            Candidate(
                isin=item.isin,
                name=item.name,
                held=item.held,
                member_of=item.member_of,
                problem=item.problem,
            )
            for item in editor.candidates
        ],
        problems=editor.problems,
    )


@app.get("/api/strategies", response_model=StrategiesResponse)
def get_strategies() -> StrategiesResponse:
    return _editor()


@app.put(
    "/api/strategies",
    response_model=StrategiesResponse,
    dependencies=[Depends(_local_json_write)],
)
def put_strategies(body: Annotated[Any, Body()]) -> StrategiesResponse:
    """Replace data/strategies.json with the body's `strategies`, all checked first."""
    data = {"version": 1, **body} if isinstance(body, dict) else body
    dashboard.save_strategies(_data_dir(), parse_strategies(data))
    return _editor()


def _exposure_editor() -> ExposureResponse:
    editor = dashboard.load_exposure(_data_dir())
    return ExposureResponse(
        funds=[
            FundExposure(
                isin=fund.isin,
                as_of=fund.as_of,
                countries=[ExposureShare(name=s.name, pct=s.pct) for s in fund.countries],
                sectors=[ExposureShare(name=s.name, pct=s.pct) for s in fund.sectors],
            )
            for fund in editor.funds
        ],
        candidates=[
            FundCandidate(isin=item.isin, name=item.name, held=item.held)
            for item in editor.candidates
        ],
        sector_names=list(SECTORS),
    )


@app.get("/api/exposure", response_model=ExposureResponse)
def get_exposure() -> ExposureResponse:
    return _exposure_editor()


@app.put(
    "/api/exposure",
    response_model=ExposureResponse,
    dependencies=[Depends(_local_json_write)],
)
def put_exposure(body: Annotated[Any, Body()]) -> ExposureResponse:
    """Replace data/exposure.json with the body's `funds`, all checked first."""
    data = {"version": 1, **body} if isinstance(body, dict) else body
    dashboard.save_exposure(_data_dir(), parse_exposure(data))
    return _exposure_editor()


def _goal_editor() -> GoalResponse:
    return GoalResponse(goal=_optional(GoalSettings, dashboard.load_goal(_data_dir())))


@app.get("/api/goal", response_model=GoalResponse)
def get_goal() -> GoalResponse:
    return _goal_editor()


@app.put("/api/goal", response_model=GoalResponse, dependencies=[Depends(_local_json_write)])
def put_goal(body: Annotated[Any, Body()]) -> GoalResponse:
    """Replace data/goal.json with the body, all checked first, and drop the pictures it no longer
    lists (and stale unlisted ones)."""
    data = {"version": 1, **body} if isinstance(body, dict) else body
    goal = parse_goal(data)
    with _goal_lock:
        dashboard.save_goal(_data_dir(), goal)
    # Not read back: another save may have replaced the file by now.
    return GoalResponse(goal=_from(GoalSettings, goal))


async def _body_up_to(request: Request, limit: int) -> bytes | None:
    """The raw body, or None when it is longer than `limit`; the rest is then not read."""
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > limit:
        return None
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            return None
    return bytes(data)


@app.post(
    "/api/goal/images",
    response_model=GoalImageUploaded,
    dependencies=[Depends(_local_image_write)],
)
async def post_goal_image(request: Request) -> GoalImageUploaded | JSONResponse:
    """Store one picture, sent as the raw body. It joins the goal with the next `PUT /api/goal`."""
    refused = (
        "Upload a PNG, JPEG or WebP picture of at most 5 MB. "
        "The content must match the file extension."
    )
    data = await _body_up_to(request, MAX_IMAGE_BYTES)
    if data is None:
        return error_response("invalid_file", refused, 400)
    try:
        folder = dashboard.goal_images_dir(_data_dir())
        name = save_image(folder, data, _media_type(request))
    except GoalError:
        return error_response("invalid_file", refused, 400)
    return GoalImageUploaded(name=name)


@app.get("/api/goal/images/{name}", response_model=None)
def get_goal_image(name: str) -> FileResponse | JSONResponse:
    path = image_path(dashboard.goal_images_dir(_data_dir()), name)
    if path is None:
        return error_response("not_found", "There is no such picture.", 404)
    return FileResponse(
        path,
        media_type=MEDIA_TYPES[path.suffix.removeprefix(".")],
        headers={"X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/scope/{scope_id}", response_model=ScopeResponse)
def get_scope(scope_id: str) -> ScopeResponse | JSONResponse:
    result = dashboard.load_scope(_data_dir(), scope_id)
    if result is None:
        return error_response("not_found", "There is no such scope.", 404)
    return ScopeResponse(
        scope=_from(ScopeInfo, result.scope),
        history=[_from(ValuePoint, point) for point in result.history],
        performance=_optional(Performance, result.performance),
        comparison=_optional(Comparison, result.comparison),
        projection=_optional(Projection, result.projection),
        share_pct=result.share_pct,
        goal_error=result.goal_error,
        benchmark_error=result.benchmark_error,
    )


@app.get("/api/strategy/{strategy_id}/plan", response_model=PlanResponse)
def get_plan(
    strategy_id: str,
    mode: Literal["buy", "sell"] = "buy",
    amount: Annotated[Decimal | None, Query(ge=0, le=MAX_PLAN_AMOUNT)] = None,
    target: Literal["band", "exact"] = "band",
) -> PlanResponse | JSONResponse:
    result = dashboard.load_plan(_data_dir(), strategy_id, mode, amount, target)
    if result is None:
        return error_response("not_found", "There is no such strategy.", 404)
    plan = result.plan
    return PlanResponse(
        unavailable=result.unavailable,
        amount=result.amount,
        trades=[_from(PlanTrade, trade) for trade in ([] if plan is None else plan.trades)],
        cash_in=Decimal("0") if plan is None else plan.cash_in,
        cash_out=Decimal("0") if plan is None else plan.cash_out,
    )


@app.get("/api/dashboard", response_model=DashboardResponse)
def get_dashboard() -> DashboardResponse:
    """Everything the dashboard shows. Money and percentages are rounded to 0.01 here, so the
    UI prints what it receives. The data folder is GIBBON_FINANCE_DATA_DIR (default `data`)."""
    result = dashboard.load(_data_dir())
    report = result.health
    return DashboardResponse(
        empty=result.empty,
        summary=_optional(Summary, result.summary),
        history=[_from(ValuePoint, point) for point in result.history],
        holdings=[
            _from(HoldingRow, {**asdict(row), "strategy_id": result.strategy_of.get(row.isin)})
            for row in result.holdings
        ],
        distribution=Distribution(
            **{
                name: [_from(DistributionRow, row) for row in result.distribution.get(name, [])]
                for name in Distribution.model_fields
            }
        ),
        dividends=_dividends(result.dividends),
        performance=_optional(Performance, result.performance),
        trades=_optional(Trades, result.trades),
        comparison=_optional(Comparison, result.comparison),
        goal=_optional(Goal, result.goal),
        projection=_optional(Projection, result.projection),
        goal_error=result.goal_error,
        benchmark_error=result.benchmark_error,
        strategies=[_strategy(view) for view in result.strategies],
        strategies_error=result.strategies_error,
        exposure_error=result.exposure_error,
        scopes=[_from(ScopeInfo, item) for item in result.scopes],
        health=Health(
            verdict=report.verdict,
            reason=report.no_evidence_code,
            sells=report.sells,
            sells_exact=report.sells_exact,
            sells_tolerance=report.sells_tolerance,
            sells_mismatched=report.sells_mismatched,
            sells_unverified=report.sells_no_ing_figure,
            sells_uncovered=report.sells_uncovered,
            statements=report.statements,
            positions_matched=report.positions_matched,
            positions_mismatched=report.positions_mismatched,
        ),
    )


@app.exception_handler(StoreError)
@app.exception_handler(StoreConflictError)
@app.exception_handler(LedgerError)
@app.exception_handler(AdjustmentsError)
@app.exception_handler(SecuritiesError)
@app.exception_handler(BenchmarksError)
@app.exception_handler(CacheError)
async def data_failed(request: Request, exc: Exception) -> JSONResponse:
    return error_response("data_error", str(exc), 500)


@app.exception_handler(StrategiesError)
@app.exception_handler(ExposureError)
@app.exception_handler(GoalError)
async def invalid_config(request: Request, exc: Exception) -> JSONResponse:
    return error_response("invalid_config", str(exc), 422)


@app.exception_handler(ForbiddenWrite)
async def forbidden(request: Request, exc: ForbiddenWrite) -> JSONResponse:
    return error_response("forbidden", "Only this app on this machine may write.", 403)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    # The field names only: the default answer would echo what was sent.
    fields = ", ".join(str(error["loc"][-1]) for error in exc.errors())
    return error_response("invalid_config", f"Invalid request: {fields}", 422)


@app.exception_handler(UnsupportedDocumentError)
async def unsupported_document(request: Request, exc: UnsupportedDocumentError) -> JSONResponse:
    return error_response("unsupported_document", str(exc), 422)


@app.exception_handler(ChecksumError)
async def checksum_mismatch(request: Request, exc: ChecksumError) -> JSONResponse:
    return error_response("checksum_mismatch", str(exc), 422, exc.checks)


@app.exception_handler(ParseError)
async def parse_failed(request: Request, exc: ParseError) -> JSONResponse:
    return error_response("parse_error", str(exc), 422)
