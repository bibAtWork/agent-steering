#!/usr/bin/env bash
# SessionStart hook: records HEAD once per session, so the Stop hook can tell what the session changed.
# Keyed by session_id and never overwritten: resuming or compacting keeps the base, parallel sessions
# keep their own.
cd "$(dirname "$0")/../.." || exit 0
id=$(python3 scripts/agent-hooks/hook_input.py session 2>/dev/null)
dir=$(git rev-parse --git-path agent-sessions 2>/dev/null) || exit 0
mkdir -p "$dir" || exit 0
find "$dir" -type f -mtime +30 -delete 2>/dev/null
marker="$dir/${id:-default}"
[ -s "$marker" ] && exit 0
git rev-parse HEAD >"$marker" 2>/dev/null || rm -f "$marker"
exit 0
