import json
import os
import re
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from gibbon_finance import dashboard
from gibbon_finance import refresh as refresh_module
from gibbon_finance.api.app import app
from gibbon_finance.goals.config import parse_goal
from gibbon_finance.modules.ing import pdf as pdf_module
from gibbon_finance.refresh import FetchResult
from gibbon_finance.store import read_events, write_events

FIXTURES = Path(__file__).parent / "fixtures" / "ing"
DEMO = Path(__file__).parent / "fixtures" / "demo"
client = TestClient(app, base_url="http://localhost")


def read_fixture(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")


def use_text(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    # Replace the PDF reader, so the API test runs on fixture text and needs no real PDF.
    monkeypatch.setattr(pdf_module, "extract_text", lambda pdf: text)


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


EVENTS_HEADER = (
    "event_id,type,date,time,isin,name,qty,price,gross_amount,fee,kapst,soli,withholding_tax,"
    "net_amount,currency,venue,realized_gain_ing,source_module,source_file\n"
)


def test_dashboard_on_the_demo_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(DEMO))

    response = client.get("/api/dashboard")

    assert response.status_code == 200
    body = response.json()
    assert body["empty"] is False
    assert body["health"]["verdict"] == "passed"
    assert len(body["history"]) == 24  # 23 statements and one point from the prices
    assert len(body["holdings"]) == body["summary"]["positions"]
    # Money and percentages are rounded to cents by the API. Quantities keep their precision.
    money = re.compile(r"^-?\d+\.\d{2}$")
    summary = body["summary"]
    for key in ("market_value", "cost", "gain", "gain_pct", "realised"):
        assert money.match(summary[key]), key
    for point in body["history"]:
        assert money.match(point["market_value"]) and money.match(point["cost"])
    for row in body["holdings"]:
        for key in ("cost", "market_value", "gain", "gain_pct", "weight_pct"):
            assert row[key] is None or money.match(row[key]), key
    assert set(body["distribution"]) == {
        "position",
        "sector",
        "region",
        "asset_class",
        "currency",
        "strategy",
    }
    for rows in body["distribution"].values():
        for row in rows:
            assert money.match(row["value"]) and money.match(row["weight_pct"])


def test_dashboard_market_fields_on_the_demo_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(DEMO))

    body = client.get("/api/dashboard").json()

    summary = body["summary"]
    assert summary["positions_priced"] == 5
    assert summary["price_date"] == "2026-10-30"
    assert summary["statement_date"] == "2026-09-30"
    assert {row["value_source"] for row in body["holdings"]} == {"price", "statement"}
    dividends = body["dividends"]
    assert re.match(r"^\d+\.\d{2}$", dividends["total"])
    assert [item["year"] for item in dividends["per_year"]] == sorted(
        item["year"] for item in dividends["per_year"]
    )
    assert dividends["not_converted_count"] == 18
    assert dividends["uncertain_count"] == 0


def _percentages(node: object, path: str = "") -> list[tuple[str, object]]:
    """Every field named `*_pct` or `*_pp` in a JSON body, with its path."""
    found: list[tuple[str, object]] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key.endswith(("_pct", "_pp")):
                found.append((f"{path}.{key}", value))
            else:
                found += _percentages(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found += _percentages(value, f"{path}[{index}]")
    return found


def test_dashboard_performance_and_trades_are_rounded_to_cents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(DEMO))

    body = client.get("/api/dashboard").json()

    performance, trades = body["performance"], body["trades"]
    assert performance["with_dividends"] is not None
    assert [row["year"] for row in performance["without_dividends"]["per_year"]] == list(
        range(2021, 2027)
    )
    assert trades["realised_count"] == 6
    money = re.compile(r"^-?\d+\.\d{2}$")
    figures = _percentages(performance) + _percentages(trades)
    assert len(figures) > 50
    for path, value in figures:
        assert value is None or money.match(value), path
    for row in trades["realised"]["absolute"]["best"]:
        assert all(money.match(row[key]) for key in ("cost", "value", "gain"))
        assert isinstance(row["held_days"], int)


def test_dashboard_trades_carry_their_dividends(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(DEMO))

    trades = client.get("/api/dashboard").json()["trades"]

    ranking = trades["realised_with_dividends"]["absolute"]
    rows = {row["name"]: row for row in [*ranking["best"], *ranking["worst"]]}
    health = rows["Demo Health Corp"]
    assert (health["gain"], health["dividends"], health["gain_with_dividends"]) == (
        "956.47",
        "300.00",
        "1256.47",
    )
    # No ticker in the demo map: unknown, and the price gain counts.
    bank = rows["Demo Bank AG"]
    assert bank["dividends"] is None
    assert bank["gain_with_dividends"] == bank["gain"]
    assert trades["realised_without_dividend_data"] == 5
    assert trades["open_without_dividend_data"] == 3


def test_dashboard_comparison_is_rounded_to_cents(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(DEMO))

    comparison = client.get("/api/dashboard").json()["comparison"]

    assert [item["ticker"] for item in comparison["benchmarks"]] == ["DEMIDX.DE", "DEMBIG.DE"]
    money = re.compile(r"^-?\d+\.\d{2}$")
    figures = _percentages(comparison)
    assert len(figures) == 12
    for path, value in figures:
        assert value is None or money.match(value), path
    index = comparison["benchmarks"][0]
    assert index["unavailable"] is None
    assert len(index["series"]) == len(comparison["mine_series"]) > 1
    assert index["series"][0]["date"] == comparison["mine_series"][0]["date"]
    amounts = [
        comparison["mine_value"],
        index["final_value"],
        *(point["value"] for point in index["series"] + comparison["mine_series"]),
        *(index["with_dividends"][key] for key in ("total", "mine_total", "total_diff")),
    ]
    assert all(money.match(amount) for amount in amounts)


def test_dashboard_without_benchmarks_has_no_comparison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "benchmarks.csv").unlink()
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path / "demo"))

    assert client.get("/api/dashboard").json()["comparison"] is None


def test_a_broken_benchmarks_file_is_reported_and_the_rest_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "benchmarks.csv").write_text("wrong,header\n", encoding="utf-8")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path / "demo"))

    response = client.get("/api/dashboard")
    scope = client.get("/api/scope/depot")

    assert response.status_code == 200
    body = response.json()
    assert body["holdings"]
    assert body["comparison"] is None
    assert body["benchmark_error"] == "data/benchmarks.csv: Unexpected header"
    assert scope.status_code == 200
    assert scope.json()["benchmark_error"] == body["benchmark_error"]


def test_a_broken_benchmark_cache_is_reported_and_the_rest_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "market" / "prices" / "DEMIDX.DE.csv").write_text("wrong\n")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path / "demo"))

    response = client.get("/api/dashboard")

    assert response.status_code == 200
    body = response.json()
    assert body["holdings"]
    assert body["comparison"] is None
    assert "DEMIDX.DE" in body["benchmark_error"]


def test_working_benchmarks_have_no_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    demo_copy(tmp_path, monkeypatch)

    body = client.get("/api/dashboard").json()

    assert body["comparison"] is not None
    assert body["benchmark_error"] is None


def test_dashboard_on_an_empty_folder_has_no_performance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    body = client.get("/api/dashboard").json()

    assert body["performance"] is None
    assert body["trades"] is None
    assert body["comparison"] is None


def test_dashboard_without_a_cache_has_no_dividends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(DEMO, tmp_path / "demo", ignore=shutil.ignore_patterns("market"))
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path / "demo"))

    body = client.get("/api/dashboard").json()

    assert body["dividends"] is None
    assert body["summary"]["positions_priced"] == 0
    assert body["summary"]["price_date"] is None


def test_a_broken_securities_file_is_a_data_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "securities.csv").write_text("wrong,header\n", encoding="utf-8")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path / "demo"))

    response = client.get("/api/dashboard")

    assert response.status_code == 500
    assert response.json()["kind"] == "data_error"
    assert "Unexpected header" in response.json()["message"]


def test_dashboard_rounds_half_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Cost 1560.00, value 1800.00: 240 / 1560 = 15.3846...%, printed as 15.38.
    (tmp_path / "raw" / "ing" / "auszug").mkdir(parents=True)
    (tmp_path / "events.csv").write_text(
        EVENTS_HEADER
        + "b1,buy,2024-01-10,,USEXAMPLE049,Test,10,100,1000.00,5.00,0,0,0,1005.00,EUR,,,t,t.csv\n"
        + "b2,buy,2024-02-10,,USEXAMPLE049,Test,5,110,550.00,5.00,0,0,0,555.00,EUR,,,t,t.csv\n",
        encoding="utf-8",
    )
    statement = (
        '{"statement_id":"t:1","date":"2024-12-31","source_module":"t","source_file":"s.json",'
        '"positions":[{"isin":"USEXAMPLE049","name":"Test","qty":"15","currency":"EUR",'
        '"price":null,"market_value":"1800.00"}]}'
    )
    (tmp_path / "raw" / "ing" / "auszug" / "s.json").write_text(statement, encoding="utf-8")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    body = client.get("/api/dashboard").json()

    assert body["summary"]["gain"] == "240.00"
    assert body["summary"]["gain_pct"] == "15.38"
    assert body["holdings"][0]["gain_pct"] == "15.38"
    assert body["holdings"][0]["qty"] == "15"


def test_dashboard_on_an_empty_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    response = client.get("/api/dashboard")

    assert response.status_code == 200
    assert response.json()["empty"] is True
    assert response.json()["summary"] is None
    assert response.json()["health"]["verdict"] == "no_evidence"


def test_broken_events_file_is_data_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "events.csv").write_text("not,the,header\n", encoding="utf-8")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    response = client.get("/api/dashboard")

    assert response.status_code == 500
    assert response.json()["kind"] == "data_error"
    assert "Unexpected header" in response.json()["message"]


def test_invalid_statement_json_is_a_structured_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "raw" / "ing" / "auszug"
    folder.mkdir(parents=True)
    (folder / "bad.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    response = client.get("/api/dashboard")

    assert response.status_code == 422
    assert response.json()["kind"] == "parse_error"
    assert "bad.json" in response.json()["message"]


def test_dashboard_sends_null_for_an_untrusted_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 5 units recorded, 10 on the statement: the cost and the gain are unknown, not 700.00.
    (tmp_path / "raw" / "ing" / "auszug").mkdir(parents=True)
    (tmp_path / "events.csv").write_text(
        EVENTS_HEADER
        + "b1,buy,2024-01-10,,USEXAMPLE049,Test,5,100,500.00,0,0,0,0,500.00,EUR,,,t,t.csv\n",
        encoding="utf-8",
    )
    statement = (
        '{"statement_id":"t:1","date":"2024-12-31","source_module":"t","source_file":"s.json",'
        '"positions":[{"isin":"USEXAMPLE049","name":"Test","qty":"10","currency":"EUR",'
        '"price":null,"market_value":"1200.00"}]}'
    )
    (tmp_path / "raw" / "ing" / "auszug" / "s.json").write_text(statement, encoding="utf-8")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    body = client.get("/api/dashboard").json()

    assert body["summary"]["market_value"] == "1200.00"
    assert body["summary"]["cost"] is None
    assert body["summary"]["gain"] is None
    assert body["history"][0]["cost"] is None
    assert body["holdings"][0]["gain"] is None


def test_dashboard_goal_and_projection_are_rounded_to_cents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(DEMO))

    body = client.get("/api/dashboard").json()

    goal, projection = body["goal"], body["projection"]
    money = re.compile(r"^-?\d+\.\d{2}$")
    figures = _percentages(goal) + _percentages(projection)
    assert len(figures) == 5
    for path, value in figures:
        assert value is None or money.match(value), path
    assert (goal["image_count"], goal["image_index"]) == (3, 0)
    assert goal["image"] == f"{1:032x}.png"
    assert goal["next_image_amount"] == "75000.00"
    assert projection["unavailable"] is None
    assert projection["rate_source"] == "years"
    assert [item["name"] for item in projection["scenarios"]] == [
        "pessimistic",
        "base",
        "optimistic",
    ]
    amounts = [projection["start_value"], projection["monthly"], projection["target"]]
    for scenario in projection["scenarios"]:
        assert len(scenario["points"]) == projection["horizon_years"] + 1
        amounts += [point["value"] for point in scenario["points"]]
        amounts += [point["real_value"] for point in scenario["points"]]
    assert all(money.match(amount) for amount in amounts)


def test_dashboard_without_a_goal_has_no_goal_or_projection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "goal.json").unlink()
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path / "demo"))

    body = client.get("/api/dashboard").json()

    assert body["goal"] is None
    assert body["projection"] is None


def test_a_broken_goal_file_is_reported_without_its_values_and_the_rest_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    content = {"version": 1, "target": "777", "years": 99}
    (tmp_path / "demo" / "goal.json").write_text(json.dumps(content), encoding="utf-8")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path / "demo"))

    response = client.get("/api/dashboard")

    body = response.json()
    assert response.status_code == 200
    assert body["goal_error"].startswith("data/goal.json: years:")
    assert "99" not in body["goal_error"]
    assert "777" not in body["goal_error"]
    assert body["goal"] is None and body["projection"] is None
    assert body["summary"] is not None


def demo_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "demo"
    shutil.copytree(DEMO, folder)
    (folder / "strategies.json").unlink(missing_ok=True)
    (folder / "exposure.json").unlink(missing_ok=True)
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(folder))
    return folder


ETF_ISIN = "XX0DEMOWRLD1"
STOCK_ISIN = "XX0DEMOHLTH5"


def body(isin: str = ETF_ISIN, pct: str = "100") -> dict:
    member = {"isin": isin, "target_pct": pct}
    return {"strategies": [{"id": "core", "name": "Core", "band_pp": "5", "members": [member]}]}


def test_strategies_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    empty = client.get("/api/strategies").json()
    assert empty["strategies"] == [] and empty["problems"] == []
    assert ETF_ISIN in [item["isin"] for item in empty["candidates"]]
    assert STOCK_ISIN not in [item["isin"] for item in empty["candidates"]]

    saved = client.put("/api/strategies", json=body(), headers={"Origin": "http://localhost:5173"})

    assert saved.status_code == 200
    assert saved.json()["strategies"] == body()["strategies"]
    assert (folder / "strategies.json").exists()
    dash = client.get("/api/dashboard").json()
    assert dash["strategies"][0]["name"] == "Core"
    assert dash["strategies"][0]["to_band"] == "0.00"
    assert dash["strategies_error"] is None
    assert [item["id"] for item in dash["scopes"]] == ["depot", "no-stocks", "strategy:core"]
    ids = {row["isin"]: row["strategy_id"] for row in dash["holdings"]}
    assert ids[ETF_ISIN] == "core" and ids[STOCK_ISIN] is None
    assert [row["label"] for row in dash["distribution"]["strategy"]][0]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (body(pct="99"), "add up to exactly 100"),
        (body(isin=STOCK_ISIN), "asset_class in securities.csv is not ETF"),
        ({}, "strategies: Field required"),
        ([], "valid dictionary"),
    ],
)
def test_an_invalid_write_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: object, message: str
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)

    response = client.put("/api/strategies", json=payload)

    assert response.status_code == 422
    assert response.json()["kind"] == "invalid_config"
    assert message in response.json()["message"]
    assert not (folder / "strategies.json").exists()


def test_a_body_that_is_not_json_is_invalid_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    demo_copy(tmp_path, monkeypatch)

    response = client.put(
        "/api/strategies", content=b"{", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422
    assert response.json()["kind"] == "invalid_config"


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "text/plain"},
        {"Content-Type": "application/x-www-form-urlencoded"},
        {"Content-Type": "application/json", "Origin": "https://example.com"},
        {"Content-Type": "application/json", "Origin": "http://localhost.example.com"},
        {"Content-Type": "application/json", "Origin": "null"},
        {"Content-Type": "application/json", "Origin": "http://localhost:3000"},
        {"Content-Type": "application/json", "Origin": "http://localhost"},
    ],
)
def test_a_write_from_elsewhere_is_forbidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, headers: dict[str, str]
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)

    response = client.put("/api/strategies", content=json.dumps(body()), headers=headers)

    assert response.status_code == 403
    assert response.json()["kind"] == "forbidden"
    assert not (folder / "strategies.json").exists()


def test_a_foreign_host_is_refused() -> None:
    response = client.get("/api/dashboard", headers={"host": "evil.example:8000"})

    assert response.status_code == 400


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_the_docs_pages_are_off(path: str) -> None:
    assert client.get(path).status_code == 404


def test_a_broken_strategies_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    (folder / "strategies.json").write_text("{", encoding="utf-8")

    editor = client.get("/api/strategies")
    dash = client.get("/api/dashboard")

    assert editor.status_code == 422 and editor.json()["kind"] == "invalid_config"
    assert dash.status_code == 200
    assert "Invalid JSON" in dash.json()["strategies_error"]


def test_scope_figures_are_rounded_strings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    demo_copy(tmp_path, monkeypatch)
    client.put("/api/strategies", json=body())

    scoped = client.get("/api/scope/strategy:core").json()
    depot = client.get("/api/scope/depot").json()
    dash = client.get("/api/dashboard").json()

    assert scoped["scope"]["label"] == "Core"
    money = re.compile(r"^-?\d+\.\d{2}$")
    assert all(money.match(point["market_value"]) for point in scoped["history"])
    assert all(
        money.match(point["without_dividends"]) for point in scoped["performance"]["twr_index"]
    )
    assert depot["performance"] == dash["performance"]
    assert depot["comparison"] == dash["comparison"]
    assert depot["history"] == dash["history"]


@pytest.mark.parametrize("url", ["/api/scope/strategy:none", "/api/strategy/none/plan"])
def test_unknown_ids_are_not_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    demo_copy(tmp_path, monkeypatch)

    response = client.get(url)

    assert response.status_code == 404
    assert response.json()["kind"] == "not_found"


def test_a_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    demo_copy(tmp_path, monkeypatch)
    client.put("/api/strategies", json=body())

    plan = client.get("/api/strategy/core/plan?mode=buy&amount=100").json()

    assert plan["amount"] == "100.00" and plan["cash_in"] == "100.00"
    assert [(t["side"], t["amount"], t["after_pct"]) for t in plan["trades"]] == [
        ("buy", "100.00", "100.00")
    ]


@pytest.mark.parametrize("query", ["amount=-1", "amount=NaN", "amount=1e20", "mode=hold"])
def test_a_bad_plan_request_does_not_echo_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, query: str
) -> None:
    demo_copy(tmp_path, monkeypatch)

    response = client.get(f"/api/strategy/core/plan?{query}")

    assert response.status_code == 422
    assert response.json()["message"] in ("Invalid request: amount", "Invalid request: mode")


def exposure_body(sector: str = "Energy") -> dict:
    fund = {
        "isin": ETF_ISIN,
        "as_of": "2026-09-30",
        "countries": [{"name": "Japan", "pct": "12.5"}],
        "sectors": [{"name": sector, "pct": "100"}],
    }
    return {"funds": [fund]}


def test_exposure_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    demo_copy(tmp_path, monkeypatch)

    before = client.get("/api/exposure").json()
    saved = client.put("/api/exposure", json=exposure_body())

    assert before["funds"] == []
    assert ETF_ISIN in [item["isin"] for item in before["candidates"]]
    assert "Information Technology" in before["sector_names"]
    assert saved.status_code == 200
    assert saved.json()["funds"] == exposure_body()["funds"]
    assert client.get("/api/exposure").json() == saved.json()


def test_a_bad_exposure_body_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)

    response = client.put("/api/exposure", json=exposure_body(sector="Banks"))

    assert response.status_code == 422
    assert response.json()["kind"] == "invalid_config"
    assert "Banks" not in response.text
    assert not (folder / "exposure.json").exists()


def test_an_exposure_write_from_elsewhere_is_forbidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    headers = {"Content-Type": "application/json", "Origin": "http://example.com"}

    response = client.put("/api/exposure", content=json.dumps(exposure_body()), headers=headers)

    assert response.status_code == 403
    assert not (folder / "exposure.json").exists()


def test_a_broken_exposure_file_is_not_offered_for_editing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    (folder / "exposure.json").write_text("{", encoding="utf-8")

    assert client.get("/api/exposure").status_code == 422
    assert client.get("/api/dashboard").json()["exposure_error"] is not None


def test_demo_strategies_show_their_exposure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(DEMO))

    body_ = client.get("/api/dashboard").json()

    core, safety = body_["strategies"]
    for view in (core["countries"], core["sectors"]):
        assert view["oldest_as_of"] == "2026-06-30"
        assert view["missing_count"] == 0
        assert len(view["slices"]) <= 8
        assert view["slices"][-1]["label"] == "Other"
    # The bonds have countries and no sectors.
    assert safety["countries"]["missing_count"] == 0
    assert [row["label"] for row in safety["sectors"]["slices"]] == ["No data"]


PNG = b"\x89PNG\r\n\x1a\n" + b"picture"


def goal_body(*images: str, target: str = "5000") -> dict:
    return {
        "target": target,
        "target_date": "2040-12-31",
        "rate_pct": None,
        "monthly": "100",
        "years": 10,
        "inflation_pct": "2",
        "images": list(images),
    }


def upload(data: bytes = PNG, media_type: str = "image/png", origin: str | None = None) -> Response:
    headers = {"Content-Type": media_type}
    if origin is not None:
        headers["Origin"] = origin
    return client.post("/api/goal/images", content=data, headers=headers)


def test_goal_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    demo_copy(tmp_path, monkeypatch)
    name = upload().json()["name"]

    saved = client.put("/api/goal", json=goal_body(name))

    assert saved.status_code == 200
    assert saved.json() == {"goal": goal_body(name)}
    assert client.get("/api/goal").json() == saved.json()


def test_the_largest_goal_still_gives_a_dashboard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    demo_copy(tmp_path, monkeypatch)
    body = {
        **goal_body(),
        "target": "1000000000000",
        "monthly": "10000000",
        "rate_pct": "100",
        "years": 50,
    }

    saved = client.put("/api/goal", json=body)
    dashboard = client.get("/api/dashboard")

    assert saved.status_code == 200
    assert dashboard.status_code == 200
    assert dashboard.json()["goal_error"] is None


@pytest.mark.parametrize(("key", "value"), [("monthly", "10000001"), ("target", "1000000000001")])
def test_a_goal_above_the_bounds_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str, value: str
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    before = (folder / "goal.json").read_bytes()

    response = client.put("/api/goal", json={**goal_body(), key: value})

    assert response.status_code == 422
    assert response.json()["kind"] == "invalid_config"
    assert (folder / "goal.json").read_bytes() == before


def test_no_goal_file_is_a_null_goal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    assert client.get("/api/goal").json() == {"goal": None}


def test_a_broken_goal_file_is_not_offered_for_editing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "goal.json").write_text("{", encoding="utf-8")
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    response = client.get("/api/goal")

    assert response.status_code == 422
    assert response.json()["kind"] == "invalid_config"


@pytest.mark.parametrize(
    "content",
    [{"years": 5}, goal_body(f"{9:032x}.png"), goal_body("../strategies.json"), ["x"]],
)
def test_a_bad_goal_body_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: object
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    before = (folder / "goal.json").read_bytes()
    pictures = sorted((folder / "goal-images").iterdir())

    response = client.put("/api/goal", json=content)

    assert response.status_code == 422
    assert response.json()["kind"] == "invalid_config"
    assert (folder / "goal.json").read_bytes() == before
    assert sorted((folder / "goal-images").iterdir()) == pictures


def test_a_goal_write_from_elsewhere_is_forbidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    before = (folder / "goal.json").read_bytes()
    headers = {"Content-Type": "application/json", "Origin": "http://example.com"}

    response = client.put("/api/goal", content=json.dumps(goal_body()), headers=headers)

    assert response.status_code == 403
    assert (folder / "goal.json").read_bytes() == before


def test_an_uploaded_picture_is_served_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    response = upload(origin="http://localhost:5173")

    assert response.status_code == 200
    name = response.json()["name"]
    assert re.fullmatch(r"[0-9a-f]{32}\.png", name)
    served = client.get(f"/api/goal/images/{name}")
    assert served.content == PNG
    assert served.headers["content-type"] == "image/png"
    assert served.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "data", [b"hello", PNG + b"0" * (5 * 1024 * 1024)], ids=["not a picture", "over 5 MB"]
)
def test_a_refused_upload_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, data: bytes
) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    response = upload(data)

    assert response.status_code == 400
    assert response.json()["kind"] == "invalid_file"
    assert "must match the file extension" in response.json()["message"]
    assert not (tmp_path / "goal-images").exists()


def test_an_oversized_upload_without_a_length_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))
    chunks = [PNG] + [b"0" * (1024 * 1024)] * 6

    response = client.post(
        "/api/goal/images", content=iter(chunks), headers={"Content-Type": "image/png"}
    )

    assert response.status_code == 400
    assert not (tmp_path / "goal-images").exists()


@pytest.mark.parametrize(
    ("media_type", "origin"),
    [
        ("multipart/form-data; boundary=x", None),
        ("text/plain", None),
        ("image/svg+xml", None),
        ("image/png", "http://example.com"),
    ],
)
def test_an_upload_another_page_could_send_is_forbidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, media_type: str, origin: str | None
) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))

    response = upload(media_type=media_type, origin=origin)

    assert response.status_code == 403
    assert not (tmp_path / "goal-images").exists()


@pytest.mark.parametrize("name", ["..%2Fgoal.json", "goal.json", f"{9:032x}.png"])
def test_only_an_existing_picture_is_served(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    demo_copy(tmp_path, monkeypatch)

    assert client.get(f"/api/goal/images/{name}").status_code == 404


def test_saving_keeps_a_fresh_upload_the_goal_does_not_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The other tab's upload: not listed yet, but only seconds old.
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))
    kept, other_tab = upload().json()["name"], upload().json()["name"]

    assert client.put("/api/goal", json=goal_body(kept)).status_code == 200

    assert client.get(f"/api/goal/images/{kept}").status_code == 200
    assert client.get(f"/api/goal/images/{other_tab}").status_code == 200


def test_saving_removes_a_picture_the_goal_dropped_and_an_old_unlisted_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))
    kept, dropped, abandoned = (upload().json()["name"] for _ in range(3))
    assert client.put("/api/goal", json=goal_body(kept, dropped)).status_code == 200
    then = time.time() - 25 * 3600
    os.utime(tmp_path / "goal-images" / abandoned, (then, then))

    assert client.put("/api/goal", json=goal_body(kept)).status_code == 200

    assert client.get(f"/api/goal/images/{kept}").status_code == 200
    assert client.get(f"/api/goal/images/{dropped}").status_code == 404
    assert client.get(f"/api/goal/images/{abandoned}").status_code == 404


def test_a_leftover_goal_toml_shows_on_the_dashboard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    (folder / "goal.json").unlink()
    (folder / "goal.toml").write_text("target = 5\n", encoding="utf-8")

    body = client.get("/api/dashboard").json()

    assert body["goal_error"] == (
        "data/goal.toml is no longer read. Enter the goal on Config → Goal."
    )


def import_folder_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str | None = None
) -> list[Path]:
    """Point the app at tmp_path, with one fake PDF if a text is given. Replaces the price fetch,
    so no test goes online, and returns the list of its calls."""
    calls: list[Path] = []

    def fake_fetch(data_dir: Path) -> FetchResult:
        calls.append(data_dir)
        return FetchResult(ok=1, failed=["BBB.DE"])

    monkeypatch.setattr(refresh_module, "_run_fetch", fake_fetch)
    monkeypatch.setenv("GIBBON_FINANCE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("GIBBON_FINANCE_DEMO", raising=False)
    if text is not None:
        (tmp_path / "raw" / "ing").mkdir(parents=True)
        (tmp_path / "raw" / "ing" / "buy.pdf").write_bytes(b"%PDF-fake")
        use_text(monkeypatch, text)
    return calls


def post_import(headers: dict[str, str] | None = None) -> Response:
    headers = headers or {"Content-Type": "application/json"}
    return client.post("/api/import", content="{}", headers=headers)


def test_import_of_an_empty_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = import_folder_with(tmp_path, monkeypatch)

    response = post_import()

    assert response.status_code == 200
    assert response.json() == {
        "files": 0,
        "parsed": 0,
        "failed": 0,
        "added": 0,
        "unchanged": 0,
        "failures": [],
        "securities_added": 0,
        "securities_without_ticker": None,
        "securities_error": None,
        "prices_status": "no_events",
        "prices_ok": 0,
        "prices_failed": [],
        "prices_error": None,
    }
    assert calls == []


def test_import_adds_the_trade_and_fetches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = import_folder_with(tmp_path, monkeypatch, read_fixture("kauf_whole"))

    response = post_import()

    assert response.status_code == 200
    result = response.json()
    assert (result["added"], result["securities_added"]) == (1, 1)
    assert result["prices_status"] == "fetched"
    assert (result["prices_ok"], result["prices_failed"]) == (1, ["BBB.DE"])
    assert calls == [tmp_path]


def test_import_in_demo_mode_only_imports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = import_folder_with(tmp_path, monkeypatch, read_fixture("kauf_whole"))
    monkeypatch.setenv("GIBBON_FINANCE_DEMO", "1")

    response = post_import()

    assert response.status_code == 200
    assert (response.json()["added"], response.json()["prices_status"]) == (1, "disabled")
    assert not (tmp_path / "securities.csv").exists()
    assert calls == []


def test_import_names_a_failed_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = import_folder_with(tmp_path, monkeypatch, "Kontoauszug\nSaldo 1,00 EUR")

    response = post_import()

    assert response.status_code == 200
    (failure,) = response.json()["failures"]
    assert (failure["file"], failure["error"]) == ("buy.pdf", "UnsupportedDocumentError")
    assert failure["message"]
    assert response.json()["prices_status"] == "import_failed"
    assert calls == []


def test_import_with_a_broken_events_file_is_a_data_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = import_folder_with(tmp_path, monkeypatch)
    (tmp_path / "events.csv").write_text("not,the,header\n", encoding="utf-8")

    response = post_import()

    assert response.status_code == 500
    assert response.json()["kind"] == "data_error"
    assert calls == []


def test_import_with_a_conflicting_stored_trade_is_a_data_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = import_folder_with(tmp_path, monkeypatch, read_fixture("kauf_whole"))
    monkeypatch.setenv("GIBBON_FINANCE_DEMO", "1")
    post_import()
    (stored,) = read_events(tmp_path / "events.csv")
    write_events(tmp_path / "events.csv", [stored.model_copy(update={"name": "Another Name"})])
    monkeypatch.delenv("GIBBON_FINANCE_DEMO")

    response = post_import()

    assert response.status_code == 500
    assert response.json()["kind"] == "data_error"
    assert calls == []


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "text/plain"},
        {"Content-Type": "application/json", "Origin": "https://example.com"},
    ],
)
def test_an_import_from_elsewhere_is_forbidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, headers: dict[str, str]
) -> None:
    calls = import_folder_with(tmp_path, monkeypatch, read_fixture("kauf_whole"))

    response = post_import(headers)

    assert response.status_code == 403
    assert response.json()["kind"] == "forbidden"
    assert not (tmp_path / "events.csv").exists()
    assert calls == []


@pytest.mark.parametrize("kind", ["too_long_field", "folder"])
def test_a_benchmark_file_that_cannot_be_read_is_reported_and_the_rest_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    path = folder / "market" / "prices" / "DEMIDX.DE.csv"
    path.unlink()
    if kind == "folder":
        path.mkdir()
    else:
        path.write_text("date,close,currency\n2024-01-02," + "9" * 200_000 + ",EUR\n")

    response = client.get("/api/dashboard")

    assert response.status_code == 200
    body = response.json()
    assert body["holdings"]
    assert body["comparison"] is None
    assert "DEMIDX.DE" in body["benchmark_error"]


def test_a_tiny_goal_target_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = demo_copy(tmp_path, monkeypatch)
    before = (folder / "goal.json").read_bytes()

    response = client.put("/api/goal", json=goal_body(target="1e-30"))

    assert response.status_code == 422
    assert (folder / "goal.json").read_bytes() == before


def test_a_save_answers_with_the_goal_it_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    demo_copy(tmp_path, monkeypatch)
    # Another request replaces the file between the write and the answer.
    real = dashboard.save_goal

    def save_then_overwrite(data_dir: Path, goal: object) -> None:
        real(data_dir, goal)  # type: ignore[arg-type]
        real(data_dir, parse_goal({"version": 1, **goal_body(target="9999")}))

    monkeypatch.setattr(dashboard, "save_goal", save_then_overwrite)

    saved = client.put("/api/goal", json=goal_body(target="5000"))

    assert saved.json()["goal"]["target"] == "5000"
