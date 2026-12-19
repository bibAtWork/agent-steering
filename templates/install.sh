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
mkdir -p "$stage"/{.claude/skills,.kiro/skills,.kiro/hooks,.kiro/settings,.github,docs}
cp -R "$common/AGENTS.md" "$common/CLAUDE.md" "$common/scripts" "$common/architecture" "$common/quality" "$stage/"
cp -R "$common/skills/." "$stage/.claude/skills/"
cp -R "$common/skills/." "$stage/.kiro/skills/"
cp "$common/agents/claude-settings.json" "$stage/.claude/settings.json"
cp "$common/agents/kiro-hooks.json" "$stage/.kiro/hooks/guardrails.json"
cp "$common/agents/kiro-sandbox.json" "$stage/.kiro/settings/sandbox.json"
cp -R "$common/.github/." "$stage/.github/"
cp "$here/../STEERING.md" "$stage/docs/STEERING.md"
cp -R "$common/docs/architecture" "$stage/docs/"
# Language files; example/ is this repository's sample project, quality/ is merged below.
(cd "$lang" && tar cf - --exclude=./CODEOWNERS --exclude=./example --exclude=./quality --exclude=./agents .) |
  (cd "$stage" && tar xf -)
# The language's sandbox additions (caches, package hosts) extend the common Claude Code sandbox settings.
if [ -f "$lang/agents/claude-sandbox.json" ]; then
  python3 - "$stage/.claude/settings.json" "$lang/agents/claude-sandbox.json" <<'PY'
import json, sys
settings_path, extra_path = sys.argv[1:]
settings, extra = json.load(open(settings_path)), json.load(open(extra_path))
sandbox = settings["sandbox"]
for section, values in extra.items():
    for key, items in values.items():
        target = sandbox.setdefault(section, {}).setdefault(key, [])
        target += [item for item in items if item not in target]
json.dump(settings, open(settings_path, "w"), indent=2)
open(settings_path, "a").write("\n")
PY
fi
for file in "$lang"/quality/*; do
  [ -e "$file" ] && cat "$file" >>"$stage/quality/$(basename "$file")"
done
{ printf '%s\n' /AGENTS.md /CLAUDE.md /.claude/ /.kiro/ /.github/ /scripts/ /quality/ /docs/STEERING.md /docs/language.md \
    /docs/architecture/ /docs/adr/ /.aidlc-plugins/ '/aidlc/spaces/*/memory/' \
    /.trivyignore /.trivyignore.yaml /trivy.yaml /trivy-secret.yaml
  grep -v '^\s*\(#\|$\)' "$lang/CODEOWNERS"; } | sed "s|\$| $owner|" >"$stage/.github/CODEOWNERS"
chmod +x "$stage"/scripts/*.sh "$stage"/scripts/*/*.sh
# Never ship bytecode caches: integrity.py reports any cache in a developer-only folder.
find "$stage" -name __pycache__ -prune -exec rm -rf {} +

conflicts=$(cd "$stage" && find . -type f | sed 's|^\./||' | sort | while IFS= read -r file; do
  if [ -e "$target/$file" ] || [ -L "$target/$file" ]; then echo "  $file"; fi
done)
if [ -n "$conflicts" ]; then
  printf 'These files already exist in %s. Nothing was installed; merge them by hand:\n%s\n' "$target" "$conflicts" >&2
  exit 1
fi
(cd "$stage" && tar cf - .) | (cd "$target" && tar xf -)
# The sandbox's protected paths come from the guard's rules and must exist (agent_config.py explains why).
python3 "$target/scripts/agent-hooks/agent_config.py" render
# The arc42 document's generated parts (quality goals and requirements, diagrams) from the merged catalogue.
python3 "$target/scripts/architecture/arc42.py" generate ||
  echo "warning: docs/architecture/arc42.md was not generated; run python3 scripts/architecture/arc42.py generate" >&2
echo "Installed. See templates/README.md for the remaining steps."
