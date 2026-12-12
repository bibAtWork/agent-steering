#!/usr/bin/env python3
"""PreToolUse guard: blocks agent writes to guardrail files. Exit 2 = block."""
import json
import os
import re
import sys

PROTECTED = re.compile(
    r"(^|/)(AGENTS\.md|CLAUDE\.md|\.claude/|\.kiro/(hooks|skills|steering)/|scripts/|\.github/|docs/(STEERING|language)\.md)"
)


def with_language_paths(base):
    """Adds the language template's patterns from scripts/lang/protected.txt."""
    extra = os.path.join(os.path.dirname(__file__), "..", "lang", "protected.txt")
    with open(extra, encoding="utf-8") as lines:
        patterns = [line.strip() for line in lines if line.strip()]
    return re.compile("|".join([base.pattern] + [r"(^|/)" + p for p in patterns]), re.IGNORECASE)
# Best effort only: a shell can always be tricked. CI and code review are the real gate.
SHELL_WRITE = re.compile(r">|\b(rm|mv|cp|tee|truncate|chmod|ln|dd)\b|sed\s+(-\w*\s+)*-i|git\s+(checkout|restore|apply)")


def block(reason):
    print(f"BLOCKED: {reason} Ask the user for approval.", file=sys.stderr)
    sys.exit(2)


def paths_in(value, key=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from paths_in(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from paths_in(v, key)
    elif isinstance(value, str) and ("path" in key.lower() or "file" in key.lower() and len(value) < 500):
        yield value


def main():
    try:
        protected = with_language_paths(PROTECTED)
        event = json.load(sys.stdin)
        tool_input = event["tool_input"]
        command = tool_input.get("command", "")
        root = event.get("cwd") or os.getcwd()
    except Exception:
        block("guard could not read the hook input.")
    mode = sys.argv[1] if len(sys.argv) > 1 else "write"
    if mode == "shell":
        if "--no-verify" in command:
            block("skipping verification is not allowed.")
        cleaned = re.sub(r"\d?>&\d|\d?>\s*/dev/null", "", command)
        if SHELL_WRITE.search(cleaned) and any(protected.search(w.strip("\"'")) for w in cleaned.replace(">", " ").split()):
            block("shell command may modify a guardrail file.")
        return
    paths = list(paths_in(tool_input))
    if not paths:
        block("guard found no file path in a write call.")
    for path in paths:
        full = os.path.normpath(os.path.join(root, path))
        relative = os.path.relpath(full, root).replace(os.sep, "/")
        if protected.search(relative):
            block(f"{relative} is a guardrail file.")


main()
