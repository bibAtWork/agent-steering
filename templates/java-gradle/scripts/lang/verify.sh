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
log=$(mktemp)
trap 'rm -f "$log"' EXIT
./gradlew --console=plain --continue qualityGateSelfCheck "${gates[@]}" 2>&1 | tee "$log"
gradle_status=${PIPESTATUS[0]}
python3 scripts/lang/results.py "$log" || exit 1
exit "$gradle_status"
