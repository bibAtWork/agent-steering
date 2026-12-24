#!/usr/bin/env python3
"""In-code suppressions are allowed only with a written reason (owner decision).

Covers everything in src/ and tests/ that switches a check off for a site: # noqa, # type: ignore, # nosec,
# pragma: no cover/branch/mutate, # fmt: off/skip, # isort:, CodeQL lgtm[...] / codeql[...], # nosemgrep,
skipped or expected-to-fail tests, and @no_type_check.
A reason is a comment "Reason: <at least 10 characters>" on the same line or in the comment and decorator
lines directly above, or reason="<at least 10 characters>" on a pytest skip or xfail mark.
Never accepted: suppressions that name no rule (bare # noqa, # type: ignore, # nosec) or cover a whole file
(# ruff: noqa, # mypy: ..., a # type: ignore on a line of its own).
Exit 1 and list every problem; otherwise print how many suppressions there are, so a reviewer sees them.
"""
import io
import os
import re
import sys
import tokenize

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MIN_REASON = 10
COMMENT = re.compile(r"#\s*(noqa\b|type:\s*ignore|nosec\b|pragma:\s*no\s*(cover|branch|mutate)|"
                     r"fmt:\s*(off|skip)|isort:|nosemgrep)|\blgtm\[|\bcodeql\[", re.IGNORECASE)
CODE = re.compile(r"\bmark\.(skip|skipif|xfail)\b|\bpytest\.(skip|xfail|importorskip)\s*\(|"
                  r"\bimportorskip\s*\(|@(\w+\.)*no_type_check\b|\bunittest\.skip")
WHOLE_FILE = re.compile(r"#\s*(ruff|flake8):\s*noqa|#\s*mypy:", re.IGNORECASE)
UNNAMED = re.compile(r"#\s*noqa(?!\s*:\s*[A-Z])|#\s*type:\s*ignore(?!\[)|#\s*nosec(?!\s*:?\s*B\d)",
                     re.IGNORECASE)
TYPE_IGNORE = re.compile(r"#\s*type:\s*ignore", re.IGNORECASE)
REASON = re.compile(r"Reason:\s*(.+?)\s*$", re.IGNORECASE)
MARK_REASON = re.compile(r"""reason\s*=\s*["']([^"']*)["']""")
ABOVE = re.compile(r"^\s*(#|@)")


def split_lines(source):
    """Per line number: (code without strings and comments, comment)."""
    lines = source.splitlines()
    code = list(lines)
    comments = [""] * len(lines)
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type not in (tokenize.COMMENT, tokenize.STRING):
            continue
        (first, start), (last, end) = token.start, token.end
        if token.type == tokenize.COMMENT:
            comments[first - 1] = token.string
        for row in range(first, last + 1):
            text = code[row - 1]
            left = start if row == first else 0
            right = end if row == last else len(text)
            code[row - 1] = text[:left] + " " * (right - left) + text[right:]
    return list(zip(code, comments))


def has_reason(text):
    match = REASON.search(text)
    return bool(match) and len(match.group(1).strip()) >= MIN_REASON


def reasoned(lines, parts, index):
    if has_reason(parts[index][1]):
        return True
    mark = MARK_REASON.search(" ".join(lines[index:index + 4]))
    if CODE.search(parts[index][0]) and mark and len(mark.group(1).strip()) >= MIN_REASON:
        return True
    above = index - 1
    while above >= 0 and ABOVE.match(lines[above]):
        if has_reason(lines[above]):
            return True
        above -= 1
    return False


def check(source):
    """(number of suppressions, lines without a reason, lines that are never accepted)."""
    lines = source.splitlines()
    parts = split_lines(source)
    found, missing, never = 0, [], []
    for index, (code, comment) in enumerate(parts):
        where = (index + 1, lines[index].strip())
        if WHOLE_FILE.search(comment) or UNNAMED.search(comment) or (
                TYPE_IGNORE.search(comment) and not code.strip()):
            never.append(where)
        elif COMMENT.search(comment) or CODE.search(code):
            found += 1
            if not reasoned(lines, parts, index):
                missing.append(where)
    return found, missing, never


def scan(root):
    found, missing, never = 0, [], []
    for top in ("src", "tests"):
        for folder, _, files in os.walk(os.path.join(root, top)):
            for name in sorted(files):
                if not name.endswith(".py"):
                    continue
                file = os.path.join(folder, name)
                with open(file, encoding="utf-8", errors="replace") as handle:
                    source = handle.read()
                shown = os.path.relpath(file, root).replace(os.sep, "/")
                try:
                    count, without, forbidden = check(source)
                except (SyntaxError, tokenize.TokenError) as error:
                    never.append(f"{shown}: cannot be read ({error})")
                    continue
                found += count
                missing += [f"{shown}:{line}: {text}" for line, text in without]
                never += [f"{shown}:{line}: {text}" for line, text in forbidden]
    return found, missing, never


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else ROOT
    found, missing, never = scan(root)
    if never:
        print("Never accepted: name the rule you switch off, on the line it applies to:", file=sys.stderr)
        print("\n".join(f"  {entry}" for entry in never), file=sys.stderr)
    if missing:
        print("In-code suppressions need a reason: add a comment 'Reason: <why>' (at least "
              f"{MIN_REASON} characters) on the same line or directly above:", file=sys.stderr)
        print("\n".join(f"  {entry}" for entry in missing), file=sys.stderr)
    if missing or never:
        return 1
    if found:
        print(f"{found} in-code suppression(s), each with a reason. Reviewers: check the reasons.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
