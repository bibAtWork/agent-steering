---
name: architecture-as-code
description: Use when a change adds or moves modules, packages, layers, services, external dependencies or public interfaces.
---
# Architecture as code

Sources of truth:
- Code structure: architecture tests (location in `docs/language.md`)
- System structure: CALM files in `architecture/` (optional, add when there is more than one service)

1. Read both before designing.
2. If the change fits the rules, implement it.
3. If it does not fit, stop. Describe the rule, why it blocks you, and the options. Wait for the architect's decision.
4. After approval, record the decision in `docs/adr/`. Then change the rule: Claude Code asks the user to confirm your edit of the architecture test; Kiro blocks it, so give the user the exact change to make. Never change a rule through the shell.
5. Services or connections changed: update the CALM model and run `calm validate`.

Design principles: `docs/STEERING.md` sections 1 to 3.
