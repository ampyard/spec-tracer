# SpecTracer

<div align="center">
<img src="docs/hero-image.png" style="align: center; width:50%; height: auto"></img>

<p>

[![MIT license](https://img.shields.io/badge/License-MIT-blue.svg)](https://lbesson.mit-license.org/)   [![CI](https://github.com/ampyard/spec-tracer/actions/workflows/ci.yml/badge.svg)](https://github.com/ampyard/spec-tracer/actions/workflows/ci.yml)

</p>
</div>

A CLI tool that takes your Gherkin `.feature` files as the source of truth for what needs testing, then collates test results from your **Unit**, **Integration**, and **E2E** suites into a single, self-contained HTML report — plus an optional machine-readable JSON twin for CI automation.

Feature files define the scope. Tags on scenarios link them to test results across layers. The report shows:

- What percentage of scenarios actually have test completion (the headline metric).
- Where that coverage exists across layers (per-scenario pass/fail/skip breakdown).
- The overall test pyramid — test count, duration, and pass rate per layer.
- Every failure's stack trace, in one place.

An optional JSON report (conforming to [`spectracer-report.schema.json`](spectracer-report.schema.json)) mirrors the same data for scripting — PR bots, custom gating, dashboards — without scraping HTML.

The tool is tech-stack agnostic: it only needs Gherkin `.feature` files, JUnit XML, and Cucumber JSON, so it works regardless of what languages or frameworks produced them.

## Why

- **Fragmented visibility** — unit, integration, and E2E tests usually live in different directories or repos, with no single view of overall coverage.
- **Inverted pyramids** — teams unknowingly accumulate slow E2E tests instead of fast unit tests, and don't notice until CI is painfully slow.
- **No traceability** — it's hard to know if a specific business scenario is actually complete across all the layers it should.
- **Tooling lock-in** — most reporting tools are tied to one framework (Allure for Java, Cypress Dashboard for Cypress). This one isn't.

## Installation

Requires Python 3.12+.

```bash
pip install spec-tracer
```

Or with uv:

```bash
uv pip install spec-tracer
```

Once installed, the `spec-tracer` CLI is available globally.

### From source

```bash
git clone https://github.com/ampyard/spec-tracer.git
cd spec-tracer
uv sync
```

To build a wheel for local testing:

```bash
uv build
```

The wheel is written to `dist/spec_tracer-*.whl`. Install it with `uv pip install dist/*.whl`.

To run this repo's own test suite and regenerate its dogfooded report (`reports/spectracer-report.html`), matching what CI does:

```bash
uv sync --group dev
uv run python run_local.py
```

## Quick Start

1. Write `.feature` files describing your scenarios, tagged so test results can link back to them (see [Tagging Convention](#tagging-convention) below).
2. Run your test suites and produce JUnit XML (unit/integration) and/or Cucumber JSON (E2E) output.
3. Create a `spectracer.config.json` in your project root:

   ```json
   {
     "features": ["./features"],
     "unit": { "": ["./reports/unit.xml"] },
     "integration": { "": ["./reports/integration.xml"] },
     "e2e": { "": ["./reports/e2e.json"] },
     "output": "./report.html"
   }
   ```

4. Run the tool:

   ```bash
   uv run spec-tracer
   ```

   It auto-discovers `spectracer.config.json` in the current directory — no flags needed. Open the generated `report.html` in a browser.

To point at a config file with a different name or location, pass it as the only argument:

```bash
uv run spec-tracer path/to/other-config.json
```

To stamp the report with run details (build number, run time, …), add repeatable `--meta KEY=VALUE` arguments:

```bash
uv run spec-tracer --meta build=1234 --meta "run time=2026-10-16T10:00:00Z"
```

> **Note on shells:** use forward slashes (`./spectracer.config.json`) or a bare filename. A leading `.\` (PowerShell-style) can be mangled by POSIX-style shells (Git Bash, WSL), since backslash is their escape character there.

## Tagging Convention

Feature files and test results connect via **paired identity tags** (`@id:` on scenarios, `@scenario:` on results) and **layer requirement tags** (`@require-*`). There are three tag roles:

```gherkin
Feature: User Login

  @id:FC-42 @regression @require-unit:auth @require-integration:auth @require-e2e:auth
  Scenario: Successful login with valid credentials
    Given the user is on the login page
    When they enter valid credentials
    Then they should be redirected to the dashboard

  @id:FC-43
  Scenario: Login with invalid password shows error
    Given the user is on the login page
    When they enter an invalid password
    Then an error message should be displayed
```

- **Scenario identity tags** (`@id:FC-42`) — placed on Gherkin scenarios. Declares the scenario's stable identity.
- **Test reference tags** (`@scenario:FC-42`) — placed on test results (via pytest markers, test names, or annotations). A result with `@scenario:FC-42` links to any scenario carrying `@id:FC-42`. For e2e results, this is optional: since the e2e runner executes the same feature file, its Cucumber JSON already carries the scenario's `@id:FC-42` tag verbatim, and that alone is enough to link — no duplicate `@scenario:` tag needed. Unit/integration results, which come from separate test files, still require an explicit `@scenario:` tag.
- **Layer requirement tags** (`@require-unit`, `@require-integration`, `@require-e2e`) — declare which layers *must* have coverage for this scenario. These are never used for linking, and the tool flags any declared layer that ends up with zero linked results.

### Module-scoped requirements

`@require-unit`, `@require-integration`, and `@require-e2e` accept an optional `:modulename` suffix, e.g. `@require-unit:auth` or `@require-e2e:checkout`. This pairs with module-keyed entries in the config file's `unit`/`integration`/`e2e` objects (see below) — a module-scoped requirement is only satisfied by a result registered under that exact module. An unscoped result (config key `""`) never satisfies it, and a bare `@require-unit` / `@require-e2e` (no module) is satisfied by any linked result for that layer regardless of module.

### Matching rules

- **Prefix-filtered** — only `@scenario:VALUE` on results and `@id:VALUE` on scenarios participate. `@regression`, `@smoke`, and other tags are ignored during linking.
- **Exact VALUE match** — `@scenario:FC-42` matches `@id:FC-42` only, not `@id:FC-4` or `@id:FC-42-smoke`.
- **OR logic within prefixed tags** — a result tagged `[@scenario:FC-42, @scenario:FC-43]` links to any scenario carrying either `@id:FC-42` or `@id:FC-43`.
- **Scenario tags only** — tags on the `Feature:` line are **not** inherited by scenarios.
- **`@require-*` tags** are excluded from linking — no collision with linking tags is possible.
- **Tag collisions link everywhere** — if two scenarios (in the same or different feature files) share an `@id:` value, one matching test result links to both.

### Where the tool looks for tags in test results

- **JUnit XML (unit/integration):** the `name` attribute, `classname` attribute, or `<properties><property>` elements — whichever your framework populates.
- **Cucumber JSON (any layer):** the native scenario-level `tags` array. Unit and integration layers can be BDD-based too — a unit/integration-level Gherkin scenario tagged `@scenario:FC-42` (instead of a JUnit test carrying that tag) links to the e2e scenario the same way, as long as the scenario itself is made to pass. For e2e results, both `@scenario:FC-42` and `@id:FC-42` link (the latter lets an e2e feature file's own identity tag double as the link, with no separate tag needed). For unit/integration results, only `@scenario:` matters; `@id:` has no effect outside files listed under `features`, and the tool prints a warning if a non-e2e result carries one (usually a copy-paste leftover from an e2e-style feature file).

## Configuration File

The tool is configured entirely through a JSON file — there are no CLI flags. Default filename is `spectracer.config.json` at the project root; pass an explicit path as the sole CLI argument to use a different one.

```json
{
  "features": ["./features"],
  "unit": {
    "": ["./reports/unit.xml"],
    "billing": ["./reports/billing-unit.xml"]
  },
  "integration": {
    "": ["./reports/integration.xml"]
  },
  "e2e": {
    "": ["./reports/e2e.json"],
    "checkout": ["./reports/checkout-e2e.json"]
  },
  "output": "./report.html",
  "output_json": "./report.json",
  "render_mode": "server",
  "error_on_failure": false,
  "fail_on": ["pyramid", "e2e_runtime"],
  "health_checks": {
    "progress_threshold_green": 80,
    "progress_threshold_amber": 50,
    "e2e_duration_amber_seconds": 600,
    "e2e_duration_red_seconds": 1800
  },
  "ui": {
    "tabs": {
      "dashboard": true,
      "pyramid": true,
      "modules": false,
      "failures": true,
      "unlinked": false
    }
  },
  "metadata": {
    "build": "1234",
    "environment": "staging"
  }
}
```

| Key | Required | Description |
|---|---|---|
| `features` | Yes | Array of Gherkin `.feature` file or directory paths (directories are searched recursively). |
| `unit` | No | Object keyed by module name. Each value is an array of JUnit XML and/or Cucumber JSON file/directory paths — format is auto-detected per file (by extension, falling back to content sniffing for extensionless paths), so a module can mix both. Use `""` as the key for results not tied to any module. Matched against `@require-unit` / `@require-unit:<module>` tags. |
| `integration` | No | Same shape as `unit` (JUnit XML and/or Cucumber JSON, auto-detected), matched against `@require-integration` / `@require-integration:<module>` tags. |
| `e2e` | No | Same shape as `unit`, but for Cucumber JSON file/directory paths. Matched against `@require-e2e` / `@require-e2e:<module>` tags. |
| `output` | Yes | Path for the generated HTML report. Created if the parent directory doesn't exist; overwritten if it already exists. |
| `output_json` | No | Path for a machine-readable JSON report, conforming to [`spectracer-report.schema.json`](spectracer-report.schema.json). Omit to skip JSON output entirely (default). Same directory-creation/overwrite semantics as `output`. |
| `render_mode` | No | How the HTML report is rendered. `server` (default) — the pages are fully rendered by Python. `client` — the HTML embeds the report JSON inline and a small script builds the same five pages in the browser; the JSON is then built even when `output_json` is omitted. Any other value is a config error. |
| `error_on_failure` | No | If `true`, exit non-zero when any test result is a failure. Default: `false`. |
| `default_e2e_requirement` | No | Boolean. When `false`, a scenario with no `@require-*` tag declares no required layers (and counts as complete) instead of defaulting to an unscoped `@require-e2e`. Default: `true`. Can also be set on the command line with `--default-e2e-requirement` / `--no-default-e2e-requirement`, which overrides the config file. |
| `fail_on` | No | Array of health checks that gate CI. If any listed check reports a failing (red) status, the tool exits `1`. Accepted values: `progress`, `pyramid`, `e2e_runtime`, `unconfigured_modules`. Amber (warn) never gates — only red does. Independent of and additive to `error_on_failure`; either one exiting non-zero fails the build. Any other value is a config error. Default: none (health checks stay visual-only). |
| `health_checks` | No | Overrides for the default thresholds shown above. |
| `ui.tabs` | No | Opt-in visibility of the optional tabs. Boolean keys: `dashboard`, `pyramid`, `modules` (client render mode, 2+ modules), `failures`, `unlinked`. **Every tab defaults to `false`** — by default only Feature Breakdown (always shown) appears. Landing page: Dashboard, else Test Pyramid, else Feature Breakdown. Unknown keys / non-booleans are config errors. |
| `metadata` | No | Free-form `key: value` object (scalars) describing the run — build number, run time, etc. `--meta KEY=VALUE` arguments (repeatable, `-m`) are merged on top, CLI winning. Shown in a strip above the report pages and in the JSON report's top-level `metadata`. |

## The Report

The generated HTML is a single self-contained file (all CSS/JS inlined — a monospace font loads from a CDN with a system fallback — safe to email or archive) with five sections. Only Feature Breakdown is shown by default; the Coverage Progress Summary (Dashboard), Global Pyramid Dashboard (Test Pyramid), Modules, Failure Breakdown and Unlinked Tests tabs are enabled via [`ui.tabs`](#configuration-file). Run metadata from `metadata` / `--meta` appears in a strip above the pages.

By default (or with `render_mode: "server"`), Python renders the pages at build time, so the HTML works even if JavaScript is disabled. With `render_mode: "client"`, the report is instead embedded in the HTML as a `<script type="application/json">` block and the pages are built by a small script in the browser — the file is smaller, navigation is instant (no re-generation per filter/route), and the embedded JSON is byte-for-byte the same report `output_json` writes, so the two stay in lockstep.

You can see what SpecTracer produces without running anything yourself. **[Open the live sample report](https://artifact.ci/artifact/blob/ampyard/spec-tracer/branch/main/reports/spectracer-report.html)** — it's exactly the same HTML your own output will look like, showing all five pages including coverage progress, pyramid dashboard, feature traceability matrix, failure breakdown, and unlinked tests.

<img src="docs/report-features.png" alt="SpecTracer report Feature Traceability view" style="max-width:100%;border-radius:12px;margin:1rem 0;">

1. **Coverage Progress Summary** — headline stats for declared-tests matched and scenarios fully matched, plus the five health checks. Color-coded green/amber/red using the configurable thresholds.
2. **Global Pyramid Dashboard** — a 3-tier visualization (E2E / Integration / Unit) with test counts, duration, and pass rate per layer, plus health indicators for an inverted pyramid or an E2E layer with excessive runtime.
3. **Feature Traceability & Scenario Matrix** — a searchable, expandable tree: Feature → Scenario → Layer results, with full Gherkin text, declared layer requirements (✓/✗), and per-test pass/fail/skip status. Feature and scenario rows carry a rolled-up **Result** pill: `COMPLETE` (all requirements met, all results pass), `FAILING` (all requirements met, some results fail), or `INCOMPLETE` (requirements not all met, or a result skipped); an `INCOMPLETE` row with failing results also shows an “N failed” count. Per-test rows keep Passed/Failed/Skipped. (Failure stack traces live on the Failure Breakdown page.)
4. **Modules** *(client mode only)* — when `ui.tabs.modules` is enabled and the config registers at least one *unit/integration* module, a per-module page appears (one card per module: completion, unit/integration pyramid, unlinked count, worst status), each deep-linking to a `#/modules/<key>` Feature Breakdown scoped to that module. E2E is fleet-level and never appears on a module card.
5. **Detailed Failure Breakdown** — every failed test across all layers, with feature/scenario context and full stack trace on expand.
6. **Unlinked Tests** — test results whose tags didn't match any scenario, to help catch orphaned or mis-tagged tests.

## Machine-Readable JSON Report

Setting `output_json` in the config produces a JSON file alongside the HTML report, built from the exact same internal data — the two outputs can never drift apart. It conforms to [`spectracer-report.schema.json`](spectracer-report.schema.json) (Draft 7), which is the authoritative contract; the highlights:

- `summary.completion` / `summary.pyramid` / `summary.health` — the headline stats, per-layer stats, and health status (`green`/`amber`/`red` with `reasons[]`) shown on the HTML dashboard. Note that `summary.completion.percent` is the *declared tests matched* percentage (satisfied/required); `tested`/`total` are scenario counts and `percent` is not `tested / total`.
- `summary.layerStats` / `summary.healthChecks` — the full per-layer detail (counts, pass/fail/skip rates, duration) and the per-card health checks (status, message, value, and layer breakdown for the pyramid card) that the dashboard renders. `summary.health.health` still carries the legacy green/amber/red `reasons[]` summary.
- `features[].scenarios[].results[]` — every linked test result per scenario, with `module`, `duration` (milliseconds), `steps[]` (Cucumber steps when the source was a `.json` result) and `failureMessage` **omitted** rather than `null` when not available, and layer requirement satisfaction under `requirements[]`.
- `unlinkedTests[]` — the same orphaned results shown in the HTML report's "Unlinked Tests" page, now with each result's `status` and `duration` (milliseconds).
- `modules[]` — one entry per configured *unit/integration* module key (unscoped `""` excluded, E2E never included), carrying that module's completion, its unit/integration-only pyramid, its unlinked count, and a rolled-up `worst` status (`passed` / `skipped` / `failed` / `none`). This powers the Modules page.
- `config` — a verbatim echo of the resolved config used to produce the report, for provenance if the JSON is archived independently of the repo.

With `render_mode: "client"`, this same report object is embedded inline in the output HTML (never a separate file unless `output_json` is also set), so a single self-contained file carries both the machine-readable report and its rendered pages.

```json
{
  "features": ["./features"],
  "unit": { "": ["./reports/unit.xml"] },
  "e2e": { "": ["./reports/e2e.json"] },
  "output": "./report.html",
  "output_json": "./report.json"
}
```

Useful for PR bots, custom CI gating beyond `error_on_failure`, or feeding coverage numbers into a dashboard — without scraping the HTML.

## Historical Trends

`output_json` already emits `summary.completion` / `summary.pyramid` / `summary.health` on every run — point your CI at whatever metrics system your team already has and post that block after each report is generated:

```yaml
- name: Generate report
  run: spec-tracer

- name: Post coverage metrics
  run: |
    curl -X POST "$METRICS_ENDPOINT" \
      -H "Content-Type: application/json" \
      -d @reports/spectracer-report.json
```

That's the whole integration — one `curl` (or your metrics SDK's equivalent) reading a file that already exists. Whatever's on the receiving end (Grafana, Datadog, an internal dashboard, even a spreadsheet webhook) owns the history, the retention policy, and the charting. See the [CI/CD guide](docs/ci-cd.html#trends) for a worked example.

## Behavior Reference

| Scenario | Behavior |
|---|---|
| No config file found and none specified | Errors out — a config file is mandatory. |
| Config missing `features` or `output` | Errors out — both are mandatory keys. |
| Empty or missing test result path | Silently ignored (zero tests for that layer). |
| Malformed JUnit XML | Aborts with a clear error message naming the offending file. |
| Malformed Cucumber JSON | Aborts on the JSON decode error (the message is not contextualized with the file path). |
| Test matches no scenario | Listed in "Unlinked Tests". |
| Scenario matches no test | Shown as "incomplete". |
| Scenario has `@require-*` but no matching test | That layer is flagged as missing. |
| Module-scoped `@require-*:module` names a module that isn't a registered config key | Flagged as **unconfigured**, distinct from missing — almost always a config typo, not a coverage gap. Counted by the "Unconfigured modules" health check. |
| Feature-level tags | Not inherited by scenarios — only scenario-level tags are used for matching. |
| Scenario Outline / Examples | Parsed as a single scenario named from the `Scenario Outline:` line; expanded Examples rows are not individually parsed. |
| `Rule:`, `Background:`, non-English dialects | Deferred to whatever your Gherkin/E2E framework does with them — the tool only understands `Feature:`, tags, `Scenario:` / `Scenario Outline:`, and steps. |
| Unicode / special characters | Preserved, HTML-escaped in the report. |

## What This Tool Doesn't Do

- **Not a test runner** — it only parses results after your tests have already run.
- **Not a source-code parser** — it never reads your `.java`/`.py`/`.js` files, only `.feature` files and test-result output.
- **No tag expressions** — matching is exact string equality only; no `not`/`and`/`or` boolean tag logic.
