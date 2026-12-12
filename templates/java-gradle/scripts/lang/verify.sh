#!/usr/bin/env bash
# Java gate: one Gradle run. qualityGateSelfCheck only exists while build.gradle applies
# gradle/quality.gradle, and the build fails there if a gate was disabled or weakened.
set -euo pipefail
cd "$(dirname "$0")/../.."
gates=(spotlessCheck checkstyleMain checkstyleTest test jacocoTestCoverageVerification)
log=$(mktemp)
trap 'rm -f "$log"' EXIT
if ! ./gradlew --console=plain qualityGateSelfCheck "${gates[@]}" 2>&1 | tee "$log"; then
  exit 1
fi
pattern=$(IFS='|'; echo "${gates[*]}")
skipped=$(grep -E "^> Task :($pattern) SKIPPED" "$log" || true)
if [ -n "$skipped" ]; then
  printf 'A quality gate was skipped, which counts as a failure:\n%s\n' "$skipped" >&2
  exit 1
fi
