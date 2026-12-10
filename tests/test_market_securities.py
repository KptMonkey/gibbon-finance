from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from builders import ISIN

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.ledger.adjustments import read_adjustments
from gibbon_finance.ledger.fifo import build_ledger
from gibbon_finance.market.securities import (
    COLUMNS,
    SecuritiesError,
    Security,
    add_missing,
    add_open_positions,
    main,
    read_securities,
    write_securities,
)
from gibbon_finance.store import read_events, write_events

OTHER = "US5949181045"
CLOSED = "US88160R1014"
DEMO = Path(__file__).parent / "fixtures" / "demo"


def trade(event_id: str, kind: EventType, isin: str, name: str, day: date) -> Event:
    return Event(
        event_id=event_id,
        type=kind,
        date=day,
        isin=isin,
        name=name,
        qty=Decimal("1"),
        price=Decimal("100"),
        gross_amount=Decimal("100"),
        fee=Decimal("0"),
        net_amount=Decimal("100"),
        currency="EUR",
        realized_gain_ing=Decimal("0") if kind == EventType.SELL else None,
        source_module="test",
        source_file="test.csv",
    )


def test_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "securities.csv"
    rows = [
        Security(
            isin=ISIN,
            ticker="EUNL.DE",
            sector="Tech",
            region="USA",
            asset_class="ETF",
            currency="EUR",
            note="my note, with a comma",
        ),
        Security(isin=OTHER),
    ]

    write_securities(path, rows)

    assert read_securities(path) == {ISIN: rows[0], OTHER: rows[1]}
    assert path.read_text(encoding="utf-8").splitlines()[0] == ",".join(COLUMNS)
    assert list(tmp_path.iterdir()) == [path]


def test_missing_file_is_an_empty_map(tmp_path: Path) -> None:
    assert read_securities(tmp_path / "nope.csv") == {}


def test_bad_header_raises(tmp_path: Path) -> None:
    path = tmp_path / "securities.csv"
    path.write_text("wrong,header\n", encoding="utf-8")

    with pytest.raises(SecuritiesError, match="Unexpected header"):
        read_securities(path)


def test_bad_value_names_line_and_field_not_the_value(tmp_path: Path) -> None:
    path = tmp_path / "securities.csv"
    write_securities(path, [Security(isin=ISIN)])
    with path.open("a", encoding="utf-8") as f:
        f.write(f"{OTHER},not a ticker!,,,,,\n")

    with pytest.raises(SecuritiesError) as caught:
        read_securities(path)

    assert "Line 3" in str(caught.value)
    assert "ticker" in str(caught.value)
    assert "not a ticker" not in str(caught.value)


def test_duplicate_isin_raises(tmp_path: Path) -> None:
    path = tmp_path / "securities.csv"
    path.write_text(",".join(COLUMNS) + f"\n{ISIN},,,,,,\n{ISIN},,,,,,\n", encoding="utf-8")

    with pytest.raises(SecuritiesError, match="Line 3: duplicate isin"):
        read_securities(path)


def test_add_missing_keeps_filled_rows_and_adds_blank_ones() -> None:
    filled = Security(isin=ISIN, ticker="AAPL", sector="Tech", currency="USD")

    result = add_missing({ISIN: filled}, {ISIN: "Apple", OTHER: "Microsoft"})

    assert result == [filled, Security(isin=OTHER, note="Microsoft")]


def test_template_adds_open_isins_only_and_keeps_filled_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events = [
        trade("b1", EventType.BUY, ISIN, "Test Inc.", date(2024, 1, 10)),
        trade("b2", EventType.BUY, OTHER, "Other Corp.", date(2024, 1, 11)),
        trade("b3", EventType.BUY, CLOSED, "Closed Ltd.", date(2024, 1, 12)),
        trade("s3", EventType.SELL, CLOSED, "Closed Ltd.", date(2024, 2, 12)),
    ]
    write_events(tmp_path / "events.csv", events)
    securities_path = tmp_path / "securities.csv"
    filled = Security(isin=ISIN, ticker="AAPL", sector="Tech", currency="USD", note="mine")
    write_securities(securities_path, [filled])

    code = main(
        [str(securities_path), str(tmp_path / "events.csv"), str(tmp_path / "adjustments.csv")]
    )
    out = capsys.readouterr().out

    assert code == 0
    assert read_securities(securities_path) == {
        ISIN: filled,
        OTHER: Security(isin=OTHER, note="Other Corp."),
    }
    assert out.splitlines() == ["securities: 1 added, 1 kept; 1 without ticker"]
    assert ISIN not in out
    assert "Tech" not in out


def test_template_run_twice_changes_nothing(tmp_path: Path) -> None:
    write_events(
        tmp_path / "events.csv", [trade("b1", EventType.BUY, ISIN, "Test", date(2024, 1, 10))]
    )
    args = [
        str(tmp_path / "securities.csv"),
        str(tmp_path / "events.csv"),
        str(tmp_path / "adjustments.csv"),
    ]

    main(args)
    first = (tmp_path / "securities.csv").read_text(encoding="utf-8")
    main(args)

    assert (tmp_path / "securities.csv").read_text(encoding="utf-8") == first


def test_template_with_a_broken_map_exits_two_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    securities_path = tmp_path / "securities.csv"
    securities_path.write_text("wrong,header\n", encoding="utf-8")

    code = main(
        [str(securities_path), str(tmp_path / "events.csv"), str(tmp_path / "adjustments.csv")]
    )

    assert code == 2
    assert "Unexpected header" in capsys.readouterr().err
    assert securities_path.read_text(encoding="utf-8") == "wrong,header\n"


def test_demo_map_covers_every_open_position() -> None:
    ledger = build_ledger(
        read_events(DEMO / "events.csv"), read_adjustments(DEMO / "adjustments.csv")
    )

    securities = read_securities(DEMO / "securities.csv")

    assert set(ledger.positions) <= set(securities)
    assert any(security.ticker is None for security in securities.values())
    assert any(security.sector is None for security in securities.values())


def test_a_short_row_is_a_securities_error_not_a_crash(tmp_path: Path) -> None:
    path = tmp_path / "securities.csv"
    path.write_text(",".join(COLUMNS) + f"\n{ISIN},AAPL\n", encoding="utf-8")

    with pytest.raises(SecuritiesError, match="Line 2: too few cells"):
        read_securities(path)


def test_add_open_positions_returns_the_counts_and_adds_open_isins_only(tmp_path: Path) -> None:
    securities_path = tmp_path / "securities.csv"
    events_path = tmp_path / "events.csv"
    write_securities(securities_path, [Security(isin=ISIN, ticker="AAPL")])
    write_events(
        events_path,
        [
            trade("b1", EventType.BUY, ISIN, "Kept Inc.", date(2024, 1, 2)),
            trade("b2", EventType.BUY, OTHER, "New Corp.", date(2024, 1, 3)),
            trade("b3", EventType.BUY, CLOSED, "Closed AG", date(2024, 1, 4)),
            trade("s3", EventType.SELL, CLOSED, "Closed AG", date(2024, 2, 4)),
        ],
    )

    counts = add_open_positions(securities_path, events_path, tmp_path / "adjustments.csv")

    assert counts == (1, 1, 1)
    assert list(read_securities(securities_path)) == [ISIN, OTHER]


def test_a_file_that_is_not_utf8_is_named_without_its_bytes(tmp_path: Path) -> None:
    path = tmp_path / "securities.csv"
    path.write_bytes(",".join(COLUMNS).encode() + b"\n" + "Müller".encode("cp1252"))

    with pytest.raises(SecuritiesError) as error:
        read_securities(path)

    assert str(error.value) == "securities.csv: not UTF-8 text"


def test_a_file_saved_with_a_byte_order_mark_is_read(tmp_path: Path) -> None:
    path = tmp_path / "securities.csv"
    path.write_bytes(
        b"\xef\xbb\xbf" + ",".join(COLUMNS).encode() + f"\n{ISIN},TST.DE,,,,EUR,\n".encode()
    )

    assert list(read_securities(path)) == [ISIN]
