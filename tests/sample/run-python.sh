#!/usr/bin/env bash
# Installs templates/python into a fresh repository holding the sample project, runs verify.sh, and then breaks
# each rule on purpose: a gate that has only been seen passing has not been shown to work.
# Needs Python 3.12+ with PyYAML, uv, Trivy, and network access to PyPI.
# Usage: tests/sample/run-python.sh [work-folder]
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
template="$repo/templates/python"
work=${1:-$(mktemp -d)}
mkdir -p "$work/project" "$work/logs"
logs="$work/logs"
cd "$work/project"
git init -q .

echo "== sample project"
(cd "$template/example" && tar cf - --exclude=./README.md --exclude=./architect .) | tar xf -
echo "== install"
bash "$repo/templates/install.sh" python . sample-owner
echo "== architect-approved files: features, diagrams, catalogue additions"
(cd "$template/example/architect" && tar cf - --exclude=./quality .) | tar xf -
cat "$template/example/architect/quality/thresholds.add.properties" >>quality/thresholds.properties
python3 - "$template/example/architect/quality/attributes.add.yaml" quality/attributes.yaml <<'PY'
import sys, yaml
additions, target = (yaml.safe_load(open(name)) for name in sys.argv[1:])
existing = {attribute["id"]: attribute for attribute in target["attributes"]}
for attribute in additions["attributes"]:
    if attribute["id"] in existing:
        existing[attribute["id"]]["scenarios"] += attribute["scenarios"]
    else:
        target["attributes"].append(attribute)
yaml.safe_dump(target, open(sys.argv[2], "w"), sort_keys=False)
PY
python3 scripts/architecture/arc42.py generate
uv lock -q
git add -A
git -c user.name=ci -c user.email=ci@example.invalid commit -qm "sample: install guardrails"

echo "== verify"
CI=1 ./scripts/verify.sh
unset CI

# Each rule, broken on purpose: <check id> must record a failure. Mutation testing is slow, so a probe
# mutates only the files it changed (as a local run does), unless it asks for CI=1.
expect_fail() {
  local check=$1 what=$2
  if VERIFY_BASE=HEAD ./scripts/lang/verify.sh >"$logs/broken.log" 2>&1; then
    cat "$logs/broken.log" >&2; echo "NOT DETECTED: $what" >&2; exit 1
  fi
  grep -q '^fail' "build/verify/results/$check" || {
    cat "$logs/broken.log" >&2; echo "NOT DETECTED by $check: $what" >&2; exit 1; }
  echo "detected by $check: $what"
  git checkout -q -- src tests pyproject.toml
  git clean -qfd -- src tests
}

printf 'x=1\n' >>src/example/domain/order.py
expect_fail FF-MNT-FORMAT "unformatted code"
printf '\n\ndef Unused(value):\n    import os\n\n    return value\n' >>src/example/domain/order.py
expect_fail FF-MNT-STYLE "lint findings"
printf '\n\ndef shout(value: str | None) -> str:\n    """Shouts."""\n    return value.upper()\n' >>src/example/domain/order.py
expect_fail FF-REL-NULLNESS "possible None dereference"
printf '\n\nfrom example.application.place_order import PlaceOrder\n\n__all__ = ["PlaceOrder"]\n' >src/example/domain/outwards.py
expect_fail FF-MNT-ARCHITECTURE "domain depends on the application layer"
printf 'import sqlite3\n\n__all__ = ["sqlite3"]\n' >src/example/domain/storage.py
expect_fail FF-MNT-ARCHITECTURE "I/O in the domain"
printf 'from pydantic import BaseModel\n\n\nclass Loose(BaseModel):\n    """Mutable."""\n\n    name: str\n' >src/example/domain/loose.py
expect_fail FF-MNT-ARCHITECTURE "a mutable, lax domain model"
mkdir -p src/example/billing && touch src/example/billing/__init__.py && printf 'TOTAL = 1\n' >src/example/billing/invoice.py
expect_fail FF-MNT-ARCHITECTURE "a module the building-block diagram does not name"
printf 'import hashlib\n\n\ndef digest(data: bytes) -> str:\n    """Weak hash."""\n    return hashlib.md5(data).hexdigest()\n' >src/example/application/digest.py
expect_fail FF-SEC-SAST "weak hash"
# Many lines, hardly anything to mutate.
{ printf 'def untested() -> None:\n    """Untested."""\n'; for _ in $(seq 1 100); do printf '    print()\n'; done; } \
  >src/example/application/untested.py
expect_fail FF-MNT-COVERAGE "untested code"
printf 'from example.domain.order import Order\n\n\ndef test_weak() -> None:\n    Order(id="o-1").await_payment().confirm_payment()\n' >tests/unit/test_order.py
rm tests/unit/test_place_order.py
printf '\n' >>src/example/domain/order.py
printf '\n' >>src/example/application/place_order.py
expect_fail FF-MNT-MUTATION "tests that run code without checking it"
printf '\n\ndef test_broken() -> None:\n    assert False\n' >>tests/unit/test_order.py
expect_fail FF-FUN-TESTS "a failing test"
printf '\n\n@then("nothing is checked")\ndef nothing() -> None:\n    return None\n' >>tests/bdd/steps_order.py
expect_fail FF-MNT-ARCHITECTURE "a Then step that asserts nothing"
printf '\n  Scenario: Sneaky\n    Given the payment provider confirms payments\n    When a customer submits an order\n    Then the payment provider confirms payments\n' >>tests/features/order-payment.feature
expect_fail FF-FUN-ACCEPTANCE "a Then line implemented only by a @given step"
sed -i 's/"paid" within/"payment pending" within/' tests/features/order-payment.feature
expect_fail FF-FUN-ACCEPTANCE "a failing scenario"

echo "== code and suppressions the checks must not overlook"
printf 'value = 1  # noqa\n' >>src/example/domain/order.py
expect_fail FF-MNT-STYLE "a bare noqa"
mkdir -p tools && printf 'x = 1\n' >tools/hidden.py
expect_fail FF-MNT-STYLE "code outside src and tests"
rm -r tools
printf '\n[tool.ruff]\nexclude = ["src"]\n[tool.mypy]\nignore_errors = true\n' >>pyproject.toml
printf '\n\ndef shout(value: str | None) -> str:\n    """Shouts."""\n    return value.upper()\n' >>src/example/domain/order.py
expect_fail FF-REL-NULLNESS "tool settings in pyproject.toml that switch checks off"

echo "== a duplicated test is reported by the overlap helper"
cp tests/unit/test_order.py tests/unit/test_order_again.py
python3 scripts/lang/test_overlap.py HEAD >"$logs/overlap.log" 2>&1 || { cat "$logs/overlap.log" >&2; exit 1; }
grep -q 'test_order_again.*also covered by.*test_order\.' "$logs/overlap.log" || {
  cat "$logs/overlap.log" >&2; echo "NOT REPORTED: a duplicated test" >&2; exit 1; }
rm tests/unit/test_order_again.py
echo "reported: a duplicated test"

echo "== a dependency that ships only source must not be built (FF-SEC-INSTALL)"
cp uv.lock "$logs/uv.lock.saved"
mkdir -p "$work/srconly-1.0/srconly"
printf '[project]\nname = "srconly"\nversion = "1.0"\n[build-system]\nrequires = ["setuptools"]\nbuild-backend = "setuptools.build_meta"\n' >"$work/srconly-1.0/pyproject.toml"
: >"$work/srconly-1.0/srconly/__init__.py"
tar -C "$work" -czf "$work/srconly-1.0.tar.gz" srconly-1.0
printf '\n[tool.uv.sources]\nsrconly = { path = "%s" }\n' "$work/srconly-1.0.tar.gz" >>pyproject.toml
sed -i 's/^dependencies = \["pydantic>=2.14"\]/dependencies = ["pydantic>=2.14", "srconly"]/' pyproject.toml
uv lock -q
expect_fail FF-SEC-INSTALL "a dependency that has to be built"
cp "$logs/uv.lock.saved" uv.lock

echo "== a developer-only file changed outside a signed commit must fail (FF-SEC-GUARDRAILS)"
printf '\n' >>config/mypy.ini
if python3 scripts/agent-hooks/integrity.py >"$logs/integrity.log" 2>&1; then
  echo "NOT DETECTED: uncommitted change to config/mypy.ini" >&2
  exit 1
fi
git checkout -q -- config
echo "detected: change to a developer-only file without the developer's signature"
echo "== the unchanged sample still passes"
CI=1 ./scripts/verify.sh
echo "== sample passed"
