#!/usr/bin/env bash
# Language-independent security checks (FF-SEC-SECRETS, FF-SEC-DEPENDENCIES); results go to build/verify/results.
# Severities come from quality/thresholds.properties. Security ranks first, so a missing scanner fails.
# SKIP_SECURITY=1 is a human-only local opt-out: the agent guard blocks it, and CI ignores it.
set -uo pipefail
cd "$(dirname "$0")/.."
results=build/verify/results
mkdir -p "$results"
record() { printf '%s\n' "$2" >"$results/$1"; }
severity=$(sed -n 's/^security\.trivy\.severity=//p' quality/thresholds.properties 2>/dev/null | tail -n 1)
if [ -z "$severity" ]; then
  echo "security.trivy.severity missing in quality/thresholds.properties" >&2
  record FF-SEC-SECRETS "fail no severity threshold"; record FF-SEC-DEPENDENCIES "fail no severity threshold"
  exit 1
fi
if ! command -v trivy >/dev/null; then
  if [ -z "${CI:-}" ] && [ "${SKIP_SECURITY:-}" = 1 ]; then
    echo "WARNING: SKIP_SECURITY=1 (human opt-out): security checks skipped locally. CI still runs them." >&2
    record FF-SEC-SECRETS "skipped SKIP_SECURITY=1"; record FF-SEC-DEPENDENCIES "skipped SKIP_SECURITY=1"
    exit 0
  fi
  echo "trivy is not installed, so the security checks (rank 1) cannot run." >&2
  echo "Install a pinned Trivy release (see docs/language.md), or, as a human, set SKIP_SECURITY=1 for a local run." >&2
  record FF-SEC-SECRETS "fail trivy not installed"; record FF-SEC-DEPENDENCIES "fail trivy not installed"
  exit 1
fi
skip=build,target,node_modules,.gradle,.venv
# Only architect-owned files configure Trivy: never trivy.yaml, .trivyignore or trivy-secret.yaml from the
# project root. Accepted findings go into quality/trivyignore.yaml with a reason (architect-approvable).
config=(--config "" --ignorefile quality/trivyignore.yaml --secret-config quality/trivy-secret.yaml)
status=0
if trivy fs --quiet "${config[@]}" --scanners secret --exit-code 1 --skip-dirs "$skip" .; then
  record FF-SEC-SECRETS pass
else
  record FF-SEC-SECRETS "fail see Trivy output above"; status=1
fi
if trivy fs --quiet "${config[@]}" --scanners vuln,misconfig --severity "$severity" --ignore-unfixed --exit-code 1 --skip-dirs "$skip" .; then
  record FF-SEC-DEPENDENCIES pass
else
  record FF-SEC-DEPENDENCIES "fail see Trivy output above"; status=1
fi
exit $status
