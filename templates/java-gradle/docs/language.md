# Java (Gradle)
- Style: Google Java Style Guide, enforced by google-java-format (Spotless) and Checkstyle.
- Tests: JUnit 5 (Jupiter) on the JUnit Platform. Architecture tests: `src/test/java/architecture/` (ArchUnit).
- Thresholds: `quality/thresholds.properties`. Coverage applies to all code, not only new or changed code.
- Gate wiring: `gradle/quality.gradle`. It fails the build if `build.gradle` disables or weakens a gate (disabled task, `ignoreFailures`, warnings allowed, test excludes or filters, coverage rule or classes removed).
- Security: `scripts/security.sh` needs Trivy. Install the release pinned in `.github/workflows/verify.yml`.
