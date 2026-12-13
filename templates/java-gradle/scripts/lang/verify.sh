#!/usr/bin/env bash
# Java gate: one Gradle run. qualityGateSelfCheck only exists while build.gradle applies
# gradle/quality.gradle, and the build fails there if a gate was disabled or weakened.
set -euo pipefail
cd "$(dirname "$0")/../.."
gates=(spotlessCheck checkstyleMain checkstyleTest test jacocoTestCoverageVerification)
# OPEN DECISION: in-code suppressions (google_checks.xml honours @SuppressWarnings("checkstyle:...") and
# CHECKSTYLE.SUPPRESS comments) would let an agent silence the linter, so they fail the gate. Reviewed
# exceptions go into the human-owned config/checkstyle/suppressions.xml instead.
inline=$(grep -rnE 'CHECKSTYLE\.SUPPRESS|SuppressWarnings\("checkstyle:' src 2>/dev/null || true)
if [ -n "$inline" ]; then
  printf 'In-code Checkstyle suppressions are not allowed (use config/checkstyle/suppressions.xml):\n%s\n' "$inline" >&2
  exit 1
fi
log=$(mktemp)
trap 'rm -f "$log"' EXIT
if ! ./gradlew --console=plain qualityGateSelfCheck "${gates[@]}" 2>&1 | tee "$log"; then
  exit 1
fi
pattern=$(IFS='|'; echo "${gates[*]}")
skipped=$(grep -E "^> Task :($pattern) SKIPPED|^> Task :(test|jacocoTestCoverageVerification) NO-SOURCE" "$log" || true)
if [ -n "$skipped" ]; then
  printf 'A quality gate was skipped or had nothing to check, which counts as a failure:\n%s\n' "$skipped" >&2
  exit 1
fi
executed=$(cat build/test-results/test/*.xml 2>/dev/null | grep -c '<testcase' || true)
if [ "${executed:-0}" -lt 1 ]; then
  echo "No test was executed, which counts as a failure." >&2
  exit 1
fi
