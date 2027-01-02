#!/usr/bin/env python3
"""FF-SEC-OPENGREP: static analysis of own code that follows data across functions, with Opengrep.

    python3 scripts/quality/opengrep_gate.py

What is scanned, with which rules, and the planted weakness come from scripts/lang/opengrep.json. Linux x86-64
only. Downloads the pinned release and rule set once into build/tools/.
Exit 1 on a security finding at or above quality/thresholds.properties, when a source file was not scanned,
when the scanner reports an error, and when it does not report the planted weakness.
"""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "build" / "tools"
SETTINGS = ROOT / "scripts" / "lang" / "opengrep.json"
VERSION = "v2.2.0"
BINARY_URL = f"https://github.com/opengrep/opengrep/releases/download/{VERSION}/opengrep_linux_x86"
BINARY_SHA256 = "c5c4eaa125fb86348107e90faedee4fb8dfcd69b02eede3d035a7dd798e73a74"
# The rules are LGPL 2.1 with the Commons Clause: free to use, not to sell. Opengrep ships none of its own.
RULES_URL = "https://github.com/opengrep/opengrep-rules"
RULES_COMMIT = "f1d2b562b414783763fd02a6ed2736eaed622efa"
RANKS = {"INFO": 1, "LOW": 1, "WARNING": 2, "MEDIUM": 2, "ERROR": 3, "HIGH": 3, "CRITICAL": 4}
CONFIDENCES = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}


def threshold(text, key):
    """Gives the value of one key of a properties file; a missing key is an error."""
    values = [line.split("=", 1)[1].strip() for line in text.splitlines() if line.startswith(f"{key}=")]
    if not values or not values[-1]:
        raise ValueError(f"{key} is missing in quality/thresholds.properties")
    return values[-1]


def blocking(report, severity, confidence):
    """Lists the security findings at or above both limits.

    A finding without a category, severity or confidence counts: what a rule does not say is not assumed
    to be harmless.
    """
    lines = []
    for result in report["results"]:
        extra = result.get("extra", {})
        metadata = extra.get("metadata", {})
        if metadata.get("category", "security") != "security":
            continue
        rank = RANKS.get(str(extra.get("severity")).upper(), max(RANKS.values()))
        sure = CONFIDENCES.get(str(metadata.get("confidence")).upper(), max(CONFIDENCES.values()))
        if rank >= RANKS[severity] and sure >= CONFIDENCES[confidence]:
            rule = str(result.get("check_id", "?")).rsplit(".", 1)[-1]
            place = f"{result.get('path', '?')}:{result.get('start', {}).get('line', '?')}"
            lines.append(f"{extra.get('severity')} {rule} {place}")
    return lines


def problems(report, expected, severity, confidence):
    """Lists why a scan does not pass: findings, scanner errors, skipped rules and files not scanned."""
    found = blocking(report, severity, confidence)
    for error in report["errors"]:
        found.append(f"scanner error: {str(error.get('message', error))[:300]}")
    for rule in report.get("skipped_rules", []):
        found.append(f"rule skipped: {str(rule)[:300]}")
    if not expected:
        found.append("no source file found to scan")
    for path in sorted(expected - set(report["paths"]["scanned"])):
        found.append(f"not scanned: {path}")
    return found


def git(*arguments, cwd=ROOT):
    return subprocess.run(["git", *arguments], cwd=cwd, check=True, capture_output=True, text=True).stdout


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def binary():
    """Gives the pinned Opengrep binary, downloaded if needed; its content is checked every time."""
    target = TOOLS / f"opengrep-{VERSION}" / "opengrep"
    if not target.is_file() or digest(target) != BINARY_SHA256:
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".partial")
        urllib.request.urlretrieve(BINARY_URL, partial)
        if digest(partial) != BINARY_SHA256:
            partial.unlink()
            raise RuntimeError("the downloaded Opengrep binary does not have the pinned SHA-256")
        partial.replace(target)
    target.chmod(0o755)
    return target


def rules(language):
    """Gives the language's rules at the pinned commit, fetched again if the folder differs from it."""
    folder = TOOLS / "opengrep-rules"
    pinned = (folder / ".git").is_dir()
    if pinned:
        pinned = git("rev-parse", "HEAD", cwd=folder).strip() == RULES_COMMIT
    if pinned:
        pinned = not git("status", "--porcelain", "--ignored", cwd=folder).strip()
    if not pinned:
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        git("init", "--quiet", cwd=folder)
        git("fetch", "--quiet", "--depth", "1", RULES_URL, RULES_COMMIT, cwd=folder)
        git("checkout", "--quiet", "FETCH_HEAD", cwd=folder)
    return folder / language


def scan(tool, ruleset, targets, cwd):
    with tempfile.TemporaryDirectory() as scratch:
        output = Path(scratch) / "report.json"
        command = [str(tool), "scan", "--config", str(ruleset), "--taint-intrafile", "--no-git-ignore",
                   "--json-output", str(output), *targets]
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
        if done.returncode != 0 or not output.is_file():
            raise RuntimeError(f"opengrep exited with {done.returncode}:\n{done.stderr[-2000:]}")
        return json.loads(output.read_text(encoding="utf-8"))


def main():
    limits = (ROOT / "quality" / "thresholds.properties").read_text(encoding="utf-8")
    severity = threshold(limits, "opengrep.min.severity")
    confidence = threshold(limits, "sast.min.confidence")
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    tool, ruleset = binary(), rules(settings["rules"])
    planted = (SETTINGS.parent / "opengrep-canary.txt").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as scratch:
        (Path(scratch) / settings["canary"]).write_text(planted, encoding="utf-8")
        proof = scan(tool, ruleset, [settings["canary"]], Path(scratch))
        if not blocking(proof, severity, confidence):
            # What it did report tells whether rules, limits or the scanner are the cause.
            for line in blocking(proof, "INFO", "LOW") + [str(error)[:300] for error in proof["errors"]]:
                print(line)
            print("FF-SEC-OPENGREP: fail, the planted weakness was not reported")
            return 1
    source = settings["sources"]
    listed = git("ls-files", "--cached", "--others", "--exclude-standard", "--", source).splitlines()
    expected = {path for path in listed if path.endswith(settings["suffix"]) and (ROOT / path).is_file()}
    found = problems(scan(tool, ruleset, [source], ROOT), expected, severity, confidence)
    for line in found:
        print(line)
    state = "fail" if found else "pass"
    print(f"FF-SEC-OPENGREP: {state}, {len(expected)} files, {len(found)} problem(s), "
          f"severity >= {severity}, confidence >= {confidence}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
