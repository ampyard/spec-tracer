from pathlib import Path
import subprocess
import sys

import pytest

from conftest import completion, load_report, run_tool, scenario_results, scenarios


ROOT = Path(__file__).resolve().parents[2]
FEATURES = ROOT / "tests" / "fixtures" / "integration_linking" / "features"
INTEGRATION = ROOT / "tests" / "fixtures" / "integration_linking" / "integration.xml"
OUTPUT = ROOT / "tests" / "fixtures" / "integration_linking" / "report.html"


@pytest.mark.parametrize("tag", ["@scenario:FC-003"])
def test_cli_links_integration_results(tag):
    result = run_tool(FEATURES, OUTPUT, integration=INTEGRATION)

    assert result.returncode == 0, result.stderr
    assert OUTPUT.exists()

    report = load_report(OUTPUT)
    assert [sc["name"] for sc in scenarios(report)] == ["Report shows integration coverage"]
    assert completion(report) == (0, 1)
    results = scenario_results(report)
    assert {r["layer"] for r in results} == {"integration"}
    assert any("@scenario:FC-003" in r["name"] for r in results)


@pytest.mark.parametrize("tag", ["@scenario:FC-003"])
def test_report_includes_integration_layer_from_pytest_junit(tag, tmp_path):
    xml_path = tmp_path / "int.xml"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/integration/test_integration_linking.py",
            "-k",
            "not report_includes",
            "--junitxml",
            str(xml_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr

    report_path = tmp_path / "report.html"
    report_result = run_tool(FEATURES, report_path, integration=xml_path)

    assert report_result.returncode == 0, report_result.stderr
    assert {r["layer"] for r in scenario_results(load_report(report_path))} == {"integration"}
