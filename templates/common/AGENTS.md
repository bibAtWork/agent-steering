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

## Never, without explicit human approval
- Weaken, skip or delete a test, rule, threshold or suppression to make a build pass.
- Edit guardrail files (hooks, `scripts/`, build quality config, CI, architecture rules).
- Work around a blocked edit through the shell. Stop and ask.

## Done means
`./scripts/verify.sh` passes and you state what you changed and what you did not verify.

## Conflicts
If two sources disagree (style guide, STEERING.md, existing code, a request), ask. Do not pick one yourself.
