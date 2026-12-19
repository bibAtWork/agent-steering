---
target: build-and-test
plugin: agent-steering
adds:
  sensors:
    - steering-verify
fragments:
  - anchor: end-of-steps
    order: 100
---

## fragment: end-of-steps

### Step (agent-steering): The harness gate

Run `./scripts/verify.sh`. Copy its per-quality-attribute summary into `build-and-test-summary.md` and its
results (`build/verify/results/`) into `test-results.md`. The gate cannot open while it fails: fix the cause,
never the check.
