#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
diff -r .claude/skills .kiro/skills >/dev/null || { echo "skills differ between .claude and .kiro" >&2; exit 1; }
./scripts/security.sh
./scripts/lang/verify.sh
