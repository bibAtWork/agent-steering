#!/usr/bin/env python3
"""Reads a Claude Code or Kiro hook payload. `paths` prints the written files, `session` the session id."""
import json
import os
import re
import sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
# Claude Code: file_path, notebook_path. Kiro fs_write: path. Content keys (file_text, content) never match.
PATH_KEY = re.compile(r"(path|paths|file|files|filename)$", re.IGNORECASE)
MAX_PATH_LENGTH = 4096


def read_event(stream):
    event = json.load(stream)
    if not isinstance(event, dict) or not isinstance(event.get("tool_input"), dict):
        raise ValueError("payload has no tool_input object")
    return event


def is_path(key, value):
    return isinstance(value, str) and (PATH_KEY.search(key) is not None) and (0 < len(value) <= MAX_PATH_LENGTH)


def paths_in(value, key=""):
    """Yields every string stored under a path-like key, at any depth."""
    if isinstance(value, dict):
        for child_key, child in value.items():
            yield from paths_in(child, child_key)
    elif isinstance(value, list):
        for child in value:
            yield from paths_in(child, key)
    elif is_path(key, value):
        yield value


def working_dir(event):
    cwd = event.get("cwd")
    return cwd if isinstance(cwd, str) and os.path.isabs(cwd) else os.getcwd()


def absolute(path, cwd):
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(path)))


def session_id(stream):
    """The payload's session_id, made safe as a file name; empty if there is none."""
    try:
        event = json.load(stream)
    except ValueError:
        return ""
    value = event.get("session_id") if isinstance(event, dict) else None
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value)[:128] if isinstance(value, str) else ""


def main():
    if sys.argv[1:] == ["session"]:
        print(session_id(sys.stdin))
        return
    if sys.argv[1:] != ["paths"]:
        sys.exit("usage: hook_input.py paths|session < payload.json")
    try:
        event = read_event(sys.stdin)
    except (ValueError, OSError) as error:
        sys.exit(f"could not read the hook input: {error}")
    cwd = working_dir(event)
    for path in paths_in(event["tool_input"]):
        print(absolute(path, cwd))


if __name__ == "__main__":
    main()
