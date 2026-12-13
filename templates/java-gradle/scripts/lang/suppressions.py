#!/usr/bin/env python3
"""In-code suppressions are allowed only with a written reason (owner decision).

Covers everything in src/**/*.java that switches a check off for a site:
  - @SuppressWarnings (Checkstyle "checkstyle:...", Error Prone, NullAway, javac), @SuppressFBWarnings (SpotBugs),
    CHECKSTYLE.SUPPRESS and spotless:off comments, CodeQL lgtm[...] / codeql[...] comments;
  - annotations whose name contains "Generated" (JaCoCo and PIT skip that code) and @NullUnmarked (NullAway
    skips it);
  - skipped tests: @Disabled..., @Ignore, and assumptions (assumeTrue/assumeFalse/assumingThat).
A reason is either
  - a comment "Reason: <at least 10 characters>" on the same line or in the comment lines directly above,
  - for @SuppressFBWarnings, justification = "<at least 10 characters>", or
  - for @Disabled, its value: @Disabled("<at least 10 characters>").
@SuppressWarnings("all") is never accepted: a suppression names the check it switches off.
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
                         r"CHECKSTYLE\.SUPPRESS|spotless:off|\blgtm\[|\bcodeql\[|"
                         r"@(?:\w+\.)*\w*Generated(?!Value)\w*\b|@interface\s+\w*Generated|"
                         r"@(?:\w+\.)*NullUnmarked\b|@(?:\w+\.)*(?:Disabled\w*|Ignore)\b|"
                         r"\bassum(?:eTrue|eFalse|ingThat)\s*\(")
SUPPRESS_ALL = re.compile(r'SuppressWarnings\s*\((?:[^)]*\W)?"all"')
DISABLED_VALUE = re.compile(r'@(?:\w+\.)*Disabled\s*\(\s*(?:value\s*=\s*)?"([^"]*)"')
REASON = re.compile(r"Reason:\s*(.+?)\s*(?:\*/)?\s*$", re.IGNORECASE)
JUSTIFICATION = re.compile(r'justification\s*=\s*"([^"]*)"')
# Lines that may sit between a suppression and its reason: comments and other annotations.
ABOVE = re.compile(r"^\s*(//|/\*|\*|@)")


def has_reason(text):
    match = REASON.search(text)
    return bool(match) and len(match.group(1).strip()) >= MIN_REASON


def reasoned(lines, index):
    line = lines[index]
    disabled = DISABLED_VALUE.search(line)
    if disabled and len(disabled.group(1).strip()) >= MIN_REASON:
        return True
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
    found, missing, everything = 0, [], []
    source = os.path.join(root, "src")
    for folder, _, files in os.walk(source):
        for name in sorted(files):
            if not name.endswith(".java"):
                continue
            file = os.path.join(folder, name)
            with open(file, encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
            for index, line in enumerate(lines):
                where = f"{os.path.relpath(file, root)}:{index + 1}: {line.strip()}"
                if SUPPRESS_ALL.search(" ".join(lines[index:index + 3])) and "SuppressWarnings" in line:
                    everything.append(where)
                elif SUPPRESSION.search(line):
                    found += 1
                    if not reasoned(lines, index):
                        missing.append(where)
    return found, missing, everything


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else ROOT
    found, missing, everything = scan(root)
    if everything:
        print('@SuppressWarnings("all") is never accepted: name the check you switch off, with a reason:',
              file=sys.stderr)
        print("\n".join(f"  {entry}" for entry in everything), file=sys.stderr)
    if missing:
        print("In-code suppressions need a reason: add a comment 'Reason: <why>' (at least "
              f"{MIN_REASON} characters) on the same line or directly above, or justification = \"...\" "
              "for @SuppressFBWarnings:", file=sys.stderr)
        print("\n".join(f"  {entry}" for entry in missing), file=sys.stderr)
    if missing or everything:
        return 1
    if found:
        print(f"{found} in-code suppression(s), each with a reason. Reviewers: check the reasons.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
