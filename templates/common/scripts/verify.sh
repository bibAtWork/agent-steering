#!/usr/bin/env bash
# The single gate, identical locally and in CI.
# 1. Consistency: skills in sync (except AI-DLC's aidlc*, which it adds for the configured harness only);
#    quality/attributes.yaml matches the registered checks and features.
# 2. Every check runs and writes build/verify/results/<check id> (scripts/agent-hooks/integrity.py,
#    scripts/security.sh, scripts/lang/verify.sh, scripts/architecture/arc42.py).
# 3. Per-quality-attribute summary, by priority. Fails if any scenario or check fails.
set -uo pipefail
cd "$(dirname "$0")/.."
diff -r -x 'aidlc*' .claude/skills .kiro/skills >/dev/null || { echo "skills differ between .claude and .kiro" >&2; exit 1; }
python3 scripts/quality/catalogue.py check || { echo "quality/attributes.yaml or quality/thresholds.properties is inconsistent, see above" >&2; exit 1; }
rm -rf build/verify && mkdir -p build/verify/results
SECONDS=0
status=0
python3 scripts/agent-hooks/integrity.py --record || status=1
python3 scripts/agent-hooks/aidlc_gates.py check --result build/verify/results/FF-SEC-AIDLC || status=1
./scripts/security.sh || status=1
./scripts/lang/verify.sh || status=1
# The arc42 document's generated parts are refreshed, never a reason to fail (arc42.py explains the rules).
python3 scripts/architecture/arc42.py generate || status=1
python3 scripts/architecture/arc42.py check --result build/verify/results/FF-MNT-ARCH-DOCS || status=1
limit=$(sed -n 's/^verify\.duration\.max\.seconds=//p' quality/thresholds.properties | tail -n 1)
if [ "$SECONDS" -le "${limit:-0}" ]; then
  echo "pass ${SECONDS} s (at most ${limit} s)"
else
  echo "fail ${SECONDS} s, more than the ${limit:-unset} s of verify.duration.max.seconds"
  status=1
fi >build/verify/results/FF-MNT-VERIFY-TIME
echo
python3 scripts/quality/catalogue.py report || status=1
exit $status
