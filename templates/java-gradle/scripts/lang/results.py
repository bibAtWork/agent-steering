#!/usr/bin/env python3
"""Writes build/verify/results/<check id> and build/verify/gherkin.json from one Gradle run.

Usage: results.py <gradle log written with --console=plain>
Sources: task outcomes in the log, JUnit XML in build/test-results/test, Cucumber messages in build/cucumber.
"""
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ElementTree

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RESULTS = os.path.join(ROOT, "build", "verify", "results")
GHERKIN = os.path.join(ROOT, "build", "verify", "gherkin.json")
JUNIT = os.path.join(ROOT, "build", "test-results", "test", "TEST-*.xml")
MESSAGES = os.path.join(ROOT, "build", "cucumber", "run.ndjson")
TASK_CHECKS = {
    "FF-MNT-FORMAT": ["formatCheck"],
    "FF-MNT-STYLE": ["checkstyleMain", "checkstyleTest"],
    "FF-MNT-COVERAGE": ["jacocoTestCoverageVerification"],
    "FF-MNT-MUTATION": ["pitest"],
    "FF-REL-NULLNESS": ["compileJava"],
    "FF-SEC-SAST": ["spotbugsMain"],
}
FAILURE_DETAIL = {
    "jacocoTestCoverageVerification": r"Rule violated for .*",
    "pitest": r"Mutation score of .*",
    "compileJava": r"\[NullAway\].*",
    "spotbugsMain": r"\d+ SpotBugs violations? (were|was) found.*",
}
# A gate task with nothing to check counts as failed (N3), except style checks of an empty source set.
MAY_HAVE_NO_SOURCE = {"checkstyleMain", "checkstyleTest"}
TASK_LINE = re.compile(r"^> Task :(\S+)(?: (.+))?$")
STATUS_RANK = ["PASSED", "SKIPPED", "PENDING", "UNDEFINED", "AMBIGUOUS", "UNKNOWN", "FAILED"]


def record(check, text):
    with open(os.path.join(RESULTS, check), "w", encoding="utf-8") as handle:
        handle.write(text + "\n")


def task_outcomes(log):
    outcomes = {}
    for line in log.splitlines():
        match = TASK_LINE.match(line.strip())
        if match:
            outcomes[match.group(1)] = (match.group(2) or "").strip()
    return outcomes


SOURCES = {"checkstyleMain": "src/main/java", "checkstyleTest": "src/test/java"}


def has_java(folder):
    for _, _, files in os.walk(os.path.join(ROOT, folder)):
        if any(name.endswith(".java") for name in files):
            return True
    return False


def task_result(tasks, outcomes, log):
    for task in tasks:
        outcome = outcomes.get(task)
        if outcome is None:
            return f"fail {task} did not run"
        # NO-SOURCE is fine for a style check only when there really is no code to check (round 3, #9).
        nothing_to_check = task in MAY_HAVE_NO_SOURCE and not has_java(SOURCES.get(task, "src"))
        if outcome in ("FAILED", "SKIPPED") or (outcome == "NO-SOURCE" and not nothing_to_check):
            detail = re.search(FAILURE_DETAIL[task], log) if task in FAILURE_DETAIL else None
            return f"fail {task} {outcome.lower()}" + (f": {detail.group(0)}" if detail else "")
    return "pass"


def junit_cases():
    cases = []
    for report in glob.glob(JUNIT):
        for case in ElementTree.parse(report).getroot().iter("testcase"):
            failed = case.find("failure") is not None or case.find("error") is not None
            cases.append({"class": case.get("classname", ""), "name": case.get("name", ""), "failed": failed,
                          "skipped": case.find("skipped") is not None})
    return cases


STEP_ANNOTATION = re.compile(r"@(?:io\.cucumber\.java\.\w+\.)?(Given|When|Then|And|But)\s*\(")
METHOD = re.compile(r"^\s*(?:(?:public|protected|private|static|final|synchronized)\s+)*[\w<>\[\],.? ]+\s+(\w+)\s*\(")
PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;")


def step_keywords():
    """(class name, method name) -> keywords of its Cucumber annotations, from the test sources."""
    keywords = {}
    for folder, _, files in os.walk(os.path.join(ROOT, "src", "test", "java")):
        for name in files:
            if not name.endswith(".java"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
            package, pending = "", set()
            for line in lines:
                match = PACKAGE.match(line)
                if match:
                    package = match.group(1) + "."
                pending.update(STEP_ANNOTATION.findall(line))
                method = None if line.lstrip().startswith("@") else METHOD.match(line)
                if pending and method:
                    keywords.setdefault((package + name[:-5], method.group(1)), set()).update(pending)
                    pending = set()
    return keywords


def outcome_step_problems(pickles, steps, definitions):
    """A Then line must be implemented by a @Then method: only those must assert (StepDefinitionTest).
    Cucumber matches steps by text, so a @Given method could otherwise implement a Then line (round 3, #10)."""
    if any("type" not in step for pickle in pickles.values() for step in pickle["steps"]):
        return ["cannot tell Then steps: the Cucumber messages have no step types (update Cucumber)"]
    keywords, problems = step_keywords(), []
    for pickle in pickles.values():
        for step in pickle["steps"]:
            if step["type"] != "Outcome":
                continue
            for definition in steps.get(step["id"], []):
                method = definitions.get(definition)
                found = keywords.get(method, set()) if method else set()
                if "Then" not in found:
                    shown = f"@{'/@'.join(sorted(found))} " if found else ""
                    problems.append(f"Then step '{step.get('text')}' is implemented by {shown}"
                                    f"{'.'.join(method) if method else definition}, not a @Then method")
    return problems


def gherkin_runs():
    """Per Cucumber pickle: name, uri, tags, worst step status. None if no messages were written."""
    if not os.path.exists(MESSAGES):
        return None, set(), []
    pickles, cases, started, status, features = {}, {}, {}, {}, set()
    steps, definitions = {}, {}
    with open(MESSAGES, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            envelope = json.loads(line)
            if "gherkinDocument" in envelope:
                features.add((envelope["gherkinDocument"].get("feature") or {}).get("name", ""))
            elif "pickle" in envelope:
                pickle = envelope["pickle"]
                pickles[pickle["id"]] = {"name": pickle["name"], "uri": pickle.get("uri", ""),
                                         "tags": [tag["name"] for tag in pickle.get("tags", [])],
                                         "steps": pickle.get("steps", [])}
            elif "stepDefinition" in envelope:
                definition = envelope["stepDefinition"]
                java = (definition.get("sourceReference") or {}).get("javaMethod") or {}
                if java:
                    definitions[definition["id"]] = (java.get("className"), java.get("methodName"))
            elif "testCase" in envelope:
                cases[envelope["testCase"]["id"]] = envelope["testCase"]["pickleId"]
                for test_step in envelope["testCase"].get("testSteps", []):
                    if test_step.get("pickleStepId"):
                        steps[test_step["pickleStepId"]] = test_step.get("stepDefinitionIds", [])
            elif "testCaseStarted" in envelope:
                started[envelope["testCaseStarted"]["id"]] = cases.get(envelope["testCaseStarted"]["testCaseId"])
            elif "testStepFinished" in envelope:
                finished = envelope["testStepFinished"]
                pickle_id = started.get(finished["testCaseStartedId"])
                step = finished["testStepResult"]["status"]
                previous = status.get(pickle_id, "PASSED")
                status[pickle_id] = max(previous, step, key=lambda s: STATUS_RANK.index(s) if s in STATUS_RANK else 5)
    runs = [{key: value for key, value in dict(pickle, status=status.get(pickle_id, "UNKNOWN")).items()
             if key != "steps"} for pickle_id, pickle in pickles.items()]
    return runs, features, outcome_step_problems(pickles, steps, definitions)


def main():
    log_path = sys.argv[1]
    os.makedirs(RESULTS, exist_ok=True)
    with open(log_path, encoding="utf-8", errors="replace") as handle:
        log = handle.read()
    outcomes = task_outcomes(log)
    scope = os.environ.get("PITEST_SCOPE", "all")
    for check, tasks in TASK_CHECKS.items():
        if check == "FF-MNT-MUTATION" and scope == "off":
            record(check, "skipped mutation testing is off (mutation.run in quality/thresholds.properties)")
            continue
        if check == "FF-MNT-MUTATION" and scope == "none":
            record(check, "pass no production class changed since the session base (CI mutates every class)")
            continue
        result = task_result(tasks, outcomes, log)
        if check == "FF-MNT-MUTATION" and scope == "changed":
            result += " (changed classes only; CI mutates every class)"
        record(check, result)

    unapproved = sorted(set(re.findall(r"build code not approved: (.+?) \(config", log)))
    if unapproved:
        record("FF-SEC-INSTALL", f"fail not approved in config/build-code.txt: {'; '.join(unapproved[:5])}")
    elif outcomes.get("qualityGateSelfCheck") != "":
        record("FF-SEC-INSTALL", "fail the gate self-check, which checks the build code, did not pass")
    else:
        record("FF-SEC-INSTALL", "pass every build plugin and annotation processor is approved")

    test_outcome = outcomes.get("test")
    if test_outcome is None or test_outcome in ("SKIPPED", "NO-SOURCE"):
        for check in ("FF-MNT-ARCHITECTURE", "FF-FUN-TESTS", "FF-FUN-ACCEPTANCE"):
            record(check, f"fail test task {test_outcome.lower() if test_outcome else 'did not run'}")
        with open(GHERKIN, "w", encoding="utf-8") as handle:
            json.dump([], handle)
        return

    runs, features, step_problems = gherkin_runs()
    with open(GHERKIN, "w", encoding="utf-8") as handle:
        json.dump(runs or [], handle, indent=1)
    if runs is None:
        record("FF-FUN-ACCEPTANCE", "fail no Cucumber messages in build/cucumber (runner src/test/java/bdd)")
    else:
        bad = [run["name"] for run in runs if run["status"] != "PASSED"]
        if bad:
            record("FF-FUN-ACCEPTANCE", f"fail {len(bad)} of {len(runs)} scenarios: {'; '.join(bad)}")
        elif step_problems:
            record("FF-FUN-ACCEPTANCE", f"fail {'; '.join(step_problems[:5])}")
        else:
            record("FF-FUN-ACCEPTANCE", f"pass {len(runs)} scenarios")

    scenario_names = {run["name"] for run in runs or []}
    cases = junit_cases()
    architecture = [c for c in cases if c["class"].startswith("architecture.")]
    acceptance = [c for c in cases if c["class"].startswith("bdd.") or c["class"] in features
                  or c["name"] in scenario_names]
    tests = [c for c in cases if c not in architecture and c not in acceptance]
    vacuous = [c["name"] for c in architecture if c["class"] == "architecture.StepDefinitionTest" and c["failed"]]
    if vacuous:  # an approved scenario with a Then step that asserts nothing proves nothing (N5)
        record("FF-FUN-ACCEPTANCE", "fail Then steps assert nothing (architecture.StepDefinitionTest)")
    for check, group, empty in (("FF-MNT-ARCHITECTURE", architecture, "no architecture tests ran"),
                                ("FF-FUN-TESTS", tests, "no tests ran")):
        failed = [f"{c['class']}.{c['name']}" for c in group if c["failed"]]
        executed = [c for c in group if not c["skipped"]]
        skipped = len(group) - len(executed)
        note = f", {skipped} skipped (each skip needs a written reason)" if skipped else ""
        if not executed:
            record(check, f"fail {empty}" + (f" ({skipped} skipped)" if skipped else ""))
        elif failed:
            record(check, f"fail {len(failed)} of {len(executed)}: {'; '.join(failed[:5])}{note}")
        else:
            record(check, f"pass {len(executed)} tests{note}")


if __name__ == "__main__":
    main()
