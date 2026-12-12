#!/usr/bin/env bash
# Stop hook. Claude Code: exit 2 sends the agent back to work (once). Kiro: reports only.
# Skips verify.sh only if nothing changed since the session started: same HEAD and a clean tree.
# A commit by the agent is a change too, so committing does not skip verification.
cd "$(dirname "$0")/../.." || exit 1
input=$(cat)

session_base() {
  local marker
  marker=$(git rev-parse --git-path agent-session-base 2>/dev/null) || return 0
  if [ -s "$marker" ]; then cat "$marker"; return 0; fi
  # No SessionStart record (older harness): fall back to the upstream branch.
  git merge-base HEAD '@{upstream}' 2>/dev/null || git merge-base HEAD origin/HEAD 2>/dev/null || true
}

base=$(session_base)
head=$(git rev-parse HEAD 2>/dev/null || true)
if [ -n "$base" ] && [ "$base" = "$head" ] && [ -z "$(git status --porcelain 2>/dev/null)" ]; then
  exit 0
fi
log=$(./scripts/verify.sh 2>&1) && exit 0
printf 'verify.sh failed. Fix the code, not the checks.\n%s\n' "$(printf '%s' "$log" | tail -n 40)" >&2
printf '%s' "$input" | grep -Eq '"stop_hook_active": *true' && exit 1
exit 2
