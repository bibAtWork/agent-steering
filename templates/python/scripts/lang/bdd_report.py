"""pytest plugin (loaded by verify.py with -p): writes the result of every Gherkin scenario to $BDD_REPORT."""
import json
import os

import pytest

RUNS: dict[str, dict[str, object]] = {}
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def pytest_bdd_before_scenario(request, feature, scenario):
    tags = set(feature.tags) | set(scenario.tags)
    rule = getattr(scenario, "rule", None)
    tags |= set(getattr(rule, "tags", ()))
    RUNS[request.node.nodeid] = {
        "name": scenario.name,
        "uri": os.path.relpath(os.path.realpath(feature.filename), ROOT).replace(os.sep, "/"),
        "tags": sorted(f"@{tag}" for tag in tags),
        "status": "PASSED",
    }


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    run = RUNS.get(item.nodeid)
    if run is not None and run["status"] == "PASSED" and not report.passed:
        run["status"] = "SKIPPED" if report.skipped else "FAILED"
    return report


def pytest_sessionfinish(session):
    target = os.environ.get("BDD_REPORT")
    if target:
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(list(RUNS.values()), handle, indent=1)
