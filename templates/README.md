# Guardrail templates for Claude Code and Kiro
- `common/`: language-independent rules, skills, hooks, security checks, the quality attribute catalogue and thresholds
- `java-gradle/`: everything specific to Java; `java-gradle/example/` is the sample project used by CI (never installed)
- `../STEERING.md`: copied at install time, not duplicated here

## Install
`./templates/install.sh java-gradle /path/to/repo github-owner`

The installer refuses to overwrite any existing file and installs nothing if one exists.

Then:
1. Add `gradle/build-snippet.txt` to the build file and set `group` to your base package.
2. Replace `com.example` in `src/test/java/architecture/ArchitectureTest.java` (including the onion layer packages) and `src/test/java/bdd/RunCucumberTest.java`.
3. As the architect, adapt `quality/attributes.yaml` (attributes, priorities, scenarios) and `quality/thresholds.properties`. Harness-wide thresholds (security severities, coverage and mutation minimums) are preset; you may tighten them, not loosen them. Decide every project-specific threshold in an ADR; until then it carries a `# PLACEHOLDER` line and verify warns.
4. Install Python 3 with PyYAML, and Trivy (the release pinned in `.github/workflows/verify.yml`). Without it `verify.sh` fails; a human may set `SKIP_SECURITY=1` for a local run, CI ignores it.
5. Run `./gradlew dependencies --write-locks`, then `./scripts/verify.sh`.
6. In GitHub, require the `verify` and `codeql` checks and code owner review, and protect the default branch. The `codeql` job fails on alerts at or above `codeql.min.security.severity`.

## Steering through quality attributes
The architect steers through one file, `quality/attributes.yaml`: each quality attribute has its ISO/IEC 25010 name, a priority and scenarios (source, stimulus, artifact, environment, response, measurable response measure), each naming the fitness functions (check ids) that verify it. `scripts/verify.sh` fails if a scenario has no check or a registered check serves no scenario, runs every check, and prints a pass/fail summary per attribute, by priority.

Scenarios that describe behaviour are also written as Gherkin, tagged with their id (`@QA-R1`), and run by the BDD runner. Approved feature files are architect/product-owner owned and protected; agents may only add new files tagged `@proposed`, and CI rejects `@proposed` on the default branch.

## How the guard decides
`scripts/agent-hooks/guard.py` runs before every agent write and shell command. Paths are matched from the project root.
- `block`: hooks, `scripts/`, CI, agent configuration, build quality wiring, `.git/` and the scanner configuration files a check would read from the project root (`.trivyignore`, `trivy.yaml`, ...). Human-only in both agents.
- `ask`: the catalogue and thresholds (`quality/`), architecture rules and approved feature files (`feature` lines: new files tagged `@proposed` are allowed). Claude Code shows the human a permission prompt (`permissionDecision: "ask"`). Kiro's PreToolUse hooks can only allow or block (its PermissionRequest hook has no "ask" either), so Kiro blocks these and the human makes the edit.
- The shell check only looks at redirection targets, the operands of writing commands, and inline interpreter code. It follows `cd`; after a `cd` it cannot follow, relative writes block. Git commands that rewrite files from history (revert, cherry-pick, reset --hard, checkout/switch, merge, rebase, stash) are checked against the files git says they change; when git cannot tell in advance (`git pull`), they block. It is best effort: CI, CODEOWNERS and branch protection are the real gate.

The guard, hooks and installer are tested in this repository: `python3 -m unittest discover -s tests`. CI also installs the Java template into a fresh repository with the sample project and runs `verify.sh` (`tests/sample/run.sh`).

## Add a language
Create a folder with `scripts/lang/{format.sh,verify.sh,protected.txt,checks.txt,policy.txt}`, `quality/thresholds.properties` (tool-specific keys only; coverage and mutation minimums are common and must be honoured by your checks), `docs/language.md`, `CODEOWNERS`, a workflow and an `example/` project. `format.sh` takes the files to format (none = whole project). `protected.txt` lines are `block`, `ask` or `feature` followed by a path; a trailing `/` covers a folder. `verify.sh` must write `build/verify/results/<check id>` (`pass`, `fail <detail>` or `skipped <reason>`) for every check in `checks.txt`, including the ids used by the starter catalogue, and `build/verify/gherkin.json` with each Gherkin scenario's name, tags and status. Add the example to `tests/sample/run.sh` and `.github/workflows/ci.yml`.
