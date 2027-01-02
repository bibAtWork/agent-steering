#!/usr/bin/env bash
# Installs templates/java-gradle into a fresh repository holding the sample project and runs verify.sh.
# Needs JDK 21, Gradle (only to generate the wrapper), Trivy, Python 3 with PyYAML, and network access to
# Maven Central and the Gradle plugin portal.
# Usage: tests/sample/run.sh [work-folder]
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
template="$repo/templates/java-gradle"
work=${1:-$(mktemp -d)}
gradle_version=${GRADLE_VERSION:-9.9.4}
mkdir -p "$work"
cd "$work"
git init -q .

echo "== sample project"
(cd "$template/example" && tar cf - --exclude=./README.md --exclude=./architect --exclude=./weakened-gates.txt .) | tar xf -
sed -n '/^plugins/,$p' "$template/gradle/build-snippet.txt" >build.gradle
wrapper=$(mktemp -d)
(cd "$wrapper" && touch settings.gradle && gradle -q wrapper --gradle-version "$gradle_version")
cp -R "$wrapper/gradlew" "$wrapper/gradlew.bat" "$wrapper/gradle" .

echo "== install"
bash "$repo/templates/install.sh" java-gradle . sample-owner
echo "== architect-approved files: features, catalogue additions, architecture documentation"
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
# The architect's arc42 document and diagrams: generated parts from the merged catalogue and the ADRs.
python3 scripts/architecture/arc42.py generate
# Maven Central rate-limits CI runners (HTTP 429): retry resolution with backoff.
# Gradle's own HTTP retries, for this sample only.
printf '%s\n' systemProp.org.gradle.internal.repository.max.tentatives=4 \
  systemProp.org.gradle.internal.repository.initial.backoff=2000 >>gradle.properties
for attempt in 1 2 3; do
  ./gradlew -q dependencies --write-locks >/dev/null && break
  [ "$attempt" -lt 3 ] || exit 1
  echo "dependency resolution failed, retrying in $((attempt * 60)) s" >&2
  sleep $((attempt * 60))
done
git add -A
git -c user.name=ci -c user.email=ci@example.invalid commit -qm "sample: install guardrails"

echo "== verify"
./scripts/verify.sh
echo "== a duplicated test is reported by the overlap helper"
tests=src/test/java/com/example/domain/model
sed 's/OrderTest/OrderAgainTest/' "$tests/OrderTest.java" >"$tests/OrderAgainTest.java"
python3 scripts/lang/test_overlap.py HEAD >"$work/overlap.log" 2>&1 || { cat "$work/overlap.log" >&2; exit 1; }
grep -q 'OrderAgainTest\..*also covered by.*OrderTest\.' "$work/overlap.log" || {
  cat "$work/overlap.log" >&2; echo "NOT REPORTED: a duplicated test" >&2; exit 1; }
rm "$tests/OrderAgainTest.java"
echo "reported: a duplicated test"

echo "== the gate protects itself: each weakened build.gradle must fail"
cp build.gradle "$work/build.gradle.orig"
while IFS= read -r weakening; do
  case "$weakening" in ''|'#'*) continue ;; esac
  # "@task snippet": the check runs when that task executes (e.g. which classes SpotBugs analyses).
  task=
  case "$weakening" in @*) task=${weakening%% *}; task=${task#@}; weakening=${weakening#* } ;; esac
  cp "$work/build.gradle.orig" build.gradle
  printf '\n%s\n' "$weakening" >>build.gradle
  if ./gradlew -q qualityGateSelfCheck $task >"$work/weakened.log" 2>&1; then
    echo "NOT DETECTED: $weakening" >&2
    exit 1
  fi
  grep -q 'Quality gate weakened' "$work/weakened.log" || { cat "$work/weakened.log" >&2; exit 1; }
  echo "detected: $weakening"
done <"$template/example/weakened-gates.txt"
cp "$work/build.gradle.orig" build.gradle

echo "== a build plugin nobody approved must fail (FF-SEC-INSTALL)"
cp config/build-code.txt "$work/build-code.orig"
sed -i '/info\.solidsoft\.pitest/d' config/build-code.txt
if ./gradlew -q qualityGateSelfCheck >"$work/build-code.log" 2>&1; then
  echo "NOT DETECTED: unapproved build plugin" >&2
  exit 1
fi
grep -q 'build code not approved: buildscript info.solidsoft.pitest' "$work/build-code.log" ||
  { cat "$work/build-code.log" >&2; exit 1; }
cp "$work/build-code.orig" config/build-code.txt
echo "detected: unapproved build plugin"

echo "== production code outside the base package must fail (round 3, #9)"
mkdir -p src/main/java/org/other
printf 'package org.other;\n\npublic class Outside {}\n' >src/main/java/org/other/Outside.java
if ./gradlew -q qualityGateSelfCheck >"$work/outside.log" 2>&1; then
  echo "NOT DETECTED: class outside the base package" >&2
  exit 1
fi
grep -q 'Quality gate weakened' "$work/outside.log" || { cat "$work/outside.log" >&2; exit 1; }
rm -r src/main/java/org
echo "detected: class outside the base package"

echo "== a dependency the building-block diagram does not draw must fail (ArchUnit)"
printf '%s\n' 'package com.example.domain.model;' '' 'import com.example.application.PaymentProvider;' '' \
  '/** Points outwards: the diagram has no arrow from domain to application. */' \
  'public final class Outwards {' '  private Outwards() {}' '' \
  '  /** Uses the application layer. */' '  public static Class<PaymentProvider> port() {' \
  '    return PaymentProvider.class;' '  }' '}' >src/main/java/com/example/domain/model/Outwards.java
if ./gradlew -q test --tests architecture.ArchitectureTest >"$work/diagram.log" 2>&1; then
  echo "NOT DETECTED: dependency from domain to application" >&2
  exit 1
fi
grep -qi 'plantuml\|building-blocks' "$work/diagram.log" build/test-results/test/*.xml || { cat "$work/diagram.log" >&2; exit 1; }
rm src/main/java/com/example/domain/model/Outwards.java
echo "detected: dependency the diagram does not draw"
mkdir -p src/main/java/com/example/billing
printf '%s\n' 'package com.example.billing;' '' '/** A building block the diagram does not name. */' \
  'public final class Invoice {}' >src/main/java/com/example/billing/Invoice.java
if python3 scripts/architecture/arc42.py check >"$work/undrawn.log" 2>&1; then
  echo "NOT DETECTED: building block missing from the diagram" >&2
  exit 1
fi
grep -q "building block 'billing'" "$work/undrawn.log" || { cat "$work/undrawn.log" >&2; exit 1; }
rm -r src/main/java/com/example/billing
echo "detected: building block missing from the diagram"

echo "== a Then line implemented by a @Given method must fail (round 3, #10)"
sneaky=src/test/java/com/example/bdd/SneakySteps.java
feature=src/test/resources/features/order-payment.feature
cp "$feature" "$work/feature.orig"
printf '%s\n' 'package com.example.bdd;' '' 'import io.cucumber.java.en.Given;' '' 'public class SneakySteps {' \
  '  @Given("the order is checked")' '  public void theOrderIsChecked() {}' '}' >"$sneaky"
printf '\n  Scenario: Sneaky\n    Given the payment provider confirms payments\n    When a customer submits an order\n    Then the order is checked\n' >>"$feature"
./gradlew -q test --tests bdd.RunCucumberTest >"$work/sneaky.log" 2>&1 || true
printf '> Task :test\n' >"$work/sneaky-gradle.log"
python3 scripts/lang/results.py "$work/sneaky-gradle.log"
grep -q '@Given' build/verify/results/FF-FUN-ACCEPTANCE || {
  cat build/verify/results/FF-FUN-ACCEPTANCE "$work/sneaky.log" >&2
  exit 1
}
rm "$sneaky"
cp "$work/feature.orig" "$feature"
echo "detected: Then line implemented by a @Given method"

echo "== a Then step that asserts nothing must fail (N5)"
vacuous=src/test/java/com/example/bdd/VacuousSteps.java
printf '%s\n' 'package com.example.bdd;' '' 'import io.cucumber.java.en.Then;' '' 'public class VacuousSteps {' \
  '  @Then("nothing is checked")' '  public void nothingIsChecked() {}' '}' >"$vacuous"
if ./gradlew -q test --tests architecture.StepDefinitionTest >"$work/vacuous.log" 2>&1; then
  echo "NOT DETECTED: empty Then step" >&2
  exit 1
fi
grep -q 'asserts nothing' "$work/vacuous.log" build/test-results/test/*.xml || { cat "$work/vacuous.log" >&2; exit 1; }
rm "$vacuous"
echo "detected: empty Then step"
echo "== a developer-only file changed outside a signed commit must fail (FF-SEC-GUARDRAILS)"
printf '\nexit 0\n' >>scripts/security.sh
if python3 scripts/agent-hooks/integrity.py >"$work/integrity.log" 2>&1; then
  echo "NOT DETECTED: uncommitted change to scripts/security.sh" >&2
  exit 1
fi
git -c user.name=agent -c user.email=agent@example.invalid -c commit.gpgsign=false commit -qam "agent: skip security"
git branch -f base HEAD~1
if GUARDRAIL_BASE=base python3 scripts/agent-hooks/integrity.py >"$work/integrity.log" 2>&1; then
  echo "NOT DETECTED: unsigned commit to scripts/security.sh" >&2
  exit 1
fi
grep -q 'not signed by the developer' "$work/integrity.log" || { cat "$work/integrity.log" >&2; exit 1; }
git reset -q --hard base
echo "detected: change to a developer-only file without the developer's signature"
echo "== sample passed"
