#!/usr/bin/env bash
# Usage: install.sh <language-template> <target-repo> <github-owner>
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# -eq 3 ] || { sed -n 2p "$0" >&2; exit 2; }
lang="$here/$1"; target=$2; owner="@${3#@}"; common="$here/common"
[ -d "$lang/scripts/lang" ] || { echo "unknown language template: $1" >&2; exit 2; }
[ -f "$here/../STEERING.md" ] || { echo "STEERING.md not found next to templates/" >&2; exit 1; }
for f in AGENTS.md CLAUDE.md .claude/settings.json .kiro/hooks/guardrails.json scripts/verify.sh .github/CODEOWNERS; do
  [ ! -e "$target/$f" ] || { echo "$target/$f exists, merge by hand" >&2; exit 1; }
done
mkdir -p "$target"/{.claude/skills,.kiro/skills,.kiro/hooks,.github,docs}
cp -R "$common/AGENTS.md" "$common/CLAUDE.md" "$common/scripts" "$common/architecture" "$target/"
cp -R "$common/skills/." "$target/.claude/skills/"
cp -R "$common/skills/." "$target/.kiro/skills/"
cp "$common/agents/claude-settings.json" "$target/.claude/settings.json"
cp "$common/agents/kiro-hooks.json" "$target/.kiro/hooks/guardrails.json"
cp "$here/../STEERING.md" "$target/docs/STEERING.md"
(cd "$lang" && tar cf - --exclude=CODEOWNERS .) | (cd "$target" && tar xf -)
{ printf '%s\n' /AGENTS.md /CLAUDE.md /.claude/ /.kiro/ /.github/ /scripts/ /docs/STEERING.md /docs/language.md; cat "$lang/CODEOWNERS"; } |
  sed "s|\$| $owner|" > "$target/.github/CODEOWNERS"
chmod +x "$target"/scripts/*.sh "$target"/scripts/*/*.sh
echo "Installed. See templates/README.md for the remaining steps."
