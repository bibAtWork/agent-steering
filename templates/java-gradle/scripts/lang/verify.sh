#!/usr/bin/env bash
# Java checks: one Gradle run (--continue), then results.py writes build/verify/results/<check id>.
# qualityGateSelfCheck only exists while build.gradle applies gradle/quality.gradle, and the build fails
# there if a gate was disabled or weakened; a skipped gate task counts as failed.
set -uo pipefail
cd "$(dirname "$0")/../.."
mkdir -p build/verify/results
echo 'skipped Gradle runs no library code when resolving; build plugins do and are not checked' \
  >build/verify/results/FF-SEC-INSTALL
gates=(compileJava formatCheck checkstyleMain checkstyleTest test jacocoTestCoverageVerification spotbugsMain pitest)
# In-code suppressions (Checkstyle, Error Prone/NullAway, SpotBugs) are allowed only with a written reason;
# disabling a whole check stays forbidden (gate self-check). See scripts/lang/suppressions.py.
python3 scripts/lang/suppressions.py || exit 1
# Mutation testing (N6): locally only the production classes changed since the session base
# (VERIFY_BASE from the Stop hook, else the upstream merge-base), so the Stop hook stays within its time
# limit; CI always mutates every class.
pit_args=()
export PITEST_SCOPE=all
base=${VERIFY_BASE:-$(git merge-base HEAD '@{upstream}' 2>/dev/null || git merge-base HEAD origin/HEAD 2>/dev/null || true)}
if [ "$(sed -n 's/^mutation\.run=//p' quality/thresholds.properties | tail -n 1)" != on ]; then
  # Off unless the project turns it on: one run over a grown code base takes hours.
  PITEST_SCOPE=off
  gates=("${gates[@]/pitest}")
elif [ -z "${CI:-}" ] && [ -n "$base" ]; then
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
