#!/usr/bin/env bash
# Usage: install.sh <language-template> <target-repo> <github-owner>
# Assembles the guardrails in a staging folder, refuses to overwrite any existing file, then copies.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# -eq 3 ] || { sed -n 2p "$0" >&2; exit 2; }
lang="$here/$1"; target=$2; owner="@${3#@}"; common="$here/common"
[ -d "$lang/scripts/lang" ] || { echo "unknown language template: $1" >&2; exit 2; }
[ -f "$here/../STEERING.md" ] || { echo "STEERING.md not found next to templates/" >&2; exit 1; }
target=$(cd "$target" 2>/dev/null && pwd) || { echo "target folder $2 does not exist" >&2; exit 2; }

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage"/{.claude/skills,.kiro/skills,.kiro/hooks,.github,docs}
cp -R "$common/AGENTS.md" "$common/CLAUDE.md" "$common/scripts" "$common/architecture" "$common/quality" "$stage/"
cp -R "$common/skills/." "$stage/.claude/skills/"
cp -R "$common/skills/." "$stage/.kiro/skills/"
cp "$common/agents/claude-settings.json" "$stage/.claude/settings.json"
cp "$common/agents/kiro-hooks.json" "$stage/.kiro/hooks/guardrails.json"
cp "$here/../STEERING.md" "$stage/docs/STEERING.md"
# Language files; example/ is this repository's sample project, quality/ is merged below.
(cd "$lang" && tar cf - --exclude=./CODEOWNERS --exclude=./example --exclude=./quality .) | (cd "$stage" && tar xf -)
for file in "$lang"/quality/*; do
  [ -e "$file" ] && cat "$file" >>"$stage/quality/$(basename "$file")"
done
{ printf '%s\n' /AGENTS.md /CLAUDE.md /.claude/ /.kiro/ /.github/ /scripts/ /quality/ /docs/STEERING.md /docs/language.md \
    /.trivyignore /.trivyignore.yaml /trivy.yaml /trivy-secret.yaml
  grep -v '^\s*\(#\|$\)' "$lang/CODEOWNERS"; } | sed "s|\$| $owner|" >"$stage/.github/CODEOWNERS"
chmod +x "$stage"/scripts/*.sh "$stage"/scripts/*/*.sh

conflicts=$(cd "$stage" && find . -type f | sed 's|^\./||' | sort | while IFS= read -r file; do
  if [ -e "$target/$file" ] || [ -L "$target/$file" ]; then echo "  $file"; fi
done)
if [ -n "$conflicts" ]; then
  printf 'These files already exist in %s. Nothing was installed; merge them by hand:\n%s\n' "$target" "$conflicts" >&2
  exit 1
fi
(cd "$stage" && tar cf - .) | (cd "$target" && tar xf -)
echo "Installed. See templates/README.md for the remaining steps."
