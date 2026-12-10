import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from gibbon_finance.goals.config import Goal, GoalError, read_goal, write_goal


def image(number: int, extension: str = "png") -> str:
    return f"{number:032x}.{extension}"


def write(tmp_path: Path, **content: object) -> Path:
    path = tmp_path / "goal.json"
    path.write_text(json.dumps({"version": 1, **content}), encoding="utf-8")
    return path


def test_a_full_file(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        target="500000",
        target_date="2040-12-31",
        rate_pct="6.5",
        monthly="300",
        years=25,
        inflation_pct="2",
        images=[image(2, "jpg"), image(1, "webp")],
    )

    assert read_goal(path) == Goal(
        target=Decimal(500000),
        target_date=date(2040, 12, 31),
        rate_pct=Decimal("6.5"),
        monthly=Decimal(300),
        years=25,
        inflation_pct=Decimal(2),
        images=[image(2, "jpg"), image(1, "webp")],
    )


def test_a_minimal_file_has_defaults(tmp_path: Path) -> None:
    goal = read_goal(write(tmp_path, target=1000.25))

    assert goal == Goal(target=Decimal("1000.25"))
    assert goal is not None
    assert goal.monthly == 0
    assert goal.years == 20
    assert goal.images == []
    assert goal.target_date is None


def test_a_missing_file_is_no_goal(tmp_path: Path) -> None:
    assert read_goal(tmp_path / "goal.json") is None


def test_bad_json_gives_an_invalid_json_error(tmp_path: Path) -> None:
    path = tmp_path / "goal.json"
    path.write_text("{", encoding="utf-8")

    with pytest.raises(GoalError, match="Invalid JSON"):
        read_goal(path)


@pytest.mark.parametrize("content", ['{"target": "5"}', '{"version": 2, "target": "5"}'])
def test_the_version_must_be_one(tmp_path: Path, content: str) -> None:
    path = tmp_path / "goal.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(GoalError, match="version"):
        read_goal(path)


def test_an_unknown_key_is_named(tmp_path: Path) -> None:
    with pytest.raises(GoalError, match="goal_amount"):
        read_goal(write(tmp_path, target="5", goal_amount="7"))


def test_a_missing_target_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(GoalError, match="target"):
        read_goal(write(tmp_path, years=5))


@pytest.mark.parametrize(
    ("content", "key", "bad"),
    [
        ({"target": "-5"}, "target", "-5"),
        ({"target": "NaN"}, "target", "NaN"),
        ({"years": 51}, "years", "51"),
        ({"years": 0}, "years", None),
        ({"rate_pct": "-101"}, "rate_pct", "-101"),
        ({"rate_pct": "100.5"}, "rate_pct", "100.5"),
        ({"monthly": "-7"}, "monthly", "-7"),
        ({"monthly": "10000001"}, "monthly", "10000001"),
        ({"target": "1000000000001"}, "target", "1000000000001"),
        ({"inflation_pct": "123"}, "inflation_pct", "123"),
        ({"target_date": "soon"}, "target_date", "soon"),
        ({"images": ["../goal.json"]}, "images", "goal.json"),
        ({"images": [image(1).upper()]}, "images", image(1).upper()),
        ({"images": [image(1, "svg")]}, "images", "svg"),
        ({"images": [image(1) + "\n"]}, "images", image(1)),
    ],
)
def test_an_invalid_value_names_the_key_and_not_the_value(
    tmp_path: Path, content: dict[str, object], key: str, bad: str | None
) -> None:
    with pytest.raises(GoalError) as error:
        read_goal(write(tmp_path, **{"target": "500", **content}))

    assert str(error.value).startswith(f"{key}:")
    assert bad is None or bad not in str(error.value)


def test_a_bad_image_name_is_named_by_its_position(tmp_path: Path) -> None:
    with pytest.raises(GoalError, match="entry 1 is not a valid image name"):
        read_goal(write(tmp_path, target="5", images=[image(1), "x.png"]))


def test_an_image_listed_twice_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(GoalError, match="an image is listed twice"):
        read_goal(write(tmp_path, target="5", images=[image(1), image(1)]))


def test_twenty_images_are_allowed_and_not_more(tmp_path: Path) -> None:
    goal = read_goal(write(tmp_path, target="5", images=[image(i) for i in range(20)]))

    assert goal is not None and len(goal.images) == 20
    with pytest.raises(GoalError, match="images"):
        read_goal(write(tmp_path, target="5", images=[image(i) for i in range(21)]))


def test_what_is_written_reads_back(tmp_path: Path) -> None:
    path = tmp_path / "goal.json"
    goal = Goal(
        target=Decimal("150000.10"),
        target_date=date(2036, 10, 30),
        monthly=Decimal(300),
        images=[image(1)],
    )

    write_goal(path, goal)

    assert read_goal(path) == goal
    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["version"] == 1
    # Money is a string, never a float.
    assert written["target"] == "150000.10"


def test_a_failed_write_keeps_the_old_file(tmp_path: Path) -> None:
    path = tmp_path / "goal.json"
    write_goal(path, Goal(target=Decimal(5)))
    before = path.read_bytes()

    with pytest.raises(GoalError):
        write_goal(path, Goal(target=Decimal(5)).model_copy(update={"years": 99}))

    assert path.read_bytes() == before
