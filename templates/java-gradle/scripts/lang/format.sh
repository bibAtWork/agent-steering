#!/usr/bin/env bash
# Formats the given files (Spotless IDE hook), or the whole project when called without arguments.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ $# -gt 0 ] || exec ./gradlew -q spotlessApply
for file in "$@"; do
  case "$file" in
    *.java) ./gradlew -q spotlessApply "-PspotlessIdeHook=$(realpath "$file")" ;;
  esac
done
