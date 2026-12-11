import json
import re
import subprocess
import sys
import uuid
from pathlib import Path

from behave import given, when, then
from jsonschema import Draft7Validator

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
SCHEMA = json.loads((ROOT / "spectracer-report.schema.json").read_text(encoding="utf-8"))

TAG_FIXTURES = {
    "@FC-001": "fc001",
    "@FC-002": "fc002",
    "@FC-003": "integration_linking",
    "@FC-004": "repeatable",
    "@FC-005": "missing_required_layer",
    "@FC-006": "fc002",
    "@FC-007": "module_scope",
    "@FC-011": "fail_on_gate",
    "@FC-012": "unconfigured_module",
    "@FC-013": "unit_bdd_linking",
    "@FC-EDGE-001": "edge_cases/collision_across",
    "@FC-EDGE-002": "edge_cases/collision_within",
    "@FC-EDGE-003": "edge_cases/feature_tags_not_inherited",
    "@FC-EDGE-004": "edge_cases/no_match",
    "@FC-EDGE-005": "edge_cases/empty_result",
    "@FC-EDGE-006": "edge_cases/malformed_xml",
    "@FC-EDGE-007": "edge_cases/hook_failure",
}


@given('a feature file with scenario tagged "{tag}"')
def step_feature_with_tag(context, tag):
    dir_name = TAG_FIXTURES.get(tag, "e2e_coverage")
    context.features = str(FIXTURES / dir_name / "features")


@given('a unit JUnit XML result tagged "{tag}"')
def step_unit_with_tag(context, tag):
    dir_name = TAG_FIXTURES.get(tag, "unit_linking")
    context.unit = str(FIXTURES / dir_name / "unit.xml")


@given('a unit Cucumber JSON result tagged "{tag}"')
def step_unit_bdd_with_tag(context, tag):
    dir_name = TAG_FIXTURES.get(tag, "unit_bdd_linking")
    context.unit = str(FIXTURES / dir_name / "unit.json")


@given('a module-scoped unit JUnit XML result tagged "{tag}" for module "{module}"')
def step_unit_with_tag_and_module(context, tag, module):
    dir_name = TAG_FIXTURES.get(tag, "unit_linking")
    context.unit = str(FIXTURES / dir_name / (module + "_unit.xml"))
    context.unit_module = module


@given('the unit result is scoped to module "{module}"')
def step_unit_scoped_to_module(context, module):
    context.unit_module = module


@given('an E2E Cucumber JSON result tagged "{tag}"')
def step_e2e_with_tag(context, tag):
    dir_name = TAG_FIXTURES.get(tag, "e2e_coverage")
    context.e2e = str(FIXTURES / dir_name / "e2e.json")


@given('a module-scoped E2E Cucumber JSON result tagged "{tag}" for module "{module}"')
def step_e2e_with_tag_and_module(context, tag, module):
    dir_name = TAG_FIXTURES.get(tag, "module_scope")
    context.e2e = str(FIXTURES / dir_name / (module + "_e2e.json"))
    context.e2e_module = module


@given('the E2E result is scoped to module "{module}"')
def step_e2e_scoped_to_module(context, module):
    context.e2e_module = module


@given('an integration JUnit XML result tagged "{tag}"')
def step_integration_with_tag(context, tag):
    dir_name = TAG_FIXTURES.get(tag, "integration_linking")
    context.integration = str(FIXTURES / dir_name / "integration.xml")


@given('the integration result is scoped to module "{module}"')
def step_integration_scoped_to_module(context, module):
    context.integration_module = module


@given("the config requests a JSON report")
def step_request_json_report(context):
    context.output_json = str(ROOT / "reports" / f"e2e-report-{uuid.uuid4().hex}.json")


@given('the config gates CI on the "{name}" health check')
def step_gate_ci_on_health_check(context, name):
    context.fail_on = getattr(context, "fail_on", [])
    context.fail_on.append(name)


@given("the config disables the default e2e requirement")
def step_config_disables_default_e2e(context):
    context.default_e2e_requirement = False


@given('the tool is given the "{flag}" flag')
def step_tool_given_flag(context, flag):
    context.extra_args = getattr(context, "extra_args", [])
    context.extra_args.append(flag)


def _build_config(context) -> dict:
    config = {
        "features": [context.features],
        "output": str(ROOT / "reports" / "e2e-report.html"),
    }
    if hasattr(context, "unit"):
        module = getattr(context, "unit_module", "")
        config["unit"] = {module: [context.unit]}
    if hasattr(context, "integration"):
        module = getattr(context, "integration_module", "")
        config["integration"] = {module: [context.integration]}
    if hasattr(context, "e2e"):
        module = getattr(context, "e2e_module", "")
        config["e2e"] = {module: [context.e2e]}
    if hasattr(context, "output_json"):
        config["output_json"] = context.output_json
    if hasattr(context, "fail_on"):
        config["fail_on"] = context.fail_on
    if hasattr(context, "default_e2e_requirement"):
        config["default_e2e_requirement"] = context.default_e2e_requirement
    return config


def _run_tool(context):
    config = _build_config(context)
    output_path = Path(config["output"])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    context.output_path = output_path

    config_path = ROOT / "reports" / f"config-{uuid.uuid4().hex}.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    try:
        result = subprocess.run(
            [sys.executable, "build_pyramid.py", str(config_path), *getattr(context, "extra_args", [])],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        config_path.unlink(missing_ok=True)
    context.returncode = result.returncode


@when("I run the tool with --features, --unit, --e2e, and --output")
def step_run_tool(context):
    _run_tool(context)


@when("I run the tool with --features, --integration, and --output")
def step_run_tool_with_integration(context):
    _run_tool(context)


@when("I run the tool with --features, --unit, and --output")
def step_run_tool_with_unit(context):
    _run_tool(context)


@when("I run the tool with --features, --e2e, and --output")
def step_run_tool_with_e2e(context):
    _run_tool(context)


@when("I run the tool with --features, --unit, --integration, and --output")
def step_run_tool_with_unit_and_integration(context):
    _run_tool(context)


@then("the exit code should be {code}")
def step_exit_code(context, code):
    assert context.returncode == int(code), f"Expected {code}, got {context.returncode}"


@then('the report should contain "{text}"')
def step_report_contains(context, text):
    content = context.output_path.read_text(encoding="utf-8")
    assert text in content, f"Expected {text!r} in report"


def _embedded_report(context) -> dict:
    """The report JSON embedded in the generated HTML (#client-only).

    The page builds its DOM in the browser from this object, so it is what
    these steps assert on.
    """
    html = context.output_path.read_text(encoding="utf-8")
    match = re.search(r'<script type="application/json" id="report-data">(.*?)</script>', html, re.S)
    assert match, "Report has no embedded report-data block"
    return json.loads(match.group(1))


def _scenarios(report: dict) -> list:
    return [s for f in report["features"] for s in f["scenarios"]]


@then('the report should list the unlinked test "{name}"')
def step_report_lists_unlinked_test(context, name):
    """The named unlinked test appears in the report's unlinked tests."""
    unlinked = _embedded_report(context)["unlinkedTests"]
    assert any(name in t["name"] for t in unlinked), f"Expected unlinked test {name!r} to be listed, got {unlinked}"


@then("the report should show {tested:d} of {total:d} scenarios fully matched")
def step_report_scenarios_fully_matched(context, tested, total):
    completion = _embedded_report(context)["summary"]["completion"]
    assert (completion["tested"], completion["total"]) == (tested, total), completion


@then('the report should link a "{layer}" result to a scenario')
def step_report_links_layer_result(context, layer):
    layers = {r["layer"] for s in _scenarios(_embedded_report(context)) for r in s["results"]}
    assert layer in layers, f"No {layer} result is linked to a scenario (linked layers: {sorted(layers)})"


@then('the report should include a "{status}" test result')
def step_report_includes_status(context, status):
    statuses = {r["status"] for s in _scenarios(_embedded_report(context)) for r in s["results"]}
    assert status in statuses, f"No {status} test result in the report (found: {sorted(statuses)})"


@then('the report should show a requirement that is "{state}"')
def step_report_shows_requirement_state(context, state):
    reqs = [r for s in _scenarios(_embedded_report(context)) for r in s["requirements"]]
    matching = {
        "ok": [r for r in reqs if r["satisfied"]],
        "unconfigured": [r for r in reqs if r.get("unconfigured")],
        "missing": [r for r in reqs if not r["satisfied"] and not r.get("unconfigured")],
    }[state]
    assert matching, f"No {state} requirement in the report: {reqs}"


@then("the JSON report file should exist")
def step_json_report_exists(context):
    assert Path(context.output_json).exists()


@then("the JSON report file should not exist")
def step_json_report_not_exists(context):
    assert not hasattr(context, "output_json")


@then("the JSON report should conform to the SpecTracer report schema")
def step_json_report_conforms(context):
    report = json.loads(Path(context.output_json).read_text(encoding="utf-8"))
    Draft7Validator(SCHEMA).validate(report)
