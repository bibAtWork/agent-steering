#!/usr/bin/env bash
# PostToolUse hook: formats only the files the agent just wrote (paths come from the hook payload).
cd "$(dirname "$0")/../.." || exit 0
files=()
while IFS= read -r file; do files+=("$file"); done < <(python3 scripts/agent-hooks/hook_input.py paths)
[ ${#files[@]} -gt 0 ] || exit 0
./scripts/lang/format.sh "${files[@]}" >&2 || { echo "Formatting failed, see output above." >&2; exit 1; }
