#!/usr/bin/env python3
"""Fails when a SARIF report (e.g. CodeQL) has an alert at or above a security severity.

Usage: sarif_gate.py <folder with *.sarif> <minimum security severity, 0-10>
Alerts with an accepted or reasoned in-source suppression are ignored. Exit 1 on a finding, 2 if there is no report.
"""
import glob
import json
import os
import sys


def rule_severities(run):
    severities = {}
    tool = run.get("tool", {})
    for component in [tool.get("driver", {})] + tool.get("extensions", []):
        for rule in component.get("rules", []):
            value = (rule.get("properties") or {}).get("security-severity")
            if value is not None:
                severities[rule.get("id")] = float(value)
    return severities


def location(result):
    for item in result.get("locations", []):
        physical = item.get("physicalLocation", {})
        uri = physical.get("artifactLocation", {}).get("uri", "?")
        return f"{uri}:{physical.get('region', {}).get('startLine', '?')}"
    return "?"


def suppressed(result):
    """An explicitly accepted suppression, or one in the source code (lgtm[...] / codeql[...] comments), which
    verify.sh accepts only with a written reason. Anything else (no status, rejected, under review) counts."""
    for suppression in result.get("suppressions", []):
        status = suppression.get("status")
        if status == "accepted" or (status is None and suppression.get("kind") == "inSource"):
            return True
    return False


def main():
    folder, minimum = sys.argv[1], float(sys.argv[2])
    reports = glob.glob(os.path.join(folder, "*.sarif"))
    if not reports:
        print(f"no SARIF report in {folder}")
        return 2
    findings = []
    for report in reports:
        with open(report, encoding="utf-8") as handle:
            for run in json.load(handle).get("runs", []):
                severities = rule_severities(run)
                for result in run.get("results", []):
                    severity = severities.get(result.get("ruleId"), 0.0)
                    if severity >= minimum and not suppressed(result):
                        text = result.get("message", {}).get("text", "")
                        findings.append(f"{severity:4.1f} {result.get('ruleId')} {location(result)}: {text}")
    for line in findings:
        print(line)
    print(f"{len(findings)} alert(s) with security severity >= {minimum}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
