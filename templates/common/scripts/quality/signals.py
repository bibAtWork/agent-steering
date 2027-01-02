#!/usr/bin/env python3
"""Checks that a running application exposes the signals its runtime quality goals are watched with.

    python3 scripts/quality/signals.py <address of the metrics page, or a file holding it>

Reads `monitored_by` from quality/attributes.yaml and compares it with the metrics in the Prometheus /
OpenMetrics text format. Run it against the deployed application: exit 1 when a declared metric is missing,
2 when no scenario declares one.
"""
import re
import sys
import urllib.request

sys.dont_write_bytecode = True

import catalogue  # noqa: E402  (the harness's own reader)

TYPE_LINE = re.compile(r"^# TYPE\s+([a-zA-Z_:][a-zA-Z0-9_:]*)\s")
SAMPLE = re.compile(r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{|\s)")


def declared(content):
    """By metric name, the ids of the scenarios that are watched with it."""
    found = {}
    for attribute in catalogue.attributes(content):
        for scenario in attribute.get("scenarios") or []:
            for name in scenario.get("monitored_by") or []:
                found.setdefault(name, []).append(scenario.get("id"))
    return found


def exposed(text):
    """The metric names of an exposition: declared by a TYPE line or carrying a sample."""
    names = set()
    for line in text.splitlines():
        match = TYPE_LINE.match(line) or (None if line.startswith("#") else SAMPLE.match(line))
        if match:
            names.add(match.group(1))
    return names


def missing(wanted, text):
    """One line per declared metric the exposition does not have."""
    present = exposed(text)
    return [f"missing: {name} ({', '.join(ids)})" for name, ids in sorted(wanted.items()) if name not in present]


def read(source):
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=30) as answer:
            return answer.read().decode("utf-8", errors="replace")
    with open(source, encoding="utf-8") as handle:
        return handle.read()


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    wanted = declared(catalogue.load_catalogue())
    if not wanted:
        print("no scenario in quality/attributes.yaml declares a signal (monitored_by): nothing was checked")
        return 2
    gaps = missing(wanted, read(sys.argv[1]))
    for line in gaps:
        print(line)
    print(f"{len(wanted) - len(gaps)} of {len(wanted)} declared signals are exposed")
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(main())
