from datetime import datetime, timezone
from typing import Dict, List, Optional, Set

from spec_tracer.models import (
    ScenarioView,
    TestResult,
    completion_fraction,
    requirement_satisfied,
    requirement_state,
)

SCHEMA_VERSION = "5"

_MODULE_LAYERS = ("unit", "integration", "e2e")


def _rollup_outcome(satisfied: int, total: int, results: List[TestResult]) -> dict:
    """#result-labels: COMPLETE / FAILING / INCOMPLETE rollup.

    INCOMPLETE: not every requirement is met (or a result was skipped).
    FAILING: all requirements met but at least one linked result failed.
    COMPLETE: all requirements met and every linked result passed.

    The client renderer's ``outcome()`` applies the same rule per feature and
    scenario row — change both together.
    """
    if satisfied < total or any(r.status == "skipped" for r in results):
        status = "incomplete"
    elif any(r.status == "failed" for r in results):
        status = "failing"
    else:
        status = "complete"
    # INCOMPLETE keeps failures visible as a bare count.
    failed = sum(1 for r in results if r.status == "failed") if status == "incomplete" else 0
    return {"status": status, "failed": failed}

_HEALTH_STATUS_RANK = {"pass": 0, "warn": 1, "fail": 2}
_HEALTH_STATUS_LABEL = {"pass": "green", "warn": "amber", "fail": "red"}


def _duration_ms(result: TestResult) -> float:
    return result.duration * 1000


def _result_dict(result: TestResult) -> dict:
    data = {
        "layer": result.layer,
        "testId": result.name,
        "name": result.name,
        "status": result.status,
    }
    if result.module:
        data["module"] = result.module
    if result.duration:
        data["duration"] = _duration_ms(result)
    if result.status == "failed" and result.failure_message:
        data["failureMessage"] = result.failure_message
    return data


def _requirements(view: ScenarioView, known_modules: Optional[Dict[str, Set[str]]] = None) -> List[dict]:
    requirements = []
    for req in view.scenario.required_layers:
        state = requirement_state(req, view.linked_results, known_modules)
        entry = {"layer": req.layer, "satisfied": state == "ok"}
        if req.module:
            entry["module"] = req.module
        # Only present when a config cross-check ran and flagged the module as
        # unregistered — additive so reports built without known_modules (or
        # where nothing is unconfigured) keep the old requirement shape (#8).
        if state == "unconfigured":
            entry["unconfigured"] = True
        requirements.append(entry)
    return requirements


def _scenario_result(view: ScenarioView, known_modules: Optional[Dict[str, Set[str]]] = None) -> dict:
    return {
        "name": view.scenario.name,
        "tags": list(view.scenario.tags),
        "raw_tags": list(view.scenario.raw_tags),
        "requirements": _requirements(view, known_modules),
        "results": [_result_dict(result) for result in view.linked_results],
        "steps": list(view.scenario.steps),
    }


def _features(views: List[ScenarioView], feature_files: dict, known_modules: Optional[Dict[str, Set[str]]] = None) -> List[dict]:
    order: List[str] = []
    by_feature: dict = {}
    for view in views:
        name = view.scenario.feature
        if name not in by_feature:
            by_feature[name] = []
            order.append(name)
        by_feature[name].append(_scenario_result(view, known_modules))
    return [
        {
            "name": name,
            "file": feature_files.get(name, ""),
            "scenarios": by_feature[name],
        }
        for name in order
    ]


def _layer_stats(layer_stats: List[dict]) -> dict:
    return {
        metric["name"]: {
            "testCount": metric["count"],
            "duration": metric["duration"] * 1000,
            "passRate": metric["pass_pct"],
        }
        for metric in layer_stats
    }


def _layer_stats_detail(layer_stats: List[dict]) -> List[dict]:
    """Full per-layer stats in presentation order (``LAYER_ORDER``).

    The render contract for the Test Pyramid page and the pyramid health card.
    ``summary.pyramid`` stays a lean CI-facing rollup; this carries everything
    the tree tier needs (pass/fail/skip split, width, duration) (#36).
    """
    return [
        {
            "name": metric["name"],
            "count": metric["count"],
            "passed": metric["passed"],
            "failed": metric["failed"],
            "skipped": metric["skipped"],
            "duration": metric["duration"] * 1000,
            "passRate": metric["pass_pct"],
            "failRate": metric["fail_pct"],
            "skipRate": metric["skip_pct"],
            "widthPct": metric["width_pct"],
        }
        for metric in layer_stats
    ]


def _health_checks(health_checks: dict) -> List[dict]:
    """Individual health-check cards in display order.

    The render contract for the dashboard Health Check grid (#36). Keeps the
    same order as ``ReportAggregator.health_checks`` so the client renderer can
    reproduce the card sequence without re-deriving statuses.
    """
    checks = []
    for key, item in health_checks.items():
        entry = {
            "key": key,
            "status": item["status"],
            "message": item["message"],
            "value": item["value"],
        }
        if item.get("layers"):
            entry["layers"] = item["layers"]
        checks.append(entry)
    return checks


def _health_summary(health_checks: dict) -> dict:
    worst_status = "pass"
    reasons: List[str] = []
    for check in health_checks.values():
        if check["status"] != "pass":
            reasons.append(check["message"])
        if _HEALTH_STATUS_RANK[check["status"]] > _HEALTH_STATUS_RANK[worst_status]:
            worst_status = check["status"]
    return {"status": _HEALTH_STATUS_LABEL[worst_status], "reasons": reasons}


def _unlinked_tests(unlinked_results: List[TestResult]) -> List[dict]:
    entries = []
    for result in unlinked_results:
        entry = {
            "layer": result.layer,
            "testId": result.name,
            "name": result.name,
            "status": result.status,
            "tags": list(result.tags),
        }
        if result.module:
            entry["module"] = result.module
        if result.duration:
            entry["duration"] = _duration_ms(result)
        entries.append(entry)
    return entries


def _configured_modules(config: dict) -> List[str]:
    """The module keys in config, in display order.

    A module is a key under ``unit``/``integration``/``e2e`` (#module-cards:
    a module card reports every layer the module declares). The unscoped
    ``""`` key is not a service. Keys are de-duplicated across layers and
    sorted case-insensitively.
    """
    seen: Set[str] = set()
    keys: List[str] = []
    for layer in _MODULE_LAYERS:
        for key in config.get(layer, {}):
            if not key:
                continue
            folded = key.lower()
            if folded not in seen:
                seen.add(folded)
                keys.append(key)
    keys.sort(key=str.lower)
    return keys


def _module_requirements_raw(view: ScenarioView, module: str, layer: str) -> List:
    return [
        req
        for req in view.scenario.required_layers
        if req.layer == layer and req.module and req.module.lower() == module
    ]


def _module_results(view: ScenarioView, module: str) -> List[TestResult]:
    """The linked results of a scenario registered under ``module`` (any layer)."""
    return [
        result
        for result in view.linked_results
        if result.module and result.module.lower() == module
    ]


def _modules(
    config: dict,
    views: List[ScenarioView],
    unlinked_results: List[TestResult],
) -> List[dict]:
    """Per-module progress cards for the ``#/modules`` tab (#module-cards).

    One entry per configured module key. ``layers`` lists only the layers the
    module *declares* (``@require-<layer>:<module>``), each with how many
    declarations are needed (``required``) and how many are met by a linked
    result of that layer + module (``met``, presence-based like the feature
    tree). Each layer also carries its own ``status``; the card ``status`` is the
    single COMPLETE / FAILING / INCOMPLETE rollup
    (same rule as the tree's Result pill, #result-labels), or ``none`` when the
    module declares nothing.
    """
    entries = []
    for key in _configured_modules(config):
        module = key.lower()
        results = [r for view in views for r in _module_results(view, module)]

        layers = []
        satisfied = 0
        total = 0
        for layer in _MODULE_LAYERS:
            reqs = [
                (req, view)
                for view in views
                for req in _module_requirements_raw(view, module, layer)
            ]
            if not reqs:
                continue
            met = sum(
                1 for req, view in reqs if requirement_satisfied(req, view.linked_results)
            )
            layer_results = [r for r in results if r.layer == layer]
            layers.append(
                {
                    "layer": layer,
                    # Same COMPLETE/FAILING/INCOMPLETE rule as the card status,
                    # scoped to this layer's requirements and results.
                    "status": _rollup_outcome(met, len(reqs), layer_results)["status"],
                    "required": len(reqs),
                    "met": met,
                    "failed": sum(1 for r in layer_results if r.status == "failed"),
                    "skipped": sum(1 for r in layer_results if r.status == "skipped"),
                }
            )
            satisfied += met
            total += len(reqs)

        if total:
            outcome = _rollup_outcome(satisfied, total, results)
            status, failed = outcome["status"], outcome["failed"]
        else:
            status, failed = "none", 0

        unlinked = sum(
            1
            for r in unlinked_results
            if r.module and r.module.lower() == module
        )

        entries.append(
            {
                "key": key,
                "status": status,
                "failed": failed,
                "layers": layers,
                "unlinked": unlinked,
            }
        )
    return entries


def build_report(
    config: dict,
    views: List[ScenarioView],
    stats: dict,
    layer_stats: List[dict],
    health_checks: dict,
    unlinked_results: List[TestResult],
    feature_files: dict | None = None,
    known_modules: Optional[Dict[str, Set[str]]] = None,
) -> dict:
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "config": config,
        "metadata": dict(config.get("metadata", {})),
        "summary": {
            "completion": {
                "tested": stats["complete"],
                "total": stats["total"],
                "percent": stats["percentage"],
                "pct": stats["pct"],
                "satisfied": stats["satisfied"],
                "required": stats["required"],
            },
            "pyramid": _layer_stats(layer_stats),
            "layerStats": _layer_stats_detail(layer_stats),
            "health": _health_summary(health_checks),
            "healthChecks": _health_checks(health_checks),
        },
        "features": _features(views, feature_files or {}, known_modules),
        "modules": _modules(config, views, unlinked_results),
        "unlinkedTests": _unlinked_tests(unlinked_results),
    }
