#!/usr/bin/env bash
# Usage: templates/aidlc/install.sh <target-repo>
# Adds the agent-steering AI-DLC plugin to a project that has the harness (templates/install.sh) and AI-DLC
# (aidlc config --harness claude|kiro), and sets a test-first testing posture where the team has none.
# Refuses to overwrite the plugin. AI-DLC's own tools build and select it: the steps are printed at the end.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# -eq 1 ] || { sed -n 2p "$0" >&2; exit 2; }
target=$(cd "$1" 2>/dev/null && pwd) || { echo "target folder $1 does not exist" >&2; exit 2; }
[ -f "$target/scripts/agent-hooks/aidlc_gates.py" ] ||
  { echo "install the harness first: templates/install.sh <language> $1 <github-owner>" >&2; exit 2; }
compgen -G "$target/aidlc/spaces/*/memory" >/dev/null ||
  { echo "install AI-DLC first: aidlc config --harness claude (or kiro); see templates/aidlc/README.md" >&2; exit 2; }
[ ! -e "$target/.aidlc-plugins/agent-steering" ] ||
  { echo ".aidlc-plugins/agent-steering already exists in $target; nothing was installed" >&2; exit 1; }

mkdir -p "$target/.aidlc-plugins"
cp -R "$here/agent-steering" "$target/.aidlc-plugins/"
# A plugin may not set the testing posture (AI-DLC refuses Methodology in plugin rules), so the team's
# memory gets it, unless the team already chose one.
python3 - "$target" <<'PY'
import glob, os, re, sys
target = sys.argv[1]
sys.path.insert(0, os.path.join(target, "scripts", "agent-hooks"))
sys.dont_write_bytecode = True
from aidlc_gates import posture
POSTURE = ("- **Methodology**: bdd\n"
           "- **Ordering**: For each approved Gherkin scenario: automate it, then Red, Green, Refactor unit tests "
           "until it passes (skill bdd-tdd).\n")
for memory in sorted(glob.glob(os.path.join(target, "aidlc", "spaces", "*", "memory"))):
    team = os.path.join(memory, "team.md")
    text = open(team, encoding="utf-8").read() if os.path.isfile(team) else "# Team-Level Rules\n"
    if posture(text):
        print(f"kept the team's testing posture in {os.path.relpath(team, target)}")
        continue
    heading = re.search(r"^## Testing Posture[ \t]*\n", text, re.M)
    if heading:
        text = text[:heading.end()] + "\n" + POSTURE + text[heading.end():]
    else:
        text = text.rstrip("\n") + "\n\n## Testing Posture\n\n" + POSTURE
    open(team, "w", encoding="utf-8").write(text)
    print(f"set a test-first testing posture in {os.path.relpath(team, target)}")
PY
# .aidlc-plugins/ is a guardrail path: the agents' sandbox must cover it.
python3 "$target/scripts/agent-hooks/agent_config.py" render
cat <<'STEPS'
Installed .aidlc-plugins/agent-steering. Finish with AI-DLC's own tools (templates/aidlc/README.md):
  1. aidlc plugin validate .aidlc-plugins/agent-steering
  2. aidlc plugin test .aidlc-plugins/agent-steering --install .
  3. aidlc plugin build claude --plugin-root .aidlc-plugins/agent-steering   (kiro: build kiro)
  4. Claude Code: add the built plugin to Claude Code and install it (/plugin marketplace add, /plugin install).
     Kiro: copy the built .kiro folder into the project and run aidlc engine plugin sync.
  5. aidlc engine plugin select aidlc,agent-steering
  6. Commit the changes with your signature, then run ./scripts/verify.sh (check FF-SEC-AIDLC).
On the copy channel, run the aidlc commands as: bun .claude/tools/aidlc.ts <command>.
STEPS
