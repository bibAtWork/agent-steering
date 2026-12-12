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
(cd "$template/example" && tar cf - --exclude=./README.md --exclude=./architect .) | tar xf -
sed -n '/^plugins/,$p' "$template/gradle/build-snippet.txt" >build.gradle
wrapper=$(mktemp -d)
(cd "$wrapper" && touch settings.gradle && gradle -q wrapper --gradle-version "$gradle_version")
cp -R "$wrapper/gradlew" "$wrapper/gradlew.bat" "$wrapper/gradle" .

echo "== install"
bash "$repo/templates/install.sh" java-gradle . sample-owner
echo "== architect-approved files: features and catalogue additions"
(cd "$template/example/architect" && tar cf - --exclude=./quality .) | tar xf -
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
# Maven Central rate-limits CI runners (HTTP 429): retry resolution with backoff.
# Gradle's own HTTP retries, for this sample only.
printf '%s\n' systemProp.org.gradle.internal.repository.max.tentatives=8 \
  systemProp.org.gradle.internal.repository.initial.backoff=2000 >>gradle.properties
for attempt in 1 2 3 4 5; do
  ./gradlew -q dependencies --write-locks >/dev/null && break
  [ "$attempt" -lt 5 ] || exit 1
  echo "dependency resolution failed, retrying in $((attempt * 60)) s" >&2
  sleep $((attempt * 60))
done
git add -A
git -c user.name=ci -c user.email=ci@example.invalid commit -qm "sample: install guardrails"

echo "== verify"
./scripts/verify.sh
echo "== sample passed"
