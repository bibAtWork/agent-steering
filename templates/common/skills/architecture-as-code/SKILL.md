---
name: architecture-as-code
description: Use in the design step of a change, before the code, and whenever a change adds or moves modules, packages, layers, services, external dependencies, public interfaces or runtime flows.
---
# Architecture as code

Sources of truth:
- Architecture documentation: `docs/architecture/arc42.md` (arc42, 12 sections) and its diagrams in `docs/architecture/diagrams/`
- Code structure: architecture tests (location in `docs/language.md`)
- System structure: CALM files in `architecture/` (optional, add when there is more than one service)
- Decisions: ADRs in `docs/adr/`

Diagrams are code: PlantUML (`.puml`) or Mermaid (`.mmd`) only. Never draw.io, Visio, Excalidraw or an image without its source. A rendered image in `docs/` needs its `.puml`/`.mmd` next to it.
Where the language enforces the building-block diagram (`docs/language.md`; Java: ArchUnit, Python: `tests/architecture`), that diagram is an architecture rule: propose the change, and the architect approves it as in steps 5 and 6.

1. Read the sources before designing.
2. Design step, before any code: create or update the diagrams for the change (context, building blocks, a sequence diagram per important runtime scenario). Every top-level package of the code must appear in a diagram. Embed a new diagram in the matching arc42 section with `<!-- arc42:diagram diagrams/<file> -->` followed by `<!-- arc42:end -->`, and update the section's text.
3. Run `python3 scripts/architecture/arc42.py generate`, then `python3 scripts/architecture/arc42.py check` (`./scripts/verify.sh` does both). Never edit the parts between `arc42:` markers by hand. Keep the document high level: update it when the architecture changes (building blocks, external systems, important runtime flows, decisions), not for every change.
4. If the change fits the rules, implement it.
5. If it does not fit, stop. Describe the rule, why it blocks you, and the options. Wait for the architect's decision.
6. After approval, record the decision in `docs/adr/` (title line `# <number>. <title>`) and run `generate` again. Then change the rule: Claude Code asks the user to confirm your edit of the architecture test; Kiro blocks it, so give the user the exact change to make. Never change a rule through the shell.
7. Services or connections changed: update the CALM model and run `calm validate`.

Design principles: `docs/STEERING.md` sections 1 to 3.
