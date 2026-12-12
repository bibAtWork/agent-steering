---
name: fitness-functions
description: Use when adding, changing or investigating a fitness function, quality gate or threshold (maintainability, reliability, security, performance).
---
# Fitness functions

| Attribute | Check | Where | Runs |
|---|---|---|---|
| Maintainability | cycles, layers | architecture tests | verify |
| Maintainability | coverage of all code | see `docs/language.md` | verify |
| Security | secrets, CVEs, misconfigurations | `scripts/security.sh` (Trivy, fails if missing) | verify, CI |
| Reliability | error rate, p95 under load | Gatling assertions | pipeline, test environment |
| Reliability | recovery after instance loss | Chaos Mesh or AWS FIS | scheduled |

Thresholds live only in `quality/thresholds.properties` (architect-owned).

To add one:
1. State it as one sentence with a measurable threshold, and why it matters.
2. Get the threshold approved and recorded in `docs/adr/`. Put the number in `quality/thresholds.properties`; Claude Code asks the user to approve that edit, Kiro blocks it.
3. Automate it with the closest existing tool. Show that it fails on a violating example.
4. Fast checks belong in `scripts/verify.sh`, slow ones in the pipeline. Both are human-only files: give the user the change.

A failing check means fix the code. If the check is wrong, say so and ask.
Other attributes (compatibility, accessibility, portability, operability): add only when the project needs them.
