#!/usr/bin/env python3
"""Turns the tail of a log into one GitHub Actions error annotation, so failures are readable
from the checks API without access to the raw logs. Usage: annotate.py <title> <log> [lines]"""
import re
import sys

title, path = sys.argv[1], sys.argv[2]
lines = int(sys.argv[3]) if len(sys.argv) > 3 else 200
noise = re.compile(r"^\s*(at |[┌├└─]|│\s+│)|Could not (GET|get resource)|VEX|^\s*$")
with open(path, encoding="utf-8", errors="replace") as log:
    kept = [line.rstrip()[:200] for line in log if not noise.search(line)]
tail = "\n".join(kept[-lines:])
escaped = tail.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
print(f"::error title={title}::{escaped}")
