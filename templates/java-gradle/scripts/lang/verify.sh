#!/usr/bin/env bash
set -euo pipefail
grep -qs "gradle/quality.gradle" build.gradle build.gradle.kts || { echo "build file no longer applies gradle/quality.gradle" >&2; exit 1; }
./gradlew spotlessCheck checkstyleMain checkstyleTest test jacocoTestCoverageVerification
