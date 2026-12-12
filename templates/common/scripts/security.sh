#!/usr/bin/env bash
# Language-independent security checks. Severity thresholds live here only.
set -euo pipefail
cd "$(dirname "$0")/.."
if command -v trivy >/dev/null; then
  trivy fs --scanners secret --exit-code 1 --skip-dirs build,target,node_modules .
  trivy fs --scanners vuln,misconfig --severity CRITICAL,HIGH --ignore-unfixed --exit-code 1 --skip-dirs build,target,node_modules .
elif [ -n "${CI:-}" ]; then
  echo "trivy is required in CI" >&2; exit 1
else
  echo "WARNING: trivy not installed, security checks skipped" >&2
fi
