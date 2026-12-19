---
id: steering-architecture
kind: deterministic
command: bun {{HARNESS_DIR}}/tools/aidlc-sensor-steering-architecture.ts
default_severity: blocking
description: The arc42 document and its diagrams as code are complete (agent-steering plugin, blocking)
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

# steering-architecture sensor (agent-steering)

BLOCKING at the gate. Runs `python3 scripts/architecture/arc42.py check`: a missing section, a diagram that is not PlantUML or Mermaid code, or a top-level building block in no diagram fails the gate.

The worker relays `python3 scripts/agent-hooks/aidlc_sensor.py architecture`, the harness's own check, which prints
the verdict line. A sensor that cannot decide (no Python, no verdict) fails; it never passes.
