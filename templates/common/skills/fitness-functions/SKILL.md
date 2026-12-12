---
name: fitness-functions
description: Use when adding, changing or investigating a fitness function, quality gate or threshold (maintainability, reliability, security, performance).
---
# Fitness functions

| Attribute | Check | Where | Runs |
|---|---|---|---|
| Maintainability | cycles, layers | architecture tests | verify |
| Maintainability | coverage of all code | see `docs/language.md` | verify |
| Security | secrets, CVEs, misconfigurations | `scripts/security.sh` (Trivy) | verify, CI |
| Reliability | error rate, p95 under load | Gatling assertions | pipeline, test environment |
| Reliability | recovery after instance loss | Chaos Mesh or AWS FIS | scheduled |

To add one:
1. State it as one sentence with a measurable threshold, and why it matters.
2. Get the threshold approved.
3. Automate it with the closest existing tool. Show that it fails on a violating example.
4. Put fast checks in `scripts/verify.sh`, slow ones in the pipeline.

A failing check means fix the code. If the check is wrong, say so and ask.
Other attributes (compatibility, accessibility, portability, operability): add only when the project needs them.
