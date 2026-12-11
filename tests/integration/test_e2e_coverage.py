from pathlib import Path

import pytest

from conftest import completion, load_report, run_tool, scenarios


ROOT = Path(__file__).resolve().parents[2]
FEATURES = ROOT / "tests" / "fixtures" / "e2e_coverage" / "features"
E2E = ROOT / "tests" / "fixtures" / "e2e_coverage" / "e2e.json"
OUTPUT = ROOT / "tests" / "fixtures" / "e2e_coverage" / "report.html"


@pytest.mark.parametrize("tag", ["@scenario:FC-001"])
def test_cli_generates_coverage_report(tag):
    result = run_tool(FEATURES, OUTPUT, e2e=E2E)

    assert result.returncode == 0, result.stderr
    assert OUTPUT.exists()

    report = load_report(OUTPUT)
    assert [sc["name"] for sc in scenarios(report)] == ["Successful login with valid credentials"]
    assert completion(report) == (1, 1)
    # The hero "tests passed" tile is derived from these per-layer counts.
    layers = report["summary"]["layerStats"]
    total = sum(l["count"] for l in layers)
    assert total > 0
    assert sum(l["passed"] for l in layers) == total - sum(l["failed"] for l in layers) - sum(l["skipped"] for l in layers)
