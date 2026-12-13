# Agent instructions

## Commands
- Format: `./scripts/lang/format.sh`
- Verify (must pass before you finish): `./scripts/verify.sh`

## Always
- Language rules and locations are in `docs/language.md`. Formatter and linter decide style.
- Behaviour changes are test-first (skill `bdd-tdd`).
- Changes to modules, layers, dependencies or interfaces: skill `architecture-as-code`.
- Adding or changing a quality check or threshold: skill `fitness-functions`.
- Priority of quality attributes: security, then reliability, then maintainability. This order overrides the cohesion/coupling tiebreaker in STEERING.md.
- Design principles are in `docs/STEERING.md`. Read the relevant section when designing or refactoring.

## Guardrail files
- Human-only: hooks and `scripts/`, CI (`.github/`), agent configuration (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.kiro/`) and the build quality wiring (`block` lines in `scripts/lang/protected.txt`). Your edits to them are blocked. If one needs to change, describe the change and ask the user to make it.
- Architect-approvable: architecture rules and thresholds (`quality/`, and the `ask` lines in `scripts/lang/protected.txt`). Record the decision in `docs/adr/` first. Claude Code then asks the user to approve your edit; Kiro blocks it, so ask the user to make it.

## Never, without explicit human approval
- Weaken, skip or delete a test, rule, threshold or suppression to make a build pass.
- Work around a blocked edit through the shell, a script or another tool. Stop and ask.
- Set `SKIP_SECURITY`. It is a human-only opt-out.

## Done means
`./scripts/verify.sh` passes and you state what you changed and what you did not verify.

## Conflicts
If two sources disagree (style guide, STEERING.md, existing code, a request), ask. Do not pick one yourself.
