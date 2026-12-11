from pathlib import Path

import pytest

from conftest import completion, load_report, run_tool, scenario_results, scenarios


ROOT = Path(__file__).resolve().parents[2]
FEATURES = ROOT / "tests" / "fixtures" / "unit_bdd_linking" / "features"
UNIT = ROOT / "tests" / "fixtures" / "unit_bdd_linking" / "unit.json"
OUTPUT = ROOT / "tests" / "fixtures" / "unit_bdd_linking" / "report.html"


@pytest.mark.parametrize("tag", ["@scenario:FC-013"])
def test_cli_links_unit_layer_cucumber_json_result(tag):
    """A unit-layer result can be a Cucumber JSON scenario, not just JUnit XML.

    Format is auto-detected per file, so `unit` config entries work the same
    whether the underlying test framework is JUnit-based or BDD-based.
    """
    result = run_tool(FEATURES, OUTPUT, unit=UNIT)

    assert result.returncode == 0, result.stderr
    assert OUTPUT.exists()

    report = load_report(OUTPUT)
    assert [sc["name"] for sc in scenarios(report)] == ["Successful login with valid credentials"]
    assert completion(report) == (0, 1)
    results = scenario_results(report)
    assert {r["layer"] for r in results} == {"unit"}
    assert any("Login form accepts valid credentials" in r["name"] for r in results)
