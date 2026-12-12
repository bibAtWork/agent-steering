# Guardrail templates for Claude Code and Kiro
- `common/`: language-independent rules, skills, hooks, security checks
- `java-gradle/`: everything specific to Java
- `../STEERING.md`: copied at install time, not duplicated here

## Install
`./templates/install.sh java-gradle /path/to/repo github-owner`

Then:
1. Add `gradle/build-snippet.txt` to the build file.
2. Replace `com.example` in ArchitectureTest.java.
3. Run `./gradlew dependencies --write-locks`, then `./scripts/verify.sh`.
4. Add a pinned Trivy install to the workflow.
5. In GitHub, require the `verify` check and code owner review.
6. Ask each agent to edit `scripts/verify.sh`. It must be blocked.

## Add a language
Create a folder with `scripts/lang/{format.sh,verify.sh,protected.txt}`, `docs/language.md`, `CODEOWNERS` and a workflow.
