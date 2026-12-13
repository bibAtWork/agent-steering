#!/usr/bin/env bash
# Java checks: one Gradle run (--continue), then results.py writes build/verify/results/<check id>.
# qualityGateSelfCheck only exists while build.gradle applies gradle/quality.gradle, and the build fails
# there if a gate was disabled or weakened; a skipped gate task counts as failed.
set -uo pipefail
cd "$(dirname "$0")/../.."
mkdir -p build/verify/results
gates=(compileJava spotlessCheck checkstyleMain checkstyleTest test jacocoTestCoverageVerification spotbugsMain pitest)
# OPEN DECISION: in-code suppressions (google_checks.xml honours @SuppressWarnings("checkstyle:...") and
# CHECKSTYLE.SUPPRESS comments) would let an agent silence the linter, so they fail the gate. Reviewed
# exceptions go into the human-owned config/checkstyle/suppressions.xml instead.
inline=$(grep -rnE 'CHECKSTYLE\.SUPPRESS|SuppressWarnings\("checkstyle:|SuppressFBWarnings' src 2>/dev/null || true)
if [ -n "$inline" ]; then
  printf 'In-code suppressions are not allowed (use config/checkstyle/suppressions.xml or config/spotbugs/exclude.xml):\n%s\n' "$inline" >&2
  exit 1
fi
# Mutation testing (N6): locally only the production classes changed since the session base
# (VERIFY_BASE from the Stop hook, else the upstream merge-base), so the Stop hook stays within its time
# limit; CI always mutates every class.
pit_args=()
export PITEST_SCOPE=all
base=${VERIFY_BASE:-$(git merge-base HEAD '@{upstream}' 2>/dev/null || git merge-base HEAD origin/HEAD 2>/dev/null || true)}
if [ -z "${CI:-}" ] && [ -n "$base" ]; then
  changed=$({ git diff --name-only "$base" -- src/main/java; git ls-files --others --exclude-standard -- src/main/java; } |
    sort -u | while IFS= read -r file; do
      case "$file" in *.java) [ -f "$file" ] && printf '%s\n' "$file" ;; esac
    done | sed 's|^src/main/java/||; s|\.java$|*|; s|/|.|g' | paste -sd, -)
  if [ -z "$changed" ]; then
    PITEST_SCOPE=none
    gates=("${gates[@]/pitest}")
  else
    PITEST_SCOPE=changed
    pit_args=("-PpitestTargetClasses=$changed")
  fi
fi
log=$(mktemp)
trap 'rm -f "$log"' EXIT
./gradlew --console=plain --continue ${pit_args[@]+"${pit_args[@]}"} qualityGateSelfCheck ${gates[*]} 2>&1 | tee "$log"
gradle_status=${PIPESTATUS[0]}
python3 scripts/lang/results.py "$log" || exit 1
exit "$gradle_status"
