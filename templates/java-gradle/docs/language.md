# Java (Gradle)
- Style: Google Java Style Guide, enforced by google-java-format (Spotless) and Checkstyle.
- Tests: JUnit 5 (Jupiter) on the JUnit Platform. Architecture tests: `src/test/java/architecture/` (ArchUnit).
- BDD: Cucumber-JVM on the JUnit Platform suite engine. Approved features: `src/test/resources/features/` (protected). Runner: `src/test/java/bdd/RunCucumberTest.java` (human-only). Step definitions: in `<base package>.bdd` (the runner's glue package), code-owned by the architect; every `@Then` method must call an assertion (`src/test/java/architecture/StepDefinitionTest.java`).
- Thresholds: `quality/thresholds.properties`. Coverage applies to all code, not only new or changed code.
- Gate wiring: `gradle/quality.gradle`. It fails the build if `build.gradle` disables or weakens a gate (disabled task, `ignoreFailures`, warnings allowed, test excludes or filters, coverage rule or classes removed). In-code Checkstyle suppressions fail too.
- Checks and their ids: `scripts/lang/checks.txt`; results come from `scripts/lang/results.py`.
- Tools: JDK 21, Python 3 with PyYAML, and Trivy (the release pinned in `.github/workflows/verify.yml`).
