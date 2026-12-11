from pathlib import Path

import pytest

from conftest import completion, load_report, run_tool, scenario_results


ROOT = Path(__file__).resolve().parents[2]
FEATURES = ROOT / "tests" / "fixtures" / "repeatable" / "features"
UNIT = ROOT / "tests" / "fixtures" / "repeatable" / "unit.xml"
INTEGRATION = ROOT / "tests" / "fixtures" / "repeatable" / "integration.xml"


@pytest.mark.parametrize("tag", ["@scenario:FC-004"])
def test_cli_accepts_repeated_unit_and_integration_flags(tag, tmp_path):
    output = tmp_path / "report.html"
    result = run_tool(
        FEATURES,
        output,
        unit={"collectors": [str(UNIT)]},
        integration={"collectors": [str(INTEGRATION)]},
    )

    assert result.returncode == 0, result.stderr
    assert output.exists()

    report = load_report(output)
    assert completion(report) == (0, 1)
    assert {r["layer"] for r in scenario_results(report)} == {"unit", "integration"}
