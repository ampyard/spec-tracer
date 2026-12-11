from pathlib import Path

import pytest

from conftest import completion, load_report, run_tool, scenario_results, scenarios


ROOT = Path(__file__).resolve().parents[2]
FEATURES = ROOT / "tests" / "fixtures" / "unit_linking" / "features"
UNIT = ROOT / "tests" / "fixtures" / "unit_linking" / "unit.xml"
OUTPUT = ROOT / "tests" / "fixtures" / "unit_linking" / "report.html"


@pytest.mark.parametrize("tag", ["@scenario:FC-001"])
def test_cli_links_unit_results(tag):
    result = run_tool(FEATURES, OUTPUT, unit=UNIT)

    assert result.returncode == 0, result.stderr
    assert OUTPUT.exists()

    report = load_report(OUTPUT)
    assert [sc["name"] for sc in scenarios(report)] == ["Successful login with valid credentials"]
    assert completion(report) == (0, 1)
    results = scenario_results(report)
    assert {r["layer"] for r in results} == {"unit"}
    assert any("@scenario:FC-001" in r["name"] for r in results)
