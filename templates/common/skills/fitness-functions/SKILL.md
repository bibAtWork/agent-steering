---
name: fitness-functions
description: Use when adding, changing or investigating a fitness function, quality gate, threshold or quality attribute scenario (security, reliability, maintainability, performance).
---
# Fitness functions

Source of truth: `quality/attributes.yaml`, owned by the architect. Per quality attribute: ISO/IEC 25010 name, priority, and scenarios (source, stimulus, artifact, environment, response, measurable response measure) with the ids of the checks that verify them. Numbers live in `quality/thresholds.properties` and appear as `{key}`. Checks are registered in `scripts/checks.txt` and `scripts/lang/checks.txt`.

`./scripts/verify.sh` enforces "no quality attribute without a check, no check without a quality attribute" and prints a pass/fail summary per attribute, by priority.

## Who decides a threshold
- **Harness-wide (project-independent), already decided:** security severities (Trivy must include `CRITICAL,HIGH`; SpotBugs confidence `MEDIUM`, or `LOW`; Opengrep severity `WARNING` or `INFO`), line coverage of all code at least `0.70`, mutation score at least `70`. The limits are in `scripts/quality/policy.txt` and `scripts/lang/policy.txt` (human-only); verify fails if `quality/thresholds.properties` loosens one. A project may tighten them. Do not ask the user about these values, and never propose loosening them.
- **Project-specific: the project must decide.** Every other number: runtime measures in quality attribute scenarios (latency, timeouts, retry limits, availability, ...), raising a harness-wide value, and the rank of functional suitability (default 4, after security, reliability, maintainability). Only the project's architect decides these, recorded in an ADR in `docs/adr/`. You may propose a value with your reasoning; never pick one yourself.
- **Not decided yet:** put a `# PLACEHOLDER` line directly above the key. Verify then passes with a warning per placeholder. List every placeholder in your final summary. The architect removes the line after the ADR. Harness-wide keys cannot be placeholders.

## Writing a quality attribute scenario
Most scenarios the architect steers the product with describe runtime behaviour, not the development process.
1. `characteristics`: the one or more ISO/IEC 25010:2023 characteristics the goal addresses, each as `Characteristic` or `Characteristic / Sub-characteristic`.
2. Six parts (SEI): source (who or what), stimulus (what happens), artifact (which part), environment (when: normal operation, overload, failure, development), response (what the system does), response measure (how much, how fast, how often).
3. Every number goes into `quality/thresholds.properties` and appears in the measure as `{key}`. A literal `0` is allowed for zero tolerance. Hard-coded numbers fail verify.
4. Runtime behaviour: set `gherkin: true`, list `FF-FUN-ACCEPTANCE`, and write a Gherkin scenario tagged with the id (`@QA-R2`) whose `Then` step states the threshold's value (or, in a Scenario Outline, a `Then` placeholder whose Examples state it). Verify fails if the catalogue and the feature disagree. Inject faults with fakes at the seams; every `Then` step must assert.
5. Process or structure: name the check that verifies it; the check must use the threshold (`uses=` in the registry).

In production: a runtime scenario (`gherkin: true`) names the metrics that watch it (`monitored_by`) or says why none do (`not_monitored`). The application emits them, an acceptance step or test asserts that it does, and `python3 scripts/quality/signals.py <metrics address>` checks the deployed application. Alerting on the response measure belongs to the deployment.

Trade-offs: when reaching a goal costs another quality (speed for safety, simplicity for performance), record it in the scenario as `tradeoffs: [{favours, over, because}]`, and say so to the architect. Priorities decide which side wins by default.

Example (catalogue, threshold, feature):
```yaml
- id: QA-R2
  title: Payment provider times out
  characteristics: [Reliability / Fault tolerance]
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
2. A new threshold is project-specific (see "Who decides a threshold"): it needs an ADR in `docs/adr/` and goes into `quality/thresholds.properties`, marked `# PLACEHOLDER` until the architect has decided it.
3. Automate it with the closest existing tool. Show that it fails on a violating example.
4. Registering and wiring the check (`scripts/`, build quality config) is human-only: give the user the change. Fast checks run in `verify.sh`; slow ones (load, chaos) run in the pipeline and are registered as `ci`.
