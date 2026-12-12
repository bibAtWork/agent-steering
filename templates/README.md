# Guardrail templates for Claude Code and Kiro
- `common/`: language-independent rules, skills, hooks, security checks, thresholds
- `java-gradle/`: everything specific to Java; `java-gradle/example/` is the sample project used by CI (never installed)
- `../STEERING.md`: copied at install time, not duplicated here

## Install
`./templates/install.sh java-gradle /path/to/repo github-owner`

The installer refuses to overwrite any existing file and installs nothing if one exists.

Then:
1. Add `gradle/build-snippet.txt` to the build file and set `group` to your base package.
2. Replace `com.example` in `src/test/java/architecture/ArchitectureTest.java`.
3. Install Trivy (the release pinned in `.github/workflows/verify.yml`). Without it `verify.sh` fails; a human may set `SKIP_SECURITY=1` for a local run, CI ignores it.
4. Run `./gradlew dependencies --write-locks`, then `./scripts/verify.sh`.
5. In GitHub, require the `verify` check and code owner review, and protect the default branch.

## How the guard decides
`scripts/agent-hooks/guard.py` runs before every agent write and shell command. Paths are matched from the project root.
- `block`: hooks, `scripts/`, CI, agent configuration and build quality wiring. Human-only in both agents.
- `ask`: architecture rules and thresholds (`quality/`). Claude Code shows the human a permission prompt (`permissionDecision: "ask"`). Kiro's PreToolUse hooks can only allow or block (its PermissionRequest hook has no "ask" either), so Kiro blocks these and the human makes the edit.
- The shell check only looks at redirection targets, the operands of writing commands, and inline interpreter code. It is best effort: CI, CODEOWNERS and branch protection are the real gate.

The guard, hooks and installer are tested in this repository: `python3 -m unittest discover -s tests`. CI also installs the Java template into a fresh repository with the sample project and runs `verify.sh` (`tests/sample/run.sh`).

## Add a language
Create a folder with `scripts/lang/{format.sh,verify.sh,protected.txt}`, `quality/thresholds.properties`, `docs/language.md`, `CODEOWNERS`, a workflow and an `example/` project. `format.sh` takes the files to format (none = whole project). `protected.txt` lines are `block <path>` or `ask <path>`; a trailing `/` covers a folder. Add the example to `tests/sample/run.sh` and `.github/workflows/ci.yml`.
