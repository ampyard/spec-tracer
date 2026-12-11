from pathlib import Path

import pytest

from conftest import completion, load_report, requirements, run_tool, scenarios


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "missing_required_layer"
FEATURES = FIXTURES / "features"
UNIT = FIXTURES / "unit.xml"
OUTPUT = FIXTURES / "report.html"


@pytest.mark.parametrize("tag", ["@scenario:FC-005"])
def test_cli_flags_missing_required_layer(tag):
    result = run_tool(FEATURES, OUTPUT, unit=UNIT)

    assert result.returncode == 0, result.stderr
    assert OUTPUT.exists()

    report = load_report(OUTPUT)
    assert [sc["name"] for sc in scenarios(report)] == ["Report flags missing e2e layer"]
    assert completion(report) == (0, 1)
    reqs = {r["layer"]: r["satisfied"] for r in requirements(report)}
    assert reqs == {"unit": True, "e2e": False}
