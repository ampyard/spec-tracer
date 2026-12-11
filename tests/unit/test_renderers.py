import json
import re

import pytest

from spec_tracer.renderers import HtmlRenderer, _json_for_script


def _render_client(report, **overrides):
    return HtmlRenderer().render(report, **overrides)


def _extract_report_data(html):
    match = re.search(
        r'<script type="application/json" id="report-data">(.*?)</script>',
        html, re.S,
    )
    assert match is not None
    return json.loads(match.group(1))


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_json_for_script_round_trips(tag):
    report = {"summary": {"message": 'failed with </script><script>alert(1)</script> & \u2028\u2029text'}}
    assert json.loads(_json_for_script(report)) == report


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_json_for_script_escapes_script_closer(tag):
    text = _json_for_script({"message": "</script>"})
    assert "</script>" not in text
    assert "\\u003c/script\\u003e" in text


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_embeds_parseable_report_json(tag):
    report = {
        "schemaVersion": "3",
        "summary": {"completion": {"complete": 0, "total": 0, "pct": 0}},
        "features": [{"name": "Alpha Feature", "scenarios": []}],
    }
    html = _render_client(report)
    assert _extract_report_data(html) == report
    assert html.count('<script type="application/json" id="report-data">') == 1


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_embeds_hostile_failure_message_safely(tag):
    report = {"summary": {"message": "</script><script>alert(1)</script>"}}
    html = _render_client(report)
    match = re.search(
        r'<script type="application/json" id="report-data">(.*?)</script>',
        html, re.S,
    )
    assert match is not None
    # The raw payload is escaped so it cannot terminate the data block early.
    assert "</script>" not in match.group(1)
    assert json.loads(match.group(1)) == report


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_produces_shell_and_nav(tag):
    html = _render_client({"schemaVersion": "3"})
    assert '<span class="app-title">SpecTracer</span>' in html
    for page_id in ["page-dashboard", "page-pyramid", "page-features", "page-failures", "page-unlinked", "page-modules"]:
        assert f'id="{page_id}"' in html
    for route, label in [
        ("/", "Dashboard"),
        ("/pyramid", "Test Pyramid"),
        ("/features", "Feature Breakdown"),
        ("/modules", "Modules"),
        ("/failures", "Failure Breakdown"),
        ("/unlinked", "Unlinked Tests"),
    ]:
        assert f'data-route="{route}"' in html
        assert label in html
    assert 'class="theme-toggle"' in html
    assert "JSON.parse(document.getElementById('report-data').textContent)" in html
    # Module pages are gate-guarded client-side: at least one configured
    # module is required for the tab to show (#36 item 2).
    assert "const MODULES = REPORT.modules || [];" in html
    assert "const HAS_MODULES = SHOW_MODULES && MODULES.length >= 1;" in html
    assert "page-module-detail" not in html
    assert "function renderModules" in html


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_module_cards_are_progress_only(tag):
    """Module cards are a read-only progress report: no per-module detail page,
    no card links (#module-cards)."""
    html = _render_client({"schemaVersion": "5", "modules": []})
    assert "data-route=\"/modules\"" in html
    assert 'id="module-list-root"' in html
    assert 'id="module-detail-root"' not in html
    assert "function moduleDetailHtml" not in html
    assert "#/modules/' +" not in html
    assert "l.met" in html and "l.required" in html


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_logo_rendered_when_provided(tag):
    html = _render_client({"schemaVersion": "3"}, logo_data_uri="data:image/png;base64,abc")
    assert '<img class="logo" src="data:image/png;base64,abc"' in html


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_no_logo_by_default(tag):
    html = _render_client({"schemaVersion": "3"})
    assert '<img class="logo"' not in html


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_leaves_no_template_tags(tag):
    report = {"schemaVersion": "5", "summary": {"message": "</script>"}}
    for logo in (None, "data:image/png;base64,abc"):
        html = _render_client(report, logo_data_uri=logo)
        assert "{%" not in html
        assert "{{" not in html
        assert _extract_report_data(html) == report


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_escapes_logo_data_uri(tag):
    html = _render_client({"schemaVersion": "5"}, logo_data_uri='x"><script>alert(1)</script>')
    assert '<script>alert(1)</script>' not in html


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_render_has_noscript_fallback(tag):
    assert "<noscript>" in _render_client({"schemaVersion": "5"})


@pytest.mark.parametrize("tag", ["@scenario:FC-006"])
def test_client_render_dashboard_sections_present(tag):
    html = _render_client({"schemaVersion": "5"})
    assert "Overview" in html
    assert "Test Pyramid" in html
    assert "Health Check" in html
    assert 'placeholder="Search by name"' in html
    assert "Failure Breakdown" in html
    assert "Unlinked Tests" in html
    for root in ("dashboard-root", "pyramid-root", "feature-tree-root", "failures-root", "unlinked-root"):
        assert f'id="{root}"' in html


@pytest.mark.parametrize("tag", ["@scenario:FC-005"])
def test_client_render_flags_missing_required_layer_with_chips(tag):
    """The shell can draw a chip for each requirement state: ok / missing / unconfigured."""
    html = _render_client({"schemaVersion": "5"})
    assert "Required" in html
    for state in ("ok", "missing", "unconfigured"):
        assert f".required-chip.{state} " in html
    assert "{ ok: 'OK', missing: 'Missing', unconfigured: 'Unconfigured' }" in html
