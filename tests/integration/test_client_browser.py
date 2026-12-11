import pytest

from conftest import load_report, run_tool


ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
FC002_FEATURES = ROOT / "tests" / "fixtures" / "fc002" / "features"
FC002_UNIT = ROOT / "tests" / "fixtures" / "fc002" / "unit.xml"
FC002_E2E = ROOT / "tests" / "fixtures" / "fc002" / "e2e.json"
MODULE_FEATURES = ROOT / "tests" / "fixtures" / "module_scope" / "features"
MODULE_UNIT_PARSERS = ROOT / "tests" / "fixtures" / "module_scope" / "parsers_unit.xml"
MODULE_UNIT_OTHER = ROOT / "tests" / "fixtures" / "module_scope" / "other_unit.xml"
PARSERS_E2E = ROOT / "tests" / "fixtures" / "module_scope" / "parsers_e2e.json"

CONFIGS = [
    {
        "id": "fc002",
        "features": FC002_FEATURES,
        "unit": FC002_UNIT,
        "e2e": FC002_E2E,
    },
    {
        "id": "module_scope",
        "features": MODULE_FEATURES,
        "e2e": {"parsers": [PARSERS_E2E]},
    },
    {
        "id": "modules_multi",
        "features": MODULE_FEATURES,
        "unit": {"parsers": [MODULE_UNIT_PARSERS], "other": [MODULE_UNIT_OTHER]},
    },
]

_SNAPSHOT_JS = """
() => {
  const rows = [...document.querySelectorAll('.tree-row')].map((el) => ({
    name: el.getAttribute('data-sort-name'),
    completion: el.getAttribute('data-sort-completion'),
    result: el.getAttribute('data-sort-result'),
    pill: ((el.querySelector(':scope > summary .col-result .badge, :scope > .col-result .badge') || {}).textContent || '').trim(),
    failedNote: ((el.querySelector(':scope > summary .result-failed, :scope > .result-failed') || {}).textContent || '').trim(),
    status: el.getAttribute('data-sort-status'),
    duration: el.getAttribute('data-sort-duration'),
  }));
  const statTiles = [...document.querySelectorAll('.stat-card strong')]
    .map((el) => el.textContent.trim());
  const health = [...document.querySelectorAll('.health-card')].map((el) => ({
    status: el.className,
    title: (el.querySelector('.health-title') || {}).textContent || null,
    value: (el.querySelector('.health-value') || {}).textContent || null,
    message: (el.querySelector('.health-message') || {}).textContent || null,
  }));
  const tiers = [...document.querySelectorAll('.tier')].map((el) => ({
    name: (el.querySelector('.tier-label strong') || {}).textContent || null,
    count: (el.querySelector('.tier-count') || {}).textContent || null,
  }));
  const steps = [...document.querySelectorAll('.steps li')].map((el) => el.textContent);
  const reqChips = [...document.querySelectorAll('.required-chip')]
    .map((el) => el.className + ' | ' + el.textContent);
  const moduleChips = [...document.querySelectorAll('.module-chip')]
    .map((el) => el.textContent);
  const unlinkedRows = [...document.querySelectorAll('#page-unlinked .table-row')]
    .map((el) => el.textContent.trim());
  return { rows, statTiles, health, tiers, steps, reqChips, moduleChips, unlinkedRows };
}
"""


@pytest.fixture(scope="module")
def browser():
    try:
        from playwright.sync_api import sync_playwright
    except Exception:  # pragma: no cover - environment-dependent
        pytest.skip("playwright is not installed")

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except Exception as exc:  # pragma: no cover - environment-dependent
            pytest.skip(f"playwright chromium is not installed: {exc}")
        yield browser
        browser.close()


def _snapshot(browser, html_path):
    def _allow_file_requests(route):
        if route.request.url.startswith("file:"):
            route.continue_()
        else:
            route.abort()

    context = browser.new_context()
    context.route("**/*", _allow_file_requests)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(html_path.as_uri())
    page.wait_for_selector(".stat-card")
    snapshot = page.evaluate(_SNAPSHOT_JS)
    context.close()
    assert not errors, f"page JS errors: {errors}"
    return snapshot


def _expected_pill(requirements, results):
    """The COMPLETE/FAILING/INCOMPLETE rule (#result-labels), from report JSON.

    A scenario with no declared requirements counts as fully satisfied.
    """
    satisfied = sum(1 for r in requirements if r["satisfied"]) if requirements else 1
    total = len(requirements) if requirements else 1
    return _pill(satisfied, total, results)


def _pill(satisfied, total, results):
    statuses = {r["status"] for r in results}
    if satisfied < total or "skipped" in statuses:
        return "INCOMPLETE"
    return "FAILING" if "failed" in statuses else "COMPLETE"


@pytest.mark.parametrize("config", CONFIGS, ids=[c["id"] for c in CONFIGS])
def test_client_browser_renders_what_the_report_json_says(config, tmp_path, browser):
    """The DOM the page builds agrees with the JSON it embeds, with no JS errors."""
    html = tmp_path / "report.html"
    result = run_tool(
        config["features"],
        html,
        unit=config.get("unit"),
        integration=config.get("integration"),
        e2e=config.get("e2e"),
    )
    assert result.returncode == 0, result.stderr
    report = load_report(html)
    dom = _snapshot(browser, html)

    # Feature and scenario Result pills, in tree order.
    expected_pills = []
    for feature in report["features"]:
        scs = feature["scenarios"]
        satisfied = total = 0
        results = []
        for sc in scs:
            reqs = sc["requirements"]
            satisfied += sum(1 for r in reqs if r["satisfied"]) if reqs else 1
            total += len(reqs) if reqs else 1
            results += sc["results"]
        expected_pills.append((feature["name"], _pill(satisfied, total, results)))
        expected_pills += [
            (sc["name"], _expected_pill(sc["requirements"], sc["results"])) for sc in scs
        ]
    assert [(r["name"], r["pill"]) for r in dom["rows"] if r["pill"]] == expected_pills
    assert len(dom["rows"]) > 0, "client renderer built no tree rows"

    # Hero tiles, health cards, pyramid tiers, requirement chips, unlinked rows.
    completion = report["summary"]["completion"]
    assert f"{completion['tested']}/{completion['total']}" in dom["statTiles"]
    assert len(dom["health"]) == len(report["summary"]["healthChecks"])
    assert [t["name"] for t in dom["tiers"]] == [t["name"] for t in report["summary"]["layerStats"]]
    assert len(dom["unlinkedRows"]) == len(report["unlinkedTests"])
    chips_expected = sum(
        len(sc["requirements"]) or 1 for f in report["features"] for sc in f["scenarios"]
    )
    assert len(dom["reqChips"]) == chips_expected
    steps_expected = [step for f in report["features"] for sc in f["scenarios"] for step in sc["steps"]]
    assert len(dom["steps"]) == len(steps_expected)


def test_client_browser_module_pages_navigation(tmp_path, browser):
    """The Modules page (#/modules) renders one read-only progress card per
    module, with a bar for each declared layer (#module-cards)."""
    client_html = tmp_path / "report-client.html"
    result = run_tool(
        MODULE_FEATURES,
        client_html,
        unit={"parsers": [MODULE_UNIT_PARSERS], "other": [MODULE_UNIT_OTHER]},
    )
    assert result.returncode == 0, result.stderr

    context = browser.new_context()
    context.route(
        "**/*",
        lambda route: route.continue_() if route.request.url.startswith("file:") else route.abort(),
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(client_html.as_uri())
    page.wait_for_selector(".stat-card")

    modules_tab = page.locator(".app-nav a[data-route='/modules']")
    assert modules_tab.is_visible(), "Modules tab should be visible for a multi-module report"

    modules_tab.click()
    page.wait_for_selector(".module-card")
    card_titles = page.eval_on_selector_all(
        ".module-card-title", "els => els.map(e => e.textContent.trim())"
    )
    assert card_titles == ["other", "parsers"]

    # Cards are a read-only progress report: no links, no per-module page.
    assert page.eval_on_selector_all(".module-card a", "els => els.length") == 0
    parsers = page.evaluate(
        """() => {
      const card = [...document.querySelectorAll('.module-card')]
        .find(c => c.querySelector('.module-card-title').textContent.trim() === 'parsers');
      return {
        status: card.querySelector('.badge').textContent.trim(),
        statusOnOwnLine: card.querySelector('.badge').getBoundingClientRect().top
          >= card.querySelector('.module-card-title').getBoundingClientRect().bottom,
        layers: [...card.querySelectorAll('.module-layer')].map(l => ({
          layer: l.dataset.layer,
          count: l.querySelector('.module-layer-count').textContent.trim(),
          verdict: l.querySelector('.module-layer-verdict').textContent.trim(),
          bars: l.querySelectorAll('.stat-bar').length,
        })),
      };
    }"""
    )
    assert parsers["status"] in {"COMPLETE", "FAILING", "INCOMPLETE", "NO REQUIREMENTS"}
    assert parsers["statusOnOwnLine"], "status pill should sit below the module name"
    assert parsers["layers"], "parsers should show a progress bar for each declared layer"
    assert all(l["bars"] == 1 and "met" in l["count"] for l in parsers["layers"])
    assert all(l["verdict"] in {"COMPLETE", "FAILING", "INCOMPLETE"} for l in parsers["layers"])

    page.click("#module-list-root .module-card")
    assert page.url.endswith("#/modules"), "clicking a card must not navigate"

    context.close()
    assert not errors, f"page JS errors: {errors}"

def _visible_nav(browser, html_path):
    context = browser.new_context()
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith("file:") else route.abort())
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(html_path.as_uri())
    page.wait_for_selector(".app-nav")
    routes = page.eval_on_selector_all(
        ".app-nav a", "els => els.filter(e => e.offsetParent !== null).map(e => e.getAttribute('data-route'))"
    )
    default_route = page.evaluate("() => window.location.hash || ''")
    context.close()
    assert not errors, f"page JS errors: {errors}"
    return routes, default_route


@pytest.mark.parametrize("tag", ["@scenario:FC-011"])
def test_client_browser_default_config_shows_only_feature_breakdown(tag, tmp_path, browser):
    html = tmp_path / "report.html"
    result = run_tool(FC002_FEATURES, html, unit=FC002_UNIT, ui={"tabs": {}})
    assert result.returncode == 0, result.stderr

    routes, _ = _visible_nav(browser, html)

    assert routes == ["/features"]


@pytest.mark.parametrize("name,route", [("dashboard", "/"), ("pyramid", "/pyramid"), ("failures", "/failures"), ("unlinked", "/unlinked"), ("modules", "/modules")])
@pytest.mark.parametrize("tag", ["@scenario:FC-011"])
def test_client_browser_enabling_a_tab_shows_only_its_nav_link(tag, name, route, tmp_path, browser):
    html = tmp_path / "report.html"
    result = run_tool(
        MODULE_FEATURES, html, unit={"parsers": [MODULE_UNIT_PARSERS]}, ui={"tabs": {name: True}}
    )
    assert result.returncode == 0, result.stderr

    routes, _ = _visible_nav(browser, html)

    assert sorted(routes) == sorted(["/features", route])


@pytest.mark.parametrize("tag", ["@scenario:FC-009"])
def test_client_browser_tree_expand_search_and_sort(tag, tmp_path, browser):
    """Drive the Feature Breakdown tree with real clicks and typing."""
    html = tmp_path / "report.html"
    result = run_tool(MODULE_FEATURES, html, unit={"parsers": [MODULE_UNIT_PARSERS]})
    assert result.returncode == 0, result.stderr

    context = browser.new_context()
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith("file:") else route.abort())
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(html.as_uri())
    page.click(".app-nav a[data-route='/features']")
    page.wait_for_selector("#page-features .tree-row.level-1")

    feature = page.locator("#page-features .tree-row.level-1").first
    scenario_names = lambda: page.eval_on_selector_all(  # noqa: E731
        "#page-features .tree-row.level-2:not(.hidden)",
        "els => els.map(e => e.getAttribute('data-sort-name'))",
    )

    # Expand: clicking a feature summary opens it.
    assert feature.get_attribute("open") is None
    feature.locator(":scope > summary").click()
    assert feature.get_attribute("open") is not None

    all_names = scenario_names()
    assert len(all_names) >= 2

    # Search: typing filters the scenarios; clearing restores them and collapses the tree.
    page.fill("#page-features .tree-filter-input", "e2e coverage")
    assert scenario_names() == [n for n in all_names if "e2e coverage" in n.lower()]
    assert 0 < len(scenario_names()) < len(all_names)
    page.click("#page-features .search-clear")
    assert scenario_names() == all_names
    assert feature.get_attribute("open") is None

    # Sort: the Name header toggles ascending / descending.
    page.click("#page-features button.sort-btn[data-sort-key='name']")
    ascending = scenario_names()
    assert ascending == sorted(ascending)
    page.click("#page-features button.sort-btn[data-sort-key='name']")
    assert scenario_names() == sorted(ascending, reverse=True)

    context.close()
    assert not errors, f"page JS errors: {errors}"
