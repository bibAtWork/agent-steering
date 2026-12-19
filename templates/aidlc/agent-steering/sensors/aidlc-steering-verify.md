---
id: steering-verify
kind: deterministic
command: bun {{HARNESS_DIR}}/tools/aidlc-sensor-steering-verify.ts
default_severity: blocking
description: The harness gate ./scripts/verify.sh passes (agent-steering plugin, blocking)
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
timeout_seconds: 3600
---

# steering-verify sensor (agent-steering)

BLOCKING at the gate. Runs `./scripts/verify.sh` once per state of the working tree (a gate fires a sensor once per deliverable, so the verdict is reused while nothing changed). Fails with the failing checks.

The worker relays `python3 scripts/agent-hooks/aidlc_sensor.py verify`, the harness's own check, which prints
the verdict line. A sensor that cannot decide (no Python, no verdict) fails; it never passes.
