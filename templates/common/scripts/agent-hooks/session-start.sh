#!/usr/bin/env bash
# SessionStart hook: records HEAD so the Stop hook can tell whether this session changed anything.
cd "$(dirname "$0")/../.." || exit 0
cat >/dev/null
marker=$(git rev-parse --git-path agent-session-base 2>/dev/null) || exit 0
git rev-parse HEAD >"$marker" 2>/dev/null || rm -f "$marker"
exit 0
