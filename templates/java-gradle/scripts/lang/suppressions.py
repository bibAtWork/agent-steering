#!/usr/bin/env python3
"""In-code suppressions are allowed only with a written reason (owner decision).

Covers @SuppressWarnings (Checkstyle "checkstyle:...", Error Prone, NullAway, javac), @SuppressFBWarnings
(SpotBugs) and CHECKSTYLE.SUPPRESS comments in src/**/*.java. A reason is either
  - a comment "Reason: <at least 10 characters>" on the same line or in the comment lines directly above, or
  - for @SuppressFBWarnings, justification = "<at least 10 characters>".
Exit 1 and list every suppression without a reason; otherwise print how many suppressions there are, so a
reviewer sees them. Whole-check switches (disabling a check in build.gradle) stay forbidden: the gate
self-check in gradle/quality.gradle rejects them.
"""
import os
import re
import sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MIN_REASON = 10
SUPPRESSION = re.compile(r"@(?:java\.lang\.)?SuppressWarnings\s*\(|@(?:\w+\.)*SuppressFBWarnings\b|"
                         r"CHECKSTYLE\.SUPPRESS")
REASON = re.compile(r"Reason:\s*(.+?)\s*(?:\*/)?\s*$", re.IGNORECASE)
JUSTIFICATION = re.compile(r'justification\s*=\s*"([^"]*)"')
# Lines that may sit between a suppression and its reason: comments and other annotations.
ABOVE = re.compile(r"^\s*(//|/\*|\*|@)")


def has_reason(text):
    match = REASON.search(text)
    return bool(match) and len(match.group(1).strip()) >= MIN_REASON


def reasoned(lines, index):
    line = lines[index]
    comment = line.find("//")
    if comment >= 0 and has_reason(line[comment:]):
        return True
    if "SuppressFBWarnings" in line:
        annotation = " ".join(lines[index:index + 6])
        annotation = annotation[annotation.find("SuppressFBWarnings"):]
        match = JUSTIFICATION.search(annotation.split(")", 1)[0] + ")")
        if match and len(match.group(1).strip()) >= MIN_REASON:
            return True
    above = index - 1
    while above >= 0 and ABOVE.match(lines[above]):
        if has_reason(lines[above]):
            return True
        above -= 1
    return False


def scan(root):
    found, missing = 0, []
    source = os.path.join(root, "src")
    for folder, _, files in os.walk(source):
        for name in sorted(files):
            if not name.endswith(".java"):
                continue
            file = os.path.join(folder, name)
            with open(file, encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
            for index, line in enumerate(lines):
                if SUPPRESSION.search(line):
                    found += 1
                    if not reasoned(lines, index):
                        missing.append(f"{os.path.relpath(file, root)}:{index + 1}: {line.strip()}")
    return found, missing


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else ROOT
    found, missing = scan(root)
    if missing:
        print("In-code suppressions need a reason: add a comment 'Reason: <why>' (at least "
              f"{MIN_REASON} characters) on the same line or directly above, or justification = \"...\" "
              "for @SuppressFBWarnings:", file=sys.stderr)
        print("\n".join(f"  {entry}" for entry in missing), file=sys.stderr)
        return 1
    if found:
        print(f"{found} in-code suppression(s), each with a reason. Reviewers: check the reasons.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
