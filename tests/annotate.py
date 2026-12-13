#!/usr/bin/env python3
"""Turns the tail of a log into GitHub Actions error annotations, so failures are readable from the
checks API without access to the raw logs. GitHub cuts each annotation at 4 KB and keeps at most 10 per
step, so the tail is split into up to 9 chunks. Usage: annotate.py <title> <log>"""
import re
import sys

LIMIT, CHUNKS = 3900, 9
title, path = sys.argv[1], sys.argv[2]
noise = re.compile(r"^\s*(at |[┌├└─]|│\s+│|>> |> (org\.pitest|KILLED|MEMORY_ERROR|NO_COVERAGE|Total|pre-scan|scan classpath|coverage and|build mutation|run mutation)|-{10,}|={10,})|Could not (GET|get resource)|VEX|PIT >> |^\s*$")
with open(path, encoding="utf-8", errors="replace") as log:
    kept = [line.rstrip()[:200] for line in log if not noise.search(line)]
chunks, current = [], ""
for line in reversed(kept):
    if len(current) + len(line) + 1 > LIMIT:
        chunks.append(current)
        current = ""
        if len(chunks) == CHUNKS:
            break
    current = line + "\n" + current
if current and len(chunks) < CHUNKS:
    chunks.append(current)
for number, chunk in enumerate(reversed(chunks), 1):
    escaped = chunk.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::error title={title} {number}/{len(chunks)}::{escaped}")
