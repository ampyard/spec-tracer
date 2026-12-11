# AGENTS.md

## What this is

SpecTracer: a Python 3.12+ CLI (`spec_tracer.cli:main`) that collates JUnit XML (unit/integration) and Cucumber JSON (e2e) test results against Gherkin `.feature` files into a self-contained HTML report plus an optional JSON twin. All behavior is driven by a single JSON config file (`spectracer.config.json`); the only CLI argument is an optional config path. It never runs tests — it only parses their output.

## Toolchain

- Managed with **uv** (no pip/pipenv). Use `uv sync --group dev` to install runtime + dev deps.
- There is **no linter or typechecker** configured (no ruff/black/mypy in `pyproject.toml` or the lockfile). Skip any "lint/typecheck" step.

## Commands

```bash
uv sync --group dev                                   # install deps (requires Python 3.12+)
uv run pytest                                         # all unit + integration tests (testpaths=tests)
uv run pytest tests/unit/                             # pure unit tests only
uv run pytest tests/integration/test_fail_on.py       # a single test file
uv run behave features/                               # the repo's own BDD suite (behave)
uv run python build_pyramid.py                        # run the CLI on this repo's dogfood config
uv run python run_local.py                            # reproduce CI end-to-end, see below
uv run python make_screenshots.py                    # regenerate docs/report-*.png from reports/spectracer-report.html (run run_local.py first)
uv build                                              # build wheel into dist/
```

`tests/integration/test_client_browser.py` drives the page (clicks, typing, DOM checks) in a real headless browser and needs Playwright's chromium: `uv run playwright install chromium` (CI does `uv run playwright install --with-deps chromium`). The test skips — never fails — when playwright or the browser is missing.

There is no test runner other than pytest/behave; no `make`, `nox`, or task-runner config.

## The `run_local.py` / CI pipeline

`.github/workflows/ci.yml` is the source of truth; `run_local.py` mirrors it exactly: run unit pytest, per-module unit pytest (one test file → one JUnit XML under `reports/`), integration pytest (same per-module split), then behave per feature/tag combo into `reports/*.json`, then `build_pyramid.py`. If you need the generated report or any `reports/*.xml`/`*.json` to exist, run `uv run python run_local.py` first.

Gotchas:
- `reports/` is **gitignored** — all test-result files that `spectracer.config.json` points at are generated artifacts. Running `build_pyramid.py` against a clean checkout without first running the pipeline will find no results.
- This repo's `spectracer.config.json` sets `error_on_failure: true` and `fail_on: ["pyramid", "e2e_runtime"]`, so `build_pyramid.py` **exits non-zero** when health checks go red. `run_local.py` returns that exit code too. A non-zero exit is not necessarily a code failure.
- CI validates the JSON output against `spectracer-report.schema.json` (Draft 7) with `jsonschema`. That schema is the authoritative contract for `output_json` — change it in lockstep with `spec_tracer/report_model.py` and the tests.

## Test layout (important)

- `tests/unit/` — pure unit tests, no subprocess. Import `spec_tracer.*` directly.
- `tests/integration/` — drive the real CLI by shelling out to `python build_pyramid.py` with a temp config. All of them use `run_tool(...)` from `tests/integration/conftest.py` (that's why they `from conftest import ROOT, run_tool`). They write scratch configs/files under `reports/` and expect `build_pyramid.py` to exist at repo root. The HTML is built by JavaScript in the browser, so don't substring-match it: assert on the embedded report JSON with `load_report(path)` (plus `scenarios`/`requirements`/`completion` helpers) from the same conftest. Anything about real UI behavior belongs in `test_client_browser.py`, which skips — never fails — when Playwright's chromium is missing.
- `tests/fixtures/<case>/` — checked-in feature files and result files (`features/`, `unit.xml`, `integration.xml`, `e2e.json`) that both integration tests and the behave suite read. **Do not rename fixture dirs** — `features/steps/coverage_steps.py` hardcodes a tag→fixture-dir map (`TAG_FIXTURES`).
- `features/` + `features/steps/coverage_steps.py` — behave BDD suite. It is both the tool's end-to-end test suite **and** sample Gherkin input for the dogfood report (`spectracer.config.json` reads `./features`). Scenario ids like `FC-001`, `FC-EDGE-006` must stay in sync between `features/*.feature`, `TAG_FIXTURES`, and the config's module map.

## Linking & tagging model

This is the core logic and easy to get subtly wrong:
- `@id:FC-42` on a **scenario** declares identity. `@scenario:FC-42` on a **test result** links to it. Matching is **exact string equality** on the value only — no `not`/`and`/`or`, no partials, no tag expressions.
- For **e2e results only**, `@id:FC-42` on the result also links (its Cucumber JSON is generated by running the same feature file, so `@id:` is already present verbatim — no need for a duplicate `@scenario:` tag). `@id:` has no linking effect on unit/integration results; `parsers.py` warns if one shows up there.
- `@require-unit[:module]`, `@require-integration[:module]`, `@require-e2e[:module]` declare required coverage layers. Module-scoped results only satisfy same-module requirements; key `""` in config means unscoped. Presence-based: a failed-but-present result still satisfies the requirement.
- Feature-level tags are **not** inherited by scenarios. Scenario Outline parses as a single scenario; Examples rows aren't expanded.

## Module boundaries

- `cli.py` — entrypoint; argument parsing (`<config>` plus repeatable `--meta KEY=VALUE`), config loading/validation (`ui.tabs`, `metadata`); wires the pipeline. Optional tabs (`dashboard`, `pyramid`, `modules`, `failures`, `unlinked`) are opt-in via `ui.tabs` — only Feature Breakdown shows by default (#tabs-opt-in). Run metadata (`metadata` config + `--meta`, CLI wins) lands in the report's top-level `metadata` object and a metadata strip above the pages (#run-metadata).
- `collectors.py` — file discovery (`.feature`/`.xml`/`.json`).
- `parsers.py` — Feature/JUnit/Cucumber parsing.
- `linker.py` — the `@id`/`@scenario` tag matching (`_scenario_ids`, `_result_scenario_tags`).
- `aggregator.py` — views, completion stats, layer stats, health checks, unlinked results. Health check keys are `Progress` (note the capital P), `pyramid`, `end_to_end_runtime`, `unlinked`, `unconfigured_modules`; `cli.py` maps config aliases (`progress`/`e2e_runtime`/`unconfigured_modules`) via `FAIL_ON_ALIASES`. `unconfigured_modules` is binary (pass/fail, no amber) and flags a module-scoped `@require-*:module` naming a module that isn't a registered config key — distinct from `missing` (module configured, zero linked results); see `models.requirement_state` and `aggregator.unconfigured_requirements`.
- `models.py` — `Scenario`, `TestResult`, `ScenarioView`, requirement/completion helpers.
- `renderers.py` — the single static HTML shell: CSS plus the browser-side JS that builds every page from the report JSON embedded in the file (#client-only). Server-side Jinja rendering and the `render_mode` option were removed; `render_mode: "client"` is still accepted as a no-op, any other value is a config error. Feature/scenario Result pills (#result-labels) are COMPLETE/FAILING/INCOMPLETE; the rule lives in JS `outcome()` and in `report_model._rollup_outcome` (which drives module card status) — change both. Per-test rows still use passed/failed/skipped.
- `report_model.py` — JSON report builder (mirrors `spectracer-report.schema.json`). It always runs: the HTML embeds this exact object, and `output_json` just writes it to a file.

## Docs site (`docs/`)

`docs/` is a static HTML site (GitHub Pages, see `docs/CNAME`) — it is documentation, not generated output, and it drifts out of sync silently because nothing builds or tests it. **After any change to tagging/linking rules, config shape, CLI behavior, report contents, or the CI/`run_local.py` pipeline, check whether these need updating too:**
- `docs/tagging.html` — the tagging/linking model (mirrors the "Tagging Convention" section of `README.md`).
- `docs/getting-started.html`, `docs/workflow.html` — step-by-step walkthroughs; they contain worked examples that go stale the same way `README.md` examples do.
- `docs/configuration.html` — config file shape/keys.
- `docs/architecture.html` — module/pipeline description (mirrors "Module boundaries" above).
- `docs/report-*.png` — screenshots of the dogfood report; regenerate with `make_screenshots.py`. The `docs/index.html` hero mock-up and `docs/report.html` alt texts/prose quote their numbers, so update those too.
- `docs/report.html`, `docs/troubleshooting.html`, `docs/ci-cd.html`, `docs/index.html` — report contents, common failure modes, CI recipes, marketing copy; update if the change touches what these describe.

Treat `docs/` the same way you'd treat `README.md`/`AGENTS.md` when they mention the same thing — a change here that isn't reflected there is an incomplete change, not an optional follow-up.

## Style conventions

- Comments reference issues/PRs as `#9`, `#module-scope` style tags — keep this style in new code.
- Dataclasses, `List`/`Dict` from `typing`, static methods on classes (not module functions).
- Release flow (`.github/workflows/release.yml`) bumps the version via `sed` in `pyproject.toml` only (the docs hero deliberately shows no version number) — don't hand-edit the version string inconsistently.
