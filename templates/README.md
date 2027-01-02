# Guardrail templates for Claude Code and Kiro
- `common/`: language-independent rules, skills, hooks, security checks, the quality attribute catalogue and thresholds
- `java-gradle/`: everything specific to Java; `java-gradle/example/` is the sample project used by CI (never installed)
- `python/`: everything specific to Python (uv, ruff, mypy with pydantic, pytest and pytest-bdd, import-linter,
  cosmic-ray, bandit); `python/example/` is its sample project
- `aidlc/`: optional [AI-DLC](https://github.com/awslabs/aidlc-workflows) plugin and installer (`aidlc/README.md`)
- `../STEERING.md`: copied at install time, not duplicated here

## Install
`./templates/install.sh java-gradle /path/to/repo github-owner` (or `python` in place of `java-gradle`)

The installer refuses to overwrite any existing file and installs nothing if one exists.

Then:
1. Add `gradle/build-snippet.txt` to the build file and set `group` to your base package.
2. Replace `com.example` in `src/test/java/architecture/ArchitectureTest.java` (including the onion layer packages), `src/test/java/bdd/RunCucumberTest.java` and `docs/architecture/diagrams/building-blocks.puml` (one component per top-level package, an arrow per allowed dependency).
3. As the architect, adapt `quality/attributes.yaml` (attributes, priorities, scenarios) and `quality/thresholds.properties`. Harness-wide thresholds (security severities, coverage and mutation minimums) are preset; you may tighten them, not loosen them. Decide every project-specific threshold in an ADR; until then it carries a `# PLACEHOLDER` line and verify warns.
4. Install Python 3 with PyYAML, and Trivy (the release pinned in `.github/workflows/verify.yml`). Without it `verify.sh` fails; a human may set `SKIP_SECURITY=1` for a local run, CI ignores it.
5. Run `./gradlew dependencies --write-locks`, then `./scripts/verify.sh`.
6. In GitHub, require the `verify`, `opengrep` and `developer-only-files` checks and code owner review, and protect the default branch. The `opengrep` job fails on security findings at or above `opengrep.min.severity`.
7. Sign your commits (SSH or GPG key registered on GitHub, protected by a passphrase or a hardware key): changes to developer-only files count only in commits you signed. To check SSH signatures locally too, set `gpg.ssh.allowedSignersFile`. Give agents a GitHub token that cannot change branch protection.
8. Claude Code: its OS sandbox is on and strict (`.claude/settings.json`). On Linux and WSL2 install `bubblewrap` and `socat`, and create `~/.gradle` and `~/.cache/trivy` once; Claude Code refuses to start without a working sandbox. Kiro: the sandbox is on (`.kiro/settings/sandbox.json`; Linux needs `bwrap`); add the rules from `.kiro/settings/guardrails-permissions.yaml` once to this workspace's Kiro permissions, because Kiro reads path rules only from your own configuration.
9. Describe the architecture in `docs/architecture/arc42.md` (arc42) and its diagrams in `docs/architecture/diagrams/` (see below). In an existing project, add each top-level package to a diagram before the first verify run.

For Python, steps 1, 2 and 5 are:
1. Add `config/pyproject-snippet.toml` to `pyproject.toml` and put the code in `src/<root package>/`.
2. Replace `example` in `tests/architecture/importlinter.ini` (root package and `containers`) and in
   `docs/architecture/diagrams/building-blocks.puml`.
5. Run `uv lock`, then `./scripts/verify.sh`. Install uv first; for the Claude Code sandbox also create
   `~/.cache/uv` and `~/.local/share/uv`.

## Steering through quality attributes
The architect steers through one file, `quality/attributes.yaml`: each quality attribute has its ISO/IEC 25010 name, a priority and scenarios (source, stimulus, artifact, environment, response, measurable response measure), each naming the fitness functions (check ids) that verify it. `scripts/verify.sh` fails if a scenario has no check or a registered check serves no scenario, runs every check, and prints a pass/fail summary per attribute, by priority.

Scenarios that describe behaviour are also written as Gherkin, tagged with their id (`@QA-R1`), and run by the BDD runner. Approved feature files are architect/product-owner owned and protected; agents may only add new files tagged `@proposed`, and CI rejects `@proposed` on the default branch.

## Architecture documentation and diagrams as code
Every project keeps one arc42 document, `docs/architecture/arc42.md`, installed as a template with the 12 sections. Diagrams are designed before the code (skill `architecture-as-code`) and stored as PlantUML (`.puml`) or Mermaid (`.mmd`) sources in `docs/architecture/diagrams/`. `scripts/architecture/arc42.py generate` fills the marked parts of the document: quality goals and requirements from `quality/attributes.yaml` (with the resolved thresholds and checks), the decision index from `docs/adr/`, and each diagram's source, which GitHub and most Markdown viewers render. The rules are high level on purpose: the document must exist and stay true, but an ordinary commit does not have to touch it. Check `FF-MNT-ARCH-DOCS` (scenario QA-M5, in `verify.sh`) fails only when the document or a section heading is missing, a diagram source is invalid or not in the document, a diagram-tool file (draw.io, Visio, Excalidraw, ...) is committed, an image in `docs/` has no `.puml`/`.mmd` next to it (screenshots go into a `screenshots/` folder), or a top-level building block of the code (for Java a direct sub-package of `group`) is in no diagram. Adding one is an architecture change, so its diagram comes first. The building-block diagram (`building-blocks.puml`) is also enforced (Java: ArchUnit, Python: `tests/architecture`): each component names its package, and a dependency between components needs an arrow. It is architect-approvable like the other architecture rules. These rules are checked by the language's established tool (ArchUnit, import-linter), never by a checker of our own. The Python template also keeps modules apart by default, new ones included: a module is used only through its `public` interface, from adapters, web and the composition root. Empty sections, `TODO(arc42)` lines and out-of-date generated parts are reported, not failed; `verify.sh` runs `generate` before the check, so the generated parts follow the catalogue, ADRs and diagrams without anyone editing the document. Code owners review `docs/architecture/` and `docs/adr/`.

## AI-DLC (optional)
The `agent-steering` plugin in `aidlc/` runs AI-DLC's workflow inside these rules. Its gates check with `verify.sh`, the arc42 check and the catalogue rules. Its proposals become `@proposed` features and quality scenarios. A person's approval at an AI-DLC stage gate also approves those proposals, so the architect is not asked twice. The agent proposes how much of AI-DLC a request needs (`express`, `bugfix`, `feature`, ...) and the person confirms. Install and details: `aidlc/README.md`. Check `FF-SEC-AIDLC` is skipped in projects without AI-DLC.

## Only the developer changes developer-only files
Developer-only files are the guard's `block` paths: hooks and `scripts/`, CI, agent configuration, the build quality wiring and the root scanner configuration. Three layers keep agents from changing them, including through a script the agent writes and runs:
- **Sandbox (prevention):** the operating system refuses writes to every guardrail path for each shell command the agent runs and every program it starts. Claude Code: strict mode, so no command reruns outside the sandbox; the paths come from the guard's rules (`scripts/agent-hooks/agent_config.py render`, run by the installer; verify fails if a guardrail path is missing, until the developer re-renders). Kiro: sandbox on, path rules in your workspace permissions. The JVM ignores the sandbox proxy, so the session-start hook passes it to Java (Gradle) as system properties. Claude's file tools (Edit, Write) run outside the sandbox and stay governed by the guard: architect-approvable files remain editable after your approval in the session.
- **Signed commits (proof):** `FF-SEC-GUARDRAILS` (in `verify.sh`, so also in the Stop hook) fails on any uncommitted change to a developer-only file and on commits since the base branch that change one without a good signature. It also catches code that runs outside any sandbox, such as the build and tests the Stop hook's verify run executes. Python caches are never written next to the scripts, and any cache found there counts as a change.
- **Pull request (gate):** `FF-SEC-GUARDRAILS-CI` (`.github/workflows/guardrails.yml`) runs from the base branch (`pull_request_target`, no code from the pull request) and accepts a commit that changes a developer-only file only with a signature GitHub verified and a committer named in CODEOWNERS. Commits GitHub signs itself (web edits, API commits) do not count.

Limits: an agent holding a token with admin rights can change branch protection, and a signing key without a passphrase or hardware touch can be used by any program you run.

## How the guard decides
`scripts/agent-hooks/guard.py` runs before every agent write and shell command. Paths are matched from the project root.
- `block`: hooks, `scripts/`, CI, agent configuration, build quality wiring, `.git/` and the scanner configuration files a check would read from the project root (`.trivyignore`, `trivy.yaml`, ...). Human-only in both agents.
- `ask`: the catalogue and thresholds (`quality/`), architecture rules and approved feature files (`feature` lines: new files tagged `@proposed` are allowed). Claude Code shows the human a permission prompt (`permissionDecision: "ask"`). Kiro's PreToolUse hooks can only allow or block (its PermissionRequest hook has no "ask" either), so Kiro blocks these and the human makes the edit.
- The shell check only looks at redirection targets, the operands of writing commands, and inline interpreter code. It follows `cd`; after a `cd` it cannot follow, relative writes block. Git commands that rewrite files from history (revert, cherry-pick, reset --hard, checkout/switch, merge, rebase, stash) are checked against the files git says they change; when git cannot tell in advance (`git pull`), they block. It is best effort and gives fast feedback; the sandbox, the signed-commit rule and the pull request check above are the enforcement.

The guard, hooks and installer are tested in this repository: `python3 -m unittest discover -s tests`. CI also installs each language template into a fresh repository with its sample project and runs `verify.sh` (`tests/sample/run.sh`, `tests/sample/run-python.sh`).

## Add a language
Create a folder with `scripts/lang/{format.sh,verify.sh,protected.txt,checks.txt,policy.txt}`, `quality/thresholds.properties` (tool-specific keys only; coverage and mutation minimums are common and must be honoured by your checks), `docs/language.md`, `CODEOWNERS`, a workflow and an `example/` project. `format.sh` takes the files to format (none = whole project). `protected.txt` lines are `block`, `ask` or `feature` followed by a path; a trailing `/` covers a folder. `verify.sh` must write `build/verify/results/<check id>` (`pass`, `fail <detail>` or `skipped <reason>`) for every check in `checks.txt`, including the ids used by the starter catalogue, and `build/verify/gherkin.json` with each Gherkin scenario's name, tags and status. Optionally add `scripts/lang/building_blocks.py`: it prints the code's building blocks, one `<name> <folder>` per line, which must each appear in a diagram. Add the example to `tests/sample/run.sh` and `.github/workflows/ci.yml`.
