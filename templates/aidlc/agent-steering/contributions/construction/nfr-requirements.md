---
target: nfr-requirements
plugin: agent-steering
adds:
  sensors:
    - steering-quality-proposal
fragments:
  - anchor: end-of-steps
    order: 100
---

## fragment: end-of-steps

### Step (agent-steering): Non-functional requirements as quality scenarios

1. Map each requirement to an attribute in `quality/attributes.yaml` (ISO/IEC 25010) and its priority; a lower
   priority number wins a trade-off.
2. Write the new ones as quality scenarios in this stage's `quality-proposal.yaml` (format in this team's
   rules): six scenario parts, a measurable response measure whose number is a `{threshold}`, and the fitness
   function that verifies it (skill `fitness-functions`). A scenario without a check is not a requirement here.
3. Harness-wide thresholds (`scripts/quality/policy.txt`, `scripts/lang/policy.txt`) may only be tightened.
   Record each new threshold's reason in an ADR in `docs/adr/`.
4. Show the scenarios and thresholds in the review brief. After the person approves, add them as this team's
   rules say and run `python3 scripts/quality/catalogue.py check`.
