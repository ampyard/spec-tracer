from pathlib import Path

import pytest

from conftest import completion, load_report, run_tool, scenario_results


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "status_badges"
FEATURES = FIXTURES / "features"
UNIT = FIXTURES / "unit.xml"
E2E = FIXTURES / "e2e.json"
OUTPUT = FIXTURES / "report.html"


@pytest.mark.parametrize("tag", ["@scenario:FC-002"])
def test_passed_failed_skipped_displayed_in_report(tag):
    result = run_tool(FEATURES, OUTPUT, unit=UNIT, e2e=E2E)

    assert result.returncode == 0, result.stderr
    report = load_report(OUTPUT)
    assert completion(report) == (1, 1)
    results = scenario_results(report)
    assert {r["layer"] for r in results} == {"unit", "e2e"}
    # Each per-test status badge the page can show is present in this fixture.
    assert {r["status"] for r in results} == {"passed", "failed", "skipped"}
    # Hero "tests passed" tile (outcome metric, distinct from declared-tests matched)
    layers = report["summary"]["layerStats"]
    total = sum(l["count"] for l in layers)
    failed = sum(l["failed"] for l in layers)
    assert total > 0
    assert failed > 0, "expected at least one failed test in this fixture"
    assert sum(l["passed"] for l in layers) + failed + sum(l["skipped"] for l in layers) == total
