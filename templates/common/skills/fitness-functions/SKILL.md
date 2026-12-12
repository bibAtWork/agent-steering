---
name: fitness-functions
description: Use when adding, changing or investigating a fitness function, quality gate, threshold or quality attribute scenario (security, reliability, maintainability, performance).
---
# Fitness functions

Source of truth: `quality/attributes.yaml`, owned by the architect. Per quality attribute: ISO/IEC 25010 name, priority, and scenarios (source, stimulus, artifact, environment, response, measurable response measure) with the ids of the checks that verify them. Numbers live in `quality/thresholds.properties` and appear as `{key}`. Checks are registered in `scripts/checks.txt` and `scripts/lang/checks.txt`.

`./scripts/verify.sh` enforces "no quality attribute without a check, no check without a quality attribute" and prints a pass/fail summary per attribute, by priority.

Investigating a failure: the summary names the scenario and the check. Fix the code. If the check is wrong, say so and ask.

Adding a check or scenario:
1. State the scenario with a measurable response measure, and why it matters. Propose the catalogue change; the architect approves it (Claude Code asks, Kiro blocks the edit).
2. A new threshold needs an ADR in `docs/adr/` and goes into `quality/thresholds.properties`.
3. Automate it with the closest existing tool. Show that it fails on a violating example.
4. Registering and wiring the check (`scripts/`, build quality config) is human-only: give the user the change. Fast checks run in `verify.sh`; slow ones (load, chaos) run in the pipeline and are registered as `ci`.
