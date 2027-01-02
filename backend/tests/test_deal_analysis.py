"""Feature 17: the structured analysis schema."""
import pytest
from pydantic import ValidationError

from app.schemas import DealAnalysis


def scenario(**overrides: object) -> dict:
    body: dict = {
        "name": "Refurb and sell",
        "summary": "Convert the uppers to 19 flats.",
        "metrics": [{"label": "Total net cost", "value": "£2.77m"}],
        "inputs": [{"label": "Build cost", "value": "£170 / sq ft"}],
        "assumptions": ["Shops sell for £450k"],
        "risks": ["GIA not yet known"],
        "comps": {"columns": ["Address", "Price"], "rows": [["29 The Mint", "£247,500"]]},
    }
    body.update(overrides)
    return body


def locs(data: dict) -> list[tuple]:
    with pytest.raises(ValidationError) as err:
        DealAnalysis.model_validate(data)
    return [e["loc"] for e in err.value.errors()]


def test_full_analysis_round_trips() -> None:
    data = {"scenarios": [scenario(), scenario(name="Develop and keep")]}
    assert DealAnalysis.model_validate(data).model_dump() == data


def test_defaults_and_stripping() -> None:
    parsed = DealAnalysis.model_validate(
        {"scenarios": [{"name": "  Planning gain  ", "metrics": [{"label": " GDV ", "value": " £4m "}]}]}
    )
    assert parsed.model_dump() == {
        "scenarios": [
            {"name": "Planning gain", "summary": "", "metrics": [{"label": "GDV", "value": "£4m"}],
             "inputs": [], "assumptions": [], "risks": [], "comps": None}
        ]
    }


def test_needs_one_to_ten_scenarios() -> None:
    assert locs({"scenarios": []}) == [("scenarios",)]
    assert locs({"scenarios": [scenario()] * 11}) == [("scenarios",)]
    assert locs({}) == [("scenarios",)]


@pytest.mark.parametrize(
    ("overrides", "loc"),
    [
        ({"name": "   "}, ("scenarios", 0, "name")),
        ({"name": "n" * 101}, ("scenarios", 0, "name")),
        ({"summary": "s" * 2001}, ("scenarios", 0, "summary")),
        ({"metrics": [{"label": "", "value": "1"}]}, ("scenarios", 0, "metrics", 0, "label")),
        ({"metrics": [{"label": "a", "value": "v" * 121}]}, ("scenarios", 0, "metrics", 0, "value")),
        ({"inputs": [{"label": "l" * 81, "value": "1"}]}, ("scenarios", 0, "inputs", 0, "label")),
        ({"metrics": [{"label": "a", "value": "1"}] * 31}, ("scenarios", 0, "metrics")),
        ({"assumptions": [""]}, ("scenarios", 0, "assumptions", 0)),
        ({"risks": ["r" * 501]}, ("scenarios", 0, "risks", 0)),
        ({"risks": ["r"] * 31}, ("scenarios", 0, "risks")),
        ({"comps": {"columns": [], "rows": []}}, ("scenarios", 0, "comps", "columns")),
        ({"comps": {"columns": ["c"] * 11}}, ("scenarios", 0, "comps", "columns")),
        ({"comps": {"columns": ["c" * 41]}}, ("scenarios", 0, "comps", "columns", 0)),
        ({"comps": {"columns": ["c"], "rows": [["x"]] * 51}}, ("scenarios", 0, "comps", "rows")),
        ({"comps": {"columns": ["c"], "rows": [["x" * 201]]}}, ("scenarios", 0, "comps", "rows", 0, 0)),
        ({"comps": {"columns": ["a", "b"], "rows": [["only one"]]}}, ("scenarios", 0, "comps")),
    ],
)
def test_limits(overrides: dict, loc: tuple) -> None:
    assert loc in locs({"scenarios": [scenario(**overrides)]})


def test_comps_rows_default_empty_and_blank_cells_allowed() -> None:
    parsed = DealAnalysis.model_validate(
        {"scenarios": [scenario(comps={"columns": ["A", "B"], "rows": [["x", ""]]})]}
    )
    assert parsed.scenarios[0].comps.rows == [["x", ""]]
    assert DealAnalysis.model_validate({"scenarios": [scenario(comps={"columns": ["A"]})]}).scenarios[0].comps.rows == []


@pytest.mark.parametrize(
    "data",
    [
        {"scenarios": [scenario()], "extra": 1},
        {"scenarios": [scenario(irr="12%")]},
        {"scenarios": [scenario(metrics=[{"label": "a", "value": "1", "unit": "%"}])]},
        {"scenarios": [scenario(comps={"columns": ["a"], "rows": [], "source": "x"})]},
    ],
)
def test_unknown_keys_are_rejected(data: dict) -> None:
    with pytest.raises(ValidationError):
        DealAnalysis.model_validate(data)


def test_values_must_be_strings() -> None:
    assert ("scenarios", 0, "metrics", 0, "value") in locs(
        {"scenarios": [scenario(metrics=[{"label": "GDV", "value": 4000000}])]}
    )
