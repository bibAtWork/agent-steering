---
target: code-generation
plugin: agent-steering
fragments:
  - anchor: end-of-steps
    order: 100
---

## fragment: end-of-steps

### Step (agent-steering): Build it the harness way

- Test-first with skill `bdd-tdd`: automate the approved scenario, then Red, Green, Refactor. Never edit an
  approved feature; a gap becomes a new `@proposed` one.
- A new top-level package or port is a design change: update the diagrams first (skill `architecture-as-code`).
- Format with `./scripts/lang/format.sh`. The unit is done when `./scripts/verify.sh` passes.
