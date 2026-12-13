---
name: fitness-functions
description: Use when adding, changing or investigating a fitness function, quality gate, threshold or quality attribute scenario (security, reliability, maintainability, performance).
---
# Fitness functions

Source of truth: `quality/attributes.yaml`, owned by the architect. Per quality attribute: ISO/IEC 25010 name, priority, and scenarios (source, stimulus, artifact, environment, response, measurable response measure) with the ids of the checks that verify them. Numbers live in `quality/thresholds.properties` and appear as `{key}`. Checks are registered in `scripts/checks.txt` and `scripts/lang/checks.txt`.

`./scripts/verify.sh` enforces "no quality attribute without a check, no check without a quality attribute" and prints a pass/fail summary per attribute, by priority.

## Writing a quality attribute scenario
Most scenarios the architect steers the product with describe runtime behaviour, not the development process.
1. Six parts (SEI): source (who or what), stimulus (what happens), artifact (which part), environment (when: normal operation, overload, failure, development), response (what the system does), response measure (how much, how fast, how often).
2. Every number goes into `quality/thresholds.properties` and appears in the measure as `{key}`. A literal `0` is allowed for zero tolerance. Hard-coded numbers fail verify.
3. Runtime behaviour: set `gherkin: true`, list `FF-FUN-ACCEPTANCE`, and write a Gherkin scenario tagged with the id (`@QA-R2`) that states the threshold's value. Verify fails if the catalogue and the feature disagree. Inject faults with fakes at the seams; every `Then` step must assert.
4. Process or structure: name the check that verifies it; the check must use the threshold (`uses=` in the registry).

Example (catalogue, threshold, feature):
```yaml
- id: QA-R2
  title: Payment provider times out
  source: payment provider
  stimulus: does not respond
  artifact: order placement
  environment: normal operation
  response: the order is accepted as payment pending
  response_measure: within {payment.pending.max.seconds} s
  gherkin: true
  fitness_functions: [FF-FUN-ACCEPTANCE]
```
`payment.pending.max.seconds=2`, and in the feature: `Then the order is "payment pending" within 2 s`.

Investigating a failure: the summary names the scenario and the check. Fix the code. If the check is wrong, say so and ask.

Adding a check or scenario:
1. State the scenario with a measurable response measure, and why it matters. Propose the catalogue change; the architect approves it (Claude Code asks, Kiro blocks the edit).
2. A new threshold needs an ADR in `docs/adr/` and goes into `quality/thresholds.properties`.
3. Automate it with the closest existing tool. Show that it fails on a violating example.
4. Registering and wiring the check (`scripts/`, build quality config) is human-only: give the user the change. Fast checks run in `verify.sh`; slow ones (load, chaos) run in the pipeline and are registered as `ci`.
