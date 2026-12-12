#!/usr/bin/env bash
# Claude Code: exit 2 sends the agent back to work (once). Kiro: reports only.
cd "$(dirname "$0")/../.." || exit 1
input=$(cat)
[ -z "$(git status --porcelain 2>/dev/null)" ] && git rev-parse 2>/dev/null && exit 0
log=$(./scripts/verify.sh 2>&1) && exit 0
printf 'verify.sh failed. Fix the code, not the checks.\n%s\n' "$(printf '%s' "$log" | tail -n 40)" >&2
printf '%s' "$input" | grep -Eq '"stop_hook_active": *true' && exit 1
exit 2
