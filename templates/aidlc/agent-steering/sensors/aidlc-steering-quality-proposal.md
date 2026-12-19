---
id: steering-quality-proposal
kind: deterministic
command: bun {{HARNESS_DIR}}/tools/aidlc-sensor-steering-quality-proposal.ts
default_severity: blocking
description: The stage's quality-proposal.yaml fits the quality catalogue (agent-steering plugin, blocking)
category: harness-gate
fire_on: gate
matches: "**/intents/**"
input_schema:
  output_path: string
  stage_slug: string
output_schema:
  pass: boolean
  findings: array
  findings_count: integer
timeout_seconds: 120
---

# steering-quality-proposal sensor (agent-steering)

BLOCKING at the gate. Merges each `quality-proposal.yaml` of the stage into `quality/attributes.yaml` and `quality/thresholds.properties` in memory and applies the catalogue rules: complete and measurable scenarios, registered fitness functions, thresholds within the harness policy.

The worker relays `python3 scripts/agent-hooks/aidlc_sensor.py quality-proposal`, the harness's own check, which prints
the verdict line. A sensor that cannot decide (no Python, no verdict) fails; it never passes.
