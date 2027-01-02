#!/usr/bin/env python3
"""Quality attribute catalogue: the architect's single steering input (quality/attributes.yaml).

  catalogue.py check     no QA without a check, no check without a QA; scenarios complete and measurable;
                         Gherkin QA scenarios exist; every @QA tag is known; thresholds meet the
                         harness-wide policy; warns about project thresholds still marked PLACEHOLDER
  catalogue.py report    per-QA pass/fail summary from build/verify (written by the checks); exit 1 on failure
  catalogue.py proposed  lists feature files tagged @proposed; exit 1 if there are any (CI on main)
"""
import json
import os
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("verify needs PyYAML for quality/attributes.yaml: python3 -m pip install pyyaml")

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CATALOGUE = "quality/attributes.yaml"
THRESHOLDS = "quality/thresholds.properties"
REGISTRIES = ("scripts/checks.txt", "scripts/lang/checks.txt")
# Harness-wide threshold policy (project-independent, human-only): a project may tighten a value, never
# loosen it. Line format: <key> <min|max|includes|oneof> <value>.
POLICIES = ("scripts/quality/policy.txt", "scripts/lang/policy.txt")
POLICY_RULES = ("min", "max", "includes", "oneof")
# A project threshold that nobody has approved yet: a "# PLACEHOLDER" comment line right above the key.
PLACEHOLDER_MARK = re.compile(r"^#\s*PLACEHOLDER\b", re.IGNORECASE)
LANGUAGE_PATHS = "scripts/lang/protected.txt"
RESULTS = "build/verify/results"
GHERKIN_RESULTS = "build/verify/gherkin.json"
# The check that runs Gherkin scenarios; every language template provides it.
ACCEPTANCE_CHECK = "FF-FUN-ACCEPTANCE"
# ISO/IEC 25010:2023 product quality model: characteristic -> sub-characteristics.
ISO_25010 = {
    "Functional suitability": ("Functional completeness", "Functional correctness", "Functional appropriateness"),
    "Performance efficiency": ("Time behaviour", "Resource utilization", "Capacity"),
    "Compatibility": ("Co-existence", "Interoperability"),
    "Interaction capability": ("Appropriateness recognizability", "Learnability", "Operability",
                               "User error protection", "User engagement", "Inclusivity", "User assistance",
                               "Self-descriptiveness"),
    "Reliability": ("Faultlessness", "Availability", "Fault tolerance", "Recoverability"),
    "Security": ("Confidentiality", "Integrity", "Non-repudiation", "Accountability", "Authenticity", "Resistance"),
    "Maintainability": ("Modularity", "Reusability", "Analysability", "Modifiability", "Testability"),
    "Flexibility": ("Adaptability", "Scalability", "Installability", "Replaceability"),
    "Safety": ("Operational constraint", "Risk identification", "Fail safe", "Hazard warning", "Safe integration"),
}
SCENARIO_PARTS = ("source", "stimulus", "artifact", "environment", "response", "response_measure")
SCENARIO_ID = re.compile(r"^QA-[A-Z][A-Z0-9]*$")
QA_TAG = re.compile(r"^@(QA-[A-Z][A-Z0-9]*)$")
PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_.-]+)\}")
METRIC_NAME = re.compile(r"^[a-zA-Z_:][a-zA-Z0-9_:]*$")
ZERO = re.compile(r"(?<![\w.{])0(?![\w.}])")
SCENARIO_KEYWORDS = ("Scenario:", "Scenario Outline:", "Scenario Template:", "Example:")


def path(relative):
    return os.path.join(ROOT, relative)


# ---------------------------------------------------------------- inputs

def load_catalogue():
    with open(path(CATALOGUE), encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_thresholds():
    values = {}
    try:
        with open(path(THRESHOLDS), encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    values[key.strip()] = value.strip()
    except OSError:
        pass
    return values


def load_placeholders():
    """Keys whose line is directly preceded by a '# PLACEHOLDER' comment (comments in between allowed)."""
    keys, marked = [], False
    try:
        with open(path(THRESHOLDS), encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    marked = False
                elif line.startswith("#"):
                    marked = marked or bool(PLACEHOLDER_MARK.match(line))
                elif "=" in line:
                    if marked:
                        keys.append(line.split("=", 1)[0].strip())
                    marked = False
    except OSError:
        pass
    return keys


def load_policy():
    """[(file, key, rule, value)] from the harness-wide policy files."""
    rules = []
    for policy in POLICIES:
        try:
            with open(path(policy), encoding="utf-8") as handle:
                for line in handle:
                    parts = line.split("#", 1)[0].split()
                    if parts:
                        rules.append((policy, *parts[:3], *([""] * (3 - len(parts[:3])))))
        except OSError:
            pass
    return rules


def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def items(text):
    return {item.strip().upper() for item in str(text).split(",") if item.strip()}


def validate_policy(thresholds, policy, placeholders):
    errors = []
    for source, key, rule, expected in policy:
        where = f"{THRESHOLDS}: {key}"
        if rule not in POLICY_RULES or not expected:
            errors.append(f"{source}: bad policy line '{key} {rule} {expected}'")
            continue
        if key in placeholders:
            errors.append(f"{where} is set by the harness policy ({source}) and cannot be a PLACEHOLDER")
        value = thresholds.get(key)
        if value is None:
            errors.append(f"{where} is missing; the harness policy ({source}) requires it ({rule} {expected})")
        elif rule in ("min", "max"):
            actual, limit = number(value), number(expected)
            if actual is None or limit is None:
                errors.append(f"{where}={value} is not a number ({rule} {expected}, {source})")
            elif rule == "min" and actual < limit:
                errors.append(f"{where}={value} is below the harness minimum {expected} ({source}); "
                              "projects may raise it, not lower it")
            elif rule == "max" and actual > limit:
                errors.append(f"{where}={value} is above the harness maximum {expected} ({source}); "
                              "projects may lower it, not raise it")
        elif rule == "includes" and not items(expected) <= items(value):
            errors.append(f"{where}={value} must include {expected} ({source}); projects may add more")
        elif rule == "oneof" and not items(value) <= items(expected):
            errors.append(f"{where}={value} must be one of {expected} ({source})")
    return errors


def placeholder_warnings(thresholds, placeholders):
    return [f"WARNING: {THRESHOLDS}: {key}={thresholds.get(key, '?')} is a PLACEHOLDER. The project's "
            "architect must decide it (ADR in docs/adr/) and remove the PLACEHOLDER line."
            for key in placeholders]


def load_registry():
    """Check ID -> (where, description, thresholds it uses).
    Line format: <id> <verify|ci> [uses=key1,key2] <description>."""
    checks = {}
    for registry in REGISTRIES:
        try:
            with open(path(registry), encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip() or line.lstrip().startswith("#"):
                        continue
                    parts = line.split()
                    uses = set()
                    if len(parts) > 2 and parts[2].startswith("uses="):
                        uses = {key for key in parts[2][len("uses="):].split(",") if key}
                        parts.pop(2)
                    checks[parts[0]] = (parts[1] if len(parts) > 1 else "?", " ".join(parts[2:]), uses)
        except OSError:
            pass
    return checks


def feature_dirs():
    dirs = []
    try:
        with open(path(LANGUAGE_PATHS), encoding="utf-8") as handle:
            for line in handle:
                parts = line.split("#", 1)[0].split()
                if len(parts) == 2 and parts[0] == "feature":
                    dirs.append(parts[1])
    except OSError:
        pass
    return dirs


def parse_feature(text):
    """Minimal Gherkin reader (English keywords): feature tags and scenarios with inherited tags."""
    feature_tags, rule_tags, pending, scenarios, in_feature = [], [], [], [], False
    outcome, in_examples = False, False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("@"):
            pending += [tag for tag in line.split() if tag.startswith("@")]
        elif line.startswith("Feature:"):
            feature_tags, pending, in_feature = pending, [], True
        elif line.startswith("Rule:"):
            rule_tags, pending = pending, []
        elif line.startswith(SCENARIO_KEYWORDS):
            name = line.split(":", 1)[1].strip()
            scenarios.append({"name": name, "tags": feature_tags + rule_tags + pending, "text": "",
                              "outcome": "", "examples": ""})
            pending, outcome, in_examples = [], False, False
        elif line.startswith(("Examples:", "Scenarios:")):
            pending, in_examples = [], True
        elif scenarios:
            scenarios[-1]["text"] += line + "\n"
            keyword = line.split(None, 1)[0]
            if keyword in ("Given", "When"):
                outcome = False
            elif keyword == "Then":
                outcome = True
            if in_examples and line.startswith("|"):
                scenarios[-1]["examples"] += line + "\n"
            elif outcome and keyword in ("Then", "And", "But", "*", "|", '"""'):
                scenarios[-1]["outcome"] += line + "\n"
    return {"tags": feature_tags, "scenarios": scenarios, "has_feature": in_feature}


def load_features():
    features = []
    for folder in feature_dirs():
        for directory, _, files in os.walk(path(folder)):
            for name in sorted(files):
                if name.endswith(".feature"):
                    full = os.path.join(directory, name)
                    with open(full, encoding="utf-8") as handle:
                        feature = parse_feature(handle.read())
                    feature["file"] = os.path.relpath(full, ROOT)
                    features.append(feature)
    return features


def is_proposed(feature):
    return "@proposed" in feature["tags"]


# ---------------------------------------------------------------- check

def attributes(catalogue):
    return catalogue.get("attributes") or []


def validate(catalogue, registry, thresholds, features):
    errors = []
    if not isinstance(catalogue, dict) or not isinstance(catalogue.get("attributes"), list):
        return [f"{CATALOGUE} needs a list 'attributes'"]
    seen_attributes, seen_priorities, seen_scenarios, used_checks = set(), {}, set(), set()
    for attribute in attributes(catalogue):
        attribute_id = attribute.get("id", "?")
        if attribute_id in seen_attributes:
            errors.append(f"{attribute_id}: duplicate attribute id")
        seen_attributes.add(attribute_id)
        name = attribute.get("name")
        if name not in ISO_25010:
            errors.append(f"{attribute_id}: '{name}' is not an ISO/IEC 25010 characteristic "
                          f"({', '.join(ISO_25010)})")
        priority = attribute.get("priority")
        if not isinstance(priority, int) or priority < 1:
            errors.append(f"{attribute_id}: priority must be a positive integer")
        elif priority in seen_priorities:
            errors.append(f"{attribute_id}: priority {priority} is also used by {seen_priorities[priority]}")
        else:
            seen_priorities[priority] = attribute_id
        scenarios = attribute.get("scenarios") or []
        if not scenarios:
            errors.append(f"{attribute_id}: no quality attribute without a scenario and a check")
        for scenario in scenarios:
            errors += validate_scenario(scenario, registry, thresholds, seen_scenarios, used_checks)
    for check in sorted(set(registry) - used_checks):
        errors.append(f"{check}: registered check serves no quality attribute (no check without a QA)")
    errors += validate_features(catalogue, features, seen_scenarios, thresholds)
    return errors


def validate_characteristics(scenario_id, named):
    """A quality goal addresses one or more ISO/IEC 25010:2023 characteristics, each written as
    'Characteristic' or 'Characteristic / Sub-characteristic'."""
    if not isinstance(named, list) or not named:
        return [f"{scenario_id}: 'characteristics' must list at least one ISO/IEC 25010:2023 characteristic, "
                "for example [Reliability / Fault tolerance]"]
    return [error for entry in named for error in characteristic_errors(scenario_id, entry)]


def characteristic_errors(scenario_id, entry):
    name, separator, part = (piece.strip() for piece in str(entry).partition("/"))
    if name not in ISO_25010:
        return [f"{scenario_id}: '{name}' is not an ISO/IEC 25010:2023 characteristic ({', '.join(ISO_25010)})"]
    if separator and part not in ISO_25010[name]:
        return [f"{scenario_id}: '{part}' is not a sub-characteristic of {name} in ISO/IEC 25010:2023 "
                f"({', '.join(ISO_25010[name])})"]
    return []


TRADEOFF_KEYS = ("favours", "over", "because")


def validate_tradeoffs(scenario_id, tradeoffs):
    """A trade-off is optional. Where a goal costs another quality, it says which one and why."""
    if tradeoffs is None:
        return []
    if not isinstance(tradeoffs, list) or not tradeoffs:
        return [f"{scenario_id}: 'tradeoffs' is a list of {{favours, over, because}}; leave it out if there is none"]
    errors = []
    for entry in tradeoffs:
        if not isinstance(entry, dict) or set(entry) != set(TRADEOFF_KEYS) or not str(entry["because"]).strip():
            errors.append(f"{scenario_id}: a trade-off needs {', '.join(TRADEOFF_KEYS)}, and nothing else")
            continue
        errors += characteristic_errors(scenario_id, entry["favours"]) + characteristic_errors(scenario_id,
                                                                                               entry["over"])
        if str(entry["favours"]).strip() == str(entry["over"]).strip():
            errors.append(f"{scenario_id}: a trade-off favours one characteristic over another one")
    return errors


def validate_monitoring(scenario_id, scenario):
    """A runtime goal (a Gherkin scenario) says how production watches it, or why it does not."""
    signals, reason = scenario.get("monitored_by"), scenario.get("not_monitored")
    if signals is None and reason is None:
        if not scenario.get("gherkin"):
            return []
        return [f"{scenario_id}: a runtime scenario names the metrics that watch it in production (monitored_by), "
                "or why there are none (not_monitored)"]
    if signals is not None and reason is not None:
        return [f"{scenario_id}: give monitored_by or not_monitored, not both"]
    if reason is not None:
        return [] if str(reason).strip() else [f"{scenario_id}: not_monitored needs a reason"]
    if not isinstance(signals, list) or not signals or not all(
            isinstance(name, str) and METRIC_NAME.match(name) for name in signals):
        return [f"{scenario_id}: monitored_by is a list of metric names, for example [http_requests_total]"]
    return []


def validate_scenario(scenario, registry, thresholds, seen, referenced):
    errors = []
    scenario_id = scenario.get("id", "?")
    if not SCENARIO_ID.match(str(scenario_id)):
        errors.append(f"{scenario_id}: scenario id must look like QA-R1")
    if scenario_id in seen:
        errors.append(f"{scenario_id}: duplicate scenario id")
    seen.add(scenario_id)
    for part in SCENARIO_PARTS:
        if not str(scenario.get(part) or "").strip():
            errors.append(f"{scenario_id}: missing scenario part '{part}'")
    errors += validate_characteristics(scenario_id, scenario.get("characteristics"))
    errors += validate_tradeoffs(scenario_id, scenario.get("tradeoffs"))
    errors += validate_monitoring(scenario_id, scenario)
    measure = str(scenario.get("response_measure") or "")
    placeholders = PLACEHOLDER.findall(measure)
    for key in placeholders:
        if key not in thresholds:
            errors.append(f"{scenario_id}: threshold {{{key}}} is not in {THRESHOLDS}")
    # Every number comes from thresholds.properties, so the architect's value is the tested one. A literal
    # 0 is allowed: a zero-tolerance check fails on any finding.
    literal = ZERO.sub("", PLACEHOLDER.sub("", measure))
    if re.search(r"\d", literal):
        errors.append(f"{scenario_id}: response measure '{measure}' has a hard-coded number; put it in "
                      f"{THRESHOLDS} and write it as {{key}}")
    elif measure and not (placeholders or ZERO.search(measure)):
        errors.append(f"{scenario_id}: response measure '{measure}' is not measurable (needs a {{threshold}} "
                      "or a zero count)")
    checks = scenario.get("fitness_functions") or []
    used = set().union(*(registry[check][2] for check in checks if check in registry))
    for key in placeholders:
        if key not in used and not scenario.get("gherkin"):
            errors.append(f"{scenario_id}: threshold {{{key}}} is not used by {', '.join(checks) or 'any check'}; "
                          "register it with uses= in the check registry")
    if not checks:
        errors.append(f"{scenario_id}: no fitness function verifies it (no QA without a check)")
    for check in checks:
        if check not in registry:
            errors.append(f"{scenario_id}: fitness function {check} does not exist in {' or '.join(REGISTRIES)}")
        referenced.add(check)
    if scenario.get("gherkin") and ACCEPTANCE_CHECK not in checks:
        errors.append(f"{scenario_id}: a Gherkin scenario is verified by {ACCEPTANCE_CHECK}; list it")
    return errors


def validate_features(catalogue, features, known, thresholds):
    errors = []
    tagged, texts = {}, {}
    for feature in features:
        if not feature["has_feature"]:
            errors.append(f"{feature['file']}: no 'Feature:' line")
        for scenario in feature["scenarios"]:
            for tag in scenario["tags"]:
                match = QA_TAG.match(tag)
                if match:
                    tagged.setdefault(match.group(1), []).append(feature["file"])
                    texts.setdefault(match.group(1), []).append((feature["file"], scenario))
                    if match.group(1) not in known:
                        errors.append(f"{feature['file']}: tag {tag} names no scenario in {CATALOGUE}")
    for attribute in attributes(catalogue):
        for scenario in attribute.get("scenarios") or []:
            if scenario.get("gherkin") and scenario.get("id") not in tagged:
                errors.append(f"{scenario.get('id')}: needs a Gherkin scenario tagged @{scenario.get('id')} "
                              f"in {', '.join(feature_dirs()) or 'the features folder'}")
            if scenario.get("gherkin"):
                errors += measure_in_gherkin(scenario, texts.get(scenario.get("id"), []), thresholds)
    return errors


def measure_in_gherkin(scenario, runs, thresholds):
    """The Then steps carry the measure that is tested: they must state the catalogue's values (or, in a
    Scenario Outline, a Then <placeholder> whose Examples state them)."""
    errors = []
    for key in PLACEHOLDER.findall(str(scenario.get("response_measure") or "")):
        value = thresholds.get(key)
        if value is None:
            continue
        pattern = re.compile(rf"(?<![\w.]){re.escape(value)}(?![\w]|\.\d)")
        for file, gherkin in runs:
            stated = pattern.search(gherkin["outcome"]) or (
                re.search(r"<[^>]+>", gherkin["outcome"]) and pattern.search(gherkin["examples"]))
            if not stated:
                errors.append(f"{scenario['id']}: {file} '{gherkin['name']}' does not state {{{key}}} = {value} "
                              f"from {THRESHOLDS} in a Then step; the tested measure must be the architect's")
    return errors


# ---------------------------------------------------------------- report

def read_result(check):
    try:
        with open(os.path.join(path(RESULTS), check), encoding="utf-8") as handle:
            text = handle.read().strip()
    except OSError:
        return "fail", "not run"
    status, _, detail = text.partition(" ")
    return (status, detail) if status in ("pass", "fail", "skipped") else ("fail", f"bad result '{text}'")


def read_gherkin():
    try:
        with open(path(GHERKIN_RESULTS), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


STATUS_ORDER = {"PASS": 0, "CI": 1, "SKIPPED": 2, "FAIL": 3}


def worst(statuses):
    return max(statuses, key=STATUS_ORDER.get) if statuses else "FAIL"


def scenario_status(scenario, registry, gherkin):
    lines, statuses = [], []
    for check in scenario.get("fitness_functions") or []:
        where = registry.get(check, ("?", ""))[0]
        if where == "ci":
            statuses.append("CI")
            lines.append(f"{check}: runs in CI only")
            continue
        status, detail = read_result(check)
        statuses.append({"pass": "PASS", "fail": "FAIL", "skipped": "SKIPPED"}[status])
        lines.append(f"{check}: {status}{' - ' + detail if detail else ''}")
    if scenario.get("gherkin"):
        tag = f"@{scenario['id']}"
        runs = [run for run in (gherkin or []) if tag in run.get("tags", [])]
        if not runs:
            statuses.append("FAIL")
            lines.append(f"Gherkin {tag}: no result")
        for run in runs:
            passed = str(run.get("status", "")).upper() == "PASSED"
            statuses.append("PASS" if passed else "FAIL")
            lines.append(f"Gherkin '{run.get('name')}': {str(run.get('status')).lower()}")
    local = [status for status in statuses if status != "CI"]
    return (worst(local) if local else "CI"), lines


def report(catalogue, registry, thresholds):
    gherkin = read_gherkin()
    failed = []
    print(f"Quality attributes ({CATALOGUE}, {catalogue.get('standard', 'ISO/IEC 25010')}), by priority:")
    for attribute in sorted(attributes(catalogue), key=lambda a: a.get("priority", 99)):
        rows, statuses = [], []
        for scenario in attribute.get("scenarios") or []:
            status, lines = scenario_status(scenario, registry, gherkin)
            statuses.append(status)
            measure = PLACEHOLDER.sub(lambda m: thresholds.get(m.group(1), m.group(0)),
                                      str(scenario.get("response_measure")))
            rows.append(f"    {status:<8}{scenario['id']:<8}{scenario.get('title', '')} [{measure}]")
            rows += [f"              {line}" for line in lines]
            if status == "FAIL":
                failed.append(scenario["id"])
        print(f"{attribute['priority']:>3} {attribute['name']:<28}{worst(statuses)}")
        print("\n".join(rows))
    for warning in placeholder_warnings(thresholds, load_placeholders()):
        print(warning)
    if failed:
        print(f"verify FAILED: {', '.join(failed)}. Fix the code, not the checks.")
        return 1
    print("verify passed.")
    return 0


# ---------------------------------------------------------------- entry point

def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "proposed":
        proposed = [f["file"] for f in load_features() if is_proposed(f)]
        for name in proposed:
            print(f"{name} is tagged @proposed: the architect must approve it (remove the tag) before main.")
        return 1 if proposed else 0
    if command not in ("check", "report"):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        catalogue = load_catalogue()
    except (OSError, yaml.YAMLError) as error:
        print(f"cannot read {CATALOGUE}: {error}", file=sys.stderr)
        return 1
    registry, thresholds = load_registry(), load_thresholds()
    if command == "report":
        return report(catalogue, registry, thresholds)
    placeholders = load_placeholders()
    errors = [f"{CATALOGUE}: {error}" for error in validate(catalogue, registry, thresholds, load_features())]
    errors += validate_policy(thresholds, load_policy(), placeholders)
    for error in errors:
        print(error)
    for warning in placeholder_warnings(thresholds, placeholders):
        print(warning, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
