#!/usr/bin/env python3
"""Verdicts for the AI-DLC gate sensors of the agent-steering plugin (templates/aidlc).

AI-DLC runs a plugin sensor as a TypeScript worker; each worker of the plugin only relays this script, so the
checks stay the harness's own and are tested here.

Usage: aidlc_sensor.py verify|architecture|quality-proposal --output-path FILE [--stage SLUG] [...]
Prints one JSON line {"pass": bool, "findings": [...], "findings_count": n} and exits 0, as AI-DLC's sensor
contract asks (docs/reference/07-sensor-system.md).
  verify            ./scripts/verify.sh passes. A gate fires a sensor once per deliverable, so the verdict is
                    reused while the working tree is unchanged.
  architecture      scripts/architecture/arc42.py check passes (design before code, diagrams as code).
  quality-proposal  every quality-proposal.yaml of the stage, merged into the catalogue, passes the catalogue
                    rules (scenario parts, measurable, registered checks, thresholds and their policy).
"""
import glob
import hashlib
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ in developer-only folders (integrity.py reports any)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_input import ROOT  # noqa: E402

CACHE = "build/verify/aidlc-sensor-verify.json"
PROPOSAL = "quality-proposal.yaml"
MAX_FINDINGS = 20


def verdict(findings):
    findings = [str(f) for f in findings][:MAX_FINDINGS]
    return {"pass": not findings, "findings": findings, "findings_count": len(findings)}


def failures(output):
    lines = [line.strip() for line in output.splitlines()]
    return [line for line in lines if line.startswith("FAIL")] or [line for line in lines if line][-5:]


def git(*arguments):
    result = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def tree_state():
    """A hash of HEAD and every changed or untracked file's content."""
    digest = hashlib.sha256(git("rev-parse", "HEAD").encode())
    for name in sorted(set(git("ls-files", "-m", "-o", "-d", "--exclude-standard").splitlines())):
        digest.update(name.encode() + b"\0")
        try:
            with open(os.path.join(ROOT, name), "rb") as handle:
                digest.update(hashlib.sha256(handle.read()).digest())
        except OSError:
            digest.update(b"missing")
    return digest.hexdigest()


def verify():
    state = tree_state()
    try:
        with open(os.path.join(ROOT, CACHE), encoding="utf-8") as handle:
            cached = json.load(handle)
        if cached.get("state") == state:
            return cached["verdict"]
    except (OSError, ValueError, KeyError):
        pass
    result = subprocess.run(["./scripts/verify.sh"], cwd=ROOT, capture_output=True, text=True)
    outcome = verdict([] if result.returncode == 0 else failures(result.stdout + "\n" + result.stderr)
                      or [f"./scripts/verify.sh failed ({result.returncode})"])
    os.makedirs(os.path.dirname(os.path.join(ROOT, CACHE)), exist_ok=True)
    with open(os.path.join(ROOT, CACHE), "w", encoding="utf-8") as handle:
        json.dump({"state": tree_state(), "verdict": outcome}, handle)  # the state verify left behind
    return outcome


def architecture():
    result = subprocess.run([sys.executable, "scripts/architecture/arc42.py", "check"], cwd=ROOT,
                            capture_output=True, text=True)
    return verdict([] if result.returncode == 0 else failures(result.stdout + "\n" + result.stderr))


def quality_proposal(output_path):
    sys.path.insert(0, os.path.join(ROOT, "scripts", "quality"))
    import catalogue
    import yaml
    folder = os.path.dirname(os.path.abspath(os.path.join(ROOT, output_path))) if output_path else ROOT
    found = []
    for path in sorted(glob.glob(os.path.join(folder, "**", PROPOSAL), recursive=True)):
        shown = os.path.relpath(path, ROOT)
        try:
            with open(path, encoding="utf-8") as handle:
                proposal = yaml.safe_load(handle) or {}
            merged = catalogue.load_catalogue()
        except (OSError, yaml.YAMLError) as error:
            found.append(f"{shown}: {error}")
            continue
        if not isinstance(proposal, dict):
            found.append(f"{shown}: expected 'attributes' and 'thresholds'")
            continue
        known = {attribute.get("id"): attribute for attribute in catalogue.attributes(merged)}
        for attribute_id, scenarios in (proposal.get("attributes") or {}).items():
            if attribute_id not in known:
                found.append(f"{shown}: attribute {attribute_id} is not in {catalogue.CATALOGUE} (a new attribute "
                             "is the architect's edit)")
                continue
            known[attribute_id].setdefault("scenarios", []).extend(scenarios or [])
        thresholds = dict(catalogue.load_thresholds())
        thresholds.update({str(k): str(v) for k, v in (proposal.get("thresholds") or {}).items()})
        errors = catalogue.validate(merged, catalogue.load_registry(), thresholds, catalogue.load_features())
        errors += catalogue.validate_policy(thresholds, catalogue.load_policy(), set())
        found += [f"{shown}: {error}" for error in errors]
    return verdict(found)


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("verify", "architecture", "quality-proposal"):
        print(__doc__, file=sys.stderr)
        return 2
    output_path = sys.argv[sys.argv.index("--output-path") + 1] if "--output-path" in sys.argv else ""
    try:
        outcome = {"verify": verify, "architecture": architecture,
                   "quality-proposal": lambda: quality_proposal(output_path)}[sys.argv[1]]()
    except Exception as error:  # noqa: BLE001  (a sensor that cannot decide fails the gate, it never passes)
        outcome = verdict([f"{sys.argv[1]} could not run: {error}"])
    print(json.dumps(outcome))
    return 0


if __name__ == "__main__":
    sys.exit(main())
