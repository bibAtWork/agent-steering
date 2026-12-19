#!/usr/bin/env python3
"""AI-DLC (awslabs/aidlc-workflows) inside the harness: one approval counts for both (check FF-SEC-AIDLC).

A person's approval at an AI-DLC stage gate (GATE_APPROVED in the intent's audit trail, which only AI-DLC's
engine writes, after its hook recorded the person's own message) also approves what that stage proposed for
the architect-approvable files, so the person is not asked a second time:
  - a feature file the stage wrote, tagged @proposed, marked "# AI-DLC: <intent folder> <stage>" and named by
    its path in one of the stage's documents the person reviewed, may be promoted: the edit removes the
    @proposed tag and changes nothing else;
  - quality/attributes.yaml and quality/thresholds.properties may take the new scenarios and new thresholds
    of the stage's quality-proposal.yaml, and nothing else (changing an existing one still needs the architect).
The approval counts only if it is newer than the last change to the feature, the document naming it or the
proposal, so it covers what the person saw. Everything else stays as before: Claude Code asks, Kiro blocks. AI-DLC calls its approval
record a guardrail, not a security boundary; code owner review of the pull request stays the gate.

  aidlc_gates.py check [--result FILE]   FF-SEC-AIDLC: skipped without AI-DLC (no aidlc/spaces/); otherwise
      fails unless the agent-steering plugin is selected, every space's testing posture is test-first, and
      every promoted feature with an AI-DLC origin has its GATE_APPROVED in the committed audit trail.
"""
import glob
import json
import os
import re
import sys
from datetime import datetime

sys.dont_write_bytecode = True  # no __pycache__ in developer-only folders (integrity.py reports any)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_input import ROOT  # noqa: E402

PLUGIN = "agent-steering"
SPACES = "aidlc/spaces"
INTENT = re.compile(r"^aidlc/spaces/[A-Za-z0-9._-]+/intents/[A-Za-z0-9._-]+$")
ORIGIN = re.compile(r"^#\s*AI-DLC:\s*(\S+)\s+([a-z0-9-]+)\s*$", re.M)
FEATURE_STAGES = {"requirements-analysis", "user-stories"}
QUALITY_STAGES = {"requirements-analysis", "nfr-requirements"}
PROPOSAL = "quality-proposal.yaml"
CATALOGUE, THRESHOLDS = "quality/attributes.yaml", "quality/thresholds.properties"
TEST_FIRST = {"tdd", "bdd", "atdd"}
HARNESS_DATA = (".claude/tools/data/harness.json", ".kiro/tools/data/harness.json")
FIELD = re.compile(r"^\*\*([^*]+)\*\*:\s?(.*)$")


def project(relative):
    return os.path.join(ROOT, relative)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


# ---------------------------------------------------------------- the audit trail

def events(intent):
    """Every event row of an intent's audit shards, as {field: value}."""
    rows = []
    for shard in sorted(glob.glob(os.path.join(project(intent), "audit", "*.md"))):
        row = {}
        for line in read(shard).splitlines():
            if line.startswith("## ") or line.strip() == "---":
                if row:
                    rows.append(row)
                row = {}
                continue
            match = FIELD.match(line.strip())
            if match:
                row[match.group(1).strip()] = match.group(2).strip()
        if row:
            rows.append(row)
    return rows


def timestamp(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def approvals(intent, stage):
    """(time, git name) of every person's approval of the stage's gate in the intent."""
    if not INTENT.match(intent or "") or not os.path.isdir(project(intent)):
        return []
    found = []
    for row in events(intent):
        together = {s.strip() for s in re.split(r"[,\s]+", row.get("Approves Together", "")) if s.strip()}
        if row.get("Event") == "GATE_APPROVED" and (row.get("Stage") == stage or stage in together):
            when = timestamp(row.get("Timestamp", ""))
            if when is not None:
                found.append((when, row.get("Git Name", "")))
    return found


def approved_since(intent, stage, path):
    """True if the person approved the stage after the file's last change."""
    try:
        changed = os.stat(path).st_mtime
    except OSError:
        return False
    return any(when >= changed for when, _ in approvals(intent, stage))


# ---------------------------------------------------------------- features

def tags_end(lines):
    for number, line in enumerate(lines):
        if line.strip().startswith("Feature:"):
            return number
    return -1


def is_proposed(text):
    lines = text.splitlines()
    end = tags_end(lines)
    return end >= 0 and any("@proposed" in line.split() for line in lines[:end] if line.strip().startswith("@"))


def promote(text):
    """The feature with the @proposed tag removed (an empty tag line goes too)."""
    lines = text.splitlines(keepends=True)
    end = tags_end(lines)
    out = []
    for number, line in enumerate(lines):
        if number < end and line.strip().startswith("@") and "@proposed" in line.split():
            indent = line[:len(line) - len(line.lstrip())]
            rest = [tag for tag in line.split() if tag != "@proposed"]
            if not rest:
                continue
            line = indent + " ".join(rest) + "\n"
        out.append(line)
    return "".join(out)


def named_in_stage(intent, stage, relative):
    """True if one of the stage's documents, unchanged since the approval, names the file by its path."""
    for document in glob.glob(os.path.join(project(intent), "**", stage, "*.md"), recursive=True):
        try:
            if relative in read(document) and approved_since(intent, stage, document):
                return True
        except OSError:
            continue
    return False


def feature_promotion(path, current, result):
    """Reason the promotion is approved at an AI-DLC gate, or None."""
    origin = ORIGIN.search(current)
    if not origin or origin.group(2) not in FEATURE_STAGES or not is_proposed(current):
        return None
    if result is None or result != promote(current):
        return None
    intent, stage = origin.groups()
    relative = os.path.relpath(path, ROOT).replace(os.sep, "/")
    if approved_since(intent, stage, path) and named_in_stage(intent, stage, relative):
        return f"approved at the AI-DLC {stage} gate of {intent}"
    return None


# ---------------------------------------------------------------- catalogue and thresholds

def proposals():
    """Approved quality proposals: (intent, stage, parsed proposal)."""
    try:
        import yaml
    except ImportError:
        return []
    found = []
    for stage in sorted(QUALITY_STAGES):
        pattern = os.path.join(project(SPACES), "*", "intents", "*", "**", stage, PROPOSAL)
        for path in sorted(glob.glob(pattern, recursive=True)):
            relative = os.path.relpath(path, ROOT).replace(os.sep, "/")
            intent = "/".join(relative.split("/")[:5])
            if not approved_since(intent, stage, path):
                continue
            try:
                proposal = yaml.safe_load(read(path)) or {}
            except (OSError, yaml.YAMLError):
                continue
            if isinstance(proposal, dict):
                found.append((intent, stage, proposal))
    return found


def catalogue_change(relative, current, result):
    """Reason the catalogue or threshold change is approved at an AI-DLC gate, or None."""
    if result is None:
        return None
    approved = proposals()
    if not approved:
        return None
    if relative == CATALOGUE:
        return scenarios_approved(current, result, approved)
    if relative == THRESHOLDS:
        return thresholds_approved(current, result, approved)
    return None


def scenarios_approved(current, result, approved):
    try:
        import yaml
        before, after = yaml.safe_load(current), yaml.safe_load(result)
    except Exception:  # noqa: BLE001  (any parse problem: not approved here, the guard asks)
        return None
    if not isinstance(before, dict) or not isinstance(after, dict):
        return None
    if {k: v for k, v in before.items() if k != "attributes"} != {k: v for k, v in after.items() if k != "attributes"}:
        return None
    old, new = before.get("attributes") or [], after.get("attributes") or []
    if [a.get("id") for a in old] != [a.get("id") for a in new]:
        return None
    sources = set()
    for was, now in zip(old, new):
        if {k: v for k, v in was.items() if k != "scenarios"} != {k: v for k, v in now.items() if k != "scenarios"}:
            return None
        kept, added = list(was.get("scenarios") or []), list(now.get("scenarios") or [])
        if added[:len(kept)] != kept:
            return None
        for scenario in added[len(kept):]:
            source = next((f"{stage} gate of {intent}" for intent, stage, proposal in approved
                           if scenario in ((proposal.get("attributes") or {}).get(was.get("id")) or [])), None)
            if source is None:
                return None
            sources.add(source)
    return f"approved at the AI-DLC {', '.join(sorted(sources))}" if sources else None


def thresholds_approved(current, result, approved):
    if not result.startswith(current):
        return None
    allowed = {}
    for intent, stage, proposal in approved:
        for key, value in (proposal.get("thresholds") or {}).items():
            allowed[str(key)] = (str(value).strip(), f"{stage} gate of {intent}")
    existing = {line.partition("=")[0].strip() for line in current.splitlines()
                if "=" in line and not line.strip().startswith("#")}
    sources = set()
    for line in result[len(current):].splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, sep, value = stripped.partition("=")
        entry = allowed.get(key.strip())
        if not sep or entry is None or entry[0] != value.strip() or key.strip() in existing:
            return None
        sources.add(entry[1])
    return f"approved at the AI-DLC {', '.join(sorted(sources))}" if sources else None


# ---------------------------------------------------------------- FF-SEC-AIDLC

def posture(text):
    """The Methodology of a memory file's Testing Posture section, or None."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    match = re.search(r"^## Testing Posture\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not match:
        return None
    field = re.search(r"^\s*(?:[-*]\s*)?\**Methodology\**\s*:\**\s*([A-Za-z-]+)", match.group(1), re.M | re.I)
    return field.group(1).lower() if field else None


def feature_files():
    from guard import FEATURE, load_rules
    found = set()
    for level, rule in load_rules(casefold=False):
        if level == FEATURE:
            found.update(glob.glob(os.path.join(project(rule), "**", "*.feature"), recursive=True))
    return sorted(found)


def problems():
    found = []
    selected = False
    for relative in HARNESS_DATA:
        try:
            data = json.loads(read(project(relative)))
        except (OSError, ValueError):
            continue
        selected = selected or PLUGIN in (data.get("plugins") or [])
    if not selected:
        found.append(f"the {PLUGIN} plugin is not selected in AI-DLC (templates/aidlc/README.md)")
    for space in sorted(glob.glob(os.path.join(project(SPACES), "*", "memory"))):
        methodology = "test-after"
        for level in ("org", "team", "project"):
            path = os.path.join(space, f"{level}.md")
            value = posture(read(path)) if os.path.isfile(path) else None
            methodology = value or methodology
        if methodology not in TEST_FIRST:
            name = os.path.relpath(os.path.dirname(space), ROOT).replace(os.sep, "/")
            found.append(f"{name}: AI-DLC testing posture is {methodology}; the harness is test-first "
                         "(Methodology bdd, tdd or atdd under '## Testing Posture' in memory/team.md)")
    for path in feature_files():
        text = read(path)
        origin = ORIGIN.search(text)
        if origin and not is_proposed(text) and not approvals(*origin.groups()):
            found.append(f"{os.path.relpath(path, ROOT)}: promoted without a GATE_APPROVED for "
                         f"{origin.group(2)} in {origin.group(1)}/audit/")
    return found


def check(result_file):
    if not os.path.isdir(project(SPACES)):
        status, code = "skipped AI-DLC is not installed", 0
        print("FF-SEC-AIDLC: skipped (AI-DLC is not installed)")
    else:
        found = problems()
        for line in found:
            print(f"FAIL {line}")
        status = f"fail {len(found)} problem(s): {found[0]}" if found else "pass AI-DLC runs inside the harness rules"
        code = 1 if found else 0
    if result_file:
        path = project(result_file)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(status + "\n")
    return code


def main():
    if len(sys.argv) < 2 or sys.argv[1] != "check":
        print(__doc__, file=sys.stderr)
        return 2
    result = sys.argv[sys.argv.index("--result") + 1] if "--result" in sys.argv else None
    return check(result)


if __name__ == "__main__":
    sys.exit(main())
