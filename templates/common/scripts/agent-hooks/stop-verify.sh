#!/usr/bin/env bash
# Stop hook. Claude Code: exit 2 sends the agent back to work (once). Kiro: reports only.
# Skips verify.sh only if nothing changed since the session started: same HEAD and a clean tree.
# A commit by the agent is a change too, so committing does not skip verification.
# A verify.sh that runs out of time counts as failed (VERIFY_TIMEOUT seconds, below the hook timeout).
cd "$(dirname "$0")/../.." || exit 1
input=$(cat)
id=$(printf '%s' "$input" | python3 scripts/agent-hooks/hook_input.py session 2>/dev/null)

session_base() {
  local marker
  marker=$(git rev-parse --git-path "agent-sessions/${id:-default}" 2>/dev/null) || return 0
  if [ -s "$marker" ]; then cat "$marker"; return 0; fi
  # No SessionStart record (older harness): fall back to the upstream branch.
  git merge-base HEAD '@{upstream}' 2>/dev/null || git merge-base HEAD origin/HEAD 2>/dev/null || true
}

base=$(session_base)
head=$(git rev-parse HEAD 2>/dev/null || true)
if [ -n "$base" ] && [ "$base" = "$head" ] && [ -z "$(git status --porcelain 2>/dev/null)" ]; then
  exit 0
fi
limit=${VERIFY_TIMEOUT:-540}
# Portable (macOS has no GNU timeout); kills verify.sh and its children, e.g. Gradle, on timeout.
log=$(VERIFY_BASE="$base" python3 scripts/agent-hooks/run_with_timeout.py "$limit" ./scripts/verify.sh 2>&1)
status=$?
[ "$status" -eq 0 ] && exit 0
if [ "$status" -eq 124 ]; then
  message="verify.sh timed out after $limit s, so this work is NOT verified. Run ./scripts/verify.sh and fix what it reports, or ask the user."
else
  message="verify.sh failed. Fix the code, not the checks."
fi
printf '%s\n%s\n' "$message" "$(printf '%s' "$log" | tail -n 40)" >&2
printf '%s' "$input" | grep -Eq '"stop_hook_active": *true' && exit 1
exit 2
