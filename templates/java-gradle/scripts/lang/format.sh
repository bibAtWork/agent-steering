#!/usr/bin/env bash
# Formats the given Java files with google-java-format, or the whole project when called without arguments.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ $# -gt 0 ] || exec ./gradlew -q formatApply
files=()
for file in "$@"; do
  case "$file" in
    *.java) files+=("$(realpath "$file")") ;;
  esac
done
[ ${#files[@]} -eq 0 ] || ./gradlew -q formatApply "-PformatFiles=$(IFS=,; echo "${files[*]}")"
