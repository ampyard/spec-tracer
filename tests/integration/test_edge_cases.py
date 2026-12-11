from pathlib import Path
import subprocess
import sys

import pytest

from conftest import completion, load_report, run_tool, scenario_results, scenarios


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "edge_cases"


@pytest.mark.parametrize("tag", ["@scenario:FC-EDGE-001"])
def test_edge_case_pytest_junit_contains_tag(tag, tmp_path):
    xml_path = tmp_path / "edge.xml"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/integration/test_edge_cases.py",
            "-k",
            "tag_collision_across_features",
            "--junitxml",
            str(xml_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "test_tag_collision_across_features" in xml_path.read_text(encoding="utf-8")


@pytest.mark.parametrize("tag", ["@scenario:FC-EDGE-001"])
def test_tag_collision_across_features(tag):
    """One test tagged @scenario:FC-001 links to scenarios in both feature files."""
    base = FIXTURES / "collision_across"
    output = base / "report.html"
    result = run_tool(base / "features", output, unit=base / "unit.xml")
    assert result.returncode == 0, result.stderr
    report = load_report(output)
    by_name = {sc["name"]: sc for sc in scenarios(report)}
    assert set(by_name) == {"Successful login", "View profile"}
    assert all({r["layer"] for r in sc["results"]} == {"unit"} for sc in by_name.values())
    assert completion(report) == (0, 2)


@pytest.mark.parametrize("tag", ["@scenario:FC-EDGE-002"])
def test_tag_collision_within_feature(tag):
    """Category tag @smoke no longer links — scenarios show as incomplete."""
    base = FIXTURES / "collision_within"
    output = base / "report.html"
    result = run_tool(base / "features", output, unit=base / "unit.xml")
    assert result.returncode == 0, result.stderr
    report = load_report(output)
    assert {sc["name"] for sc in scenarios(report)} == {"Successful login", "Failed login"}
    assert scenario_results(report) == []
    assert completion(report) == (0, 2)


@pytest.mark.parametrize("tag", ["@scenario:FC-EDGE-003"])
def test_feature_level_tags_not_inherited(tag):
    """Tags on Feature: line are NOT inherited by scenarios.

    The scenario tagged ``@id:FC-001`` links to the matching unit test
    (``@scenario:FC-001``), so coverage is 0/1 under the presence-based basis
    (the linked unit result does not satisfy the default injected ``e2e``
    requirement). The other unit test carries ``@FeatureTag`` (taken from its
    name), which is not an ``@scenario:`` tag and therefore matches no scenario
    — it must appear under Unlinked Tests rather than being silently dropped.
    """
    base = FIXTURES / "feature_tags_not_inherited"
    output = base / "report.html"
    result = run_tool(base / "features", output, unit=base / "unit.xml")
    assert result.returncode == 0, result.stderr
    report = load_report(output)
    # @id:FC-001 test should link (scenario-level tag via @scenario:FC-001)
    assert {r["layer"] for r in scenario_results(report)} == {"unit"}
    # Only the @id:FC-001 scenario exists, but its default e2e requirement is unmet
    assert completion(report) == (0, 1)
    # The @FeatureTag test matches no scenario and must be listed as unlinked
    assert any("test_feature_tag_@FeatureTag" in t["name"] for t in report["unlinkedTests"])


@pytest.mark.parametrize("tag", ["@scenario:FC-EDGE-004"])
def test_no_matching_tags_shows_incomplete(tag):
    """Scenario with no matching test results shows as incomplete."""
    base = FIXTURES / "no_match"
    output = base / "report.html"
    result = run_tool(base / "features", output, unit=base / "unit.xml")
    assert result.returncode == 0, result.stderr
    report = load_report(output)
    assert completion(report) == (0, 1)
    # No unit result links to any scenario in the Feature Breakdown
    assert scenario_results(report) == []
    # The unmatched result surfaces under Unlinked Tests instead of linking
    assert any("test_unrelated_@OTHER-999" in t["name"] for t in report["unlinkedTests"])


@pytest.mark.parametrize("tag", ["@scenario:FC-EDGE-005"])
def test_empty_result_file_produces_zero_tests(tag):
    """Empty <testsuites/> produces zero unit results, scenario is incomplete."""
    base = FIXTURES / "empty_result"
    output = base / "report.html"
    result = run_tool(base / "features", output, unit=base / "unit.xml")
    assert result.returncode == 0, result.stderr
    report = load_report(output)
    assert completion(report) == (0, 1)
    assert scenario_results(report) == []
    assert report["unlinkedTests"] == []

@pytest.mark.parametrize("tag", ["@scenario:FC-EDGE-006"])
def test_malformed_junit_xml_errors(tag):
    """Malformed JUnit XML aborts with a clear error."""
    base = FIXTURES / "malformed_xml"
    output = base / "report.html"
    result = run_tool(base / "features", output, unit=base / "unit.xml")
    assert result.returncode != 0


@pytest.mark.parametrize("tag", ["@scenario:FC-EDGE-007"])
def test_scenario_failed_in_before_scenario_hook_is_not_dropped(tag):
    """Regression for #31: a scenario that fails inside a before_scenario
    hook has status "failed" but no step carries a "result" object (the
    hook crashed before any step ran). It must still surface in the report
    as a failure instead of vanishing.
    """
    base = FIXTURES / "hook_failure"
    output = base / "report.html"
    result = run_tool(base / "features", output, e2e=base / "e2e.json")
    assert result.returncode == 0, result.stderr
    report = load_report(output)
    by_name = {sc["name"]: sc for sc in scenarios(report)}
    failed = [r for r in by_name["Basic DuckDuckGo Search"]["results"] if r["status"] == "failed"]
    assert len(failed) == 1
