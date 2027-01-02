# Agent instructions

## Commands
- Format: `./scripts/lang/format.sh`
- Verify (must pass before you finish): `./scripts/verify.sh`

## Always
- Language rules and locations are in `docs/language.md`. Formatter and linter decide style.
- Every quality goal is a scenario that names one or more ISO/IEC 25010:2023 characteristics (`characteristics`).
- Quality attributes, their priority, scenarios and checks: `quality/attributes.yaml`. A lower priority number wins a trade-off and overrides the cohesion/coupling tiebreaker in STEERING.md.
- A deployed application offers health, structured logs, essential metrics (including one usage count per feature) and, across process boundaries, traces (STEERING.md section 8). Each runtime quality scenario names what watches it in production.
- A value an operator may need to change (limit, timeout, schedule, address, list) is a validated setting, not a constant.
- Try a change that reads or works out data against a snapshot of real data before calling it done; never query a live source from a test. Say in your summary when no snapshot exists.
- Behaviour changes are test-first (skill `bdd-tdd`). Approved feature files are the specification: never change them; propose new ones tagged `@proposed`.
- Design before code: the architecture is documented in `docs/architecture/arc42.md` (arc42) with diagrams as code (PlantUML or Mermaid) in `docs/architecture/diagrams/`. Changes to modules, layers, dependencies, interfaces or runtime flows: skill `architecture-as-code`.
- Adding or changing a quality check or threshold: skill `fitness-functions`. Harness-wide thresholds are decided; project-specific ones only the project's architect decides.
- Design principles are in `docs/STEERING.md`. Read the relevant section when designing or refactoring.

## Guardrail files
- Developer-only: hooks and `scripts/`, CI (`.github/`), agent configuration (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.kiro/`, `.aidlc-plugins/`) and the build quality wiring (`block` lines in `scripts/lang/protected.txt`). Your edits are blocked, your shell commands cannot write them (sandbox), and a change counts only in a commit the developer signed: `./scripts/verify.sh` fails on any other change, including one made by code you wrote. If one needs to change, describe the change and ask the user to make it.
- Architect-approvable: the quality catalogue and thresholds (`quality/`), architecture rules and approved feature files (`ask` and `feature` lines in `scripts/lang/protected.txt`). Record the decision in `docs/adr/` first. Claude Code then asks the user to approve your edit; Kiro blocks it, so ask the user to make it.

## Never, without explicit human approval
- Weaken, skip or delete a test, rule, threshold or suppression to make a build pass.
- Work around a blocked edit through the shell, a script or another tool. Stop and ask.
- Set `SKIP_SECURITY` or any `TRIVY_*` variable. They are human-only.
- Approve your own scenario: removing or changing the `@proposed` tag is the architect's approval. With AI-DLC, the person's approval at the stage gate that proposed it counts (the plugin's rules say how).

## Review before you finish
- New tests: for each test you added, name the failure only it would catch. Check them against the existing tests for overlap (the language's helper is named in `docs/language.md`). Merge or drop a new test that adds nothing; changing or removing an existing test needs approval.

## Done means
`./scripts/verify.sh` passes (it prints a summary per quality attribute), `docs/architecture/arc42.md` is still true (update it when the architecture changed, not for every change), and you state what you changed, which `@proposed` scenarios and `PLACEHOLDER` thresholds need the architect's decision, which in-code suppressions you added (with their reasons), and what you did not verify.

## Conflicts
If two sources disagree (style guide, STEERING.md, existing code, a request), ask. Do not pick one yourself.
