---
target: domain-design
plugin: agent-steering
adds:
  sensors:
    - steering-architecture
fragments:
  - anchor: end-of-steps
    order: 100
---

## fragment: end-of-steps

### Step (agent-steering): The design goes into arc42, as code

1. Draw the component diagram and any important runtime flow as Mermaid (`.mmd`) or PlantUML (`.puml`) in
   `docs/architecture/diagrams/`, and embed each new one in `docs/architecture/arc42.md` (skill
   `architecture-as-code`). Every top-level building block must appear in a diagram. Where the language
   enforces the building-block diagram (`docs/language.md`; Java: ArchUnit, Python: `tests/architecture`, read `building-blocks.puml`), that
   diagram is an architecture rule: show its change in the review brief, and the architect approves the edit.
2. Write each decision as an ADR in `docs/adr/` (`# <number>. <title>`). `components.md` and `decisions.md`
   link to the diagrams and ADRs instead of copying them.
3. Update the arc42 sections the design changes (building blocks, context, solution strategy), then run
   `python3 scripts/architecture/arc42.py generate`.
4. A change to an architecture rule (`docs/language.md`) needs the architect: describe it in the brief.
