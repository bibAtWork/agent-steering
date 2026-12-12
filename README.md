# dev/ — Developer Agent Steering

This folder holds a steering document — [`STEERING.md`](STEERING.md) —
that AI coding agents (Claude Code, Cursor, Copilot workspace agents,
etc.) read before writing or reviewing code in this repository. It
encodes a specific, opinionated design philosophy from established
software engineering literature, rather than leaving an agent to infer
"good practice" from whatever happens to be in its training data.

`STEERING.md` is written to be read and followed by an agent on its own —
it doesn't refer back to this file. This README is for the humans
maintaining this repo: why it exists, what's in it, and how to wire it
into an agent's workflow.

## Why this exists

Coding agents left to their own judgment tend to produce code that's
individually reasonable but architecturally inconsistent — one file uses
a service-layer pattern, the next inlines business logic into a
controller, a third reaches for a design pattern that wasn't needed. This
steering document exists to give agents a single, consistent design
philosophy to work from across a whole codebase, so output doesn't depend
on which conversation produced which file.

## The central idea

Everything in `STEERING.md` serves one goal: **high cohesion inside
modules, low coupling between them**, achieved mainly by keeping each
piece of code responsible for exactly one thing (the Single
Responsibility Principle). Design patterns, refactoring technique, domain
modeling, and testing practice are all framed as tools in service of that
one goal rather than as independent checklists — so when an agent has to
choose between two reasonable-sounding approaches, there's a tiebreaker.

## What's inside

`STEERING.md` distills ten bodies of guidance into one set of numbered
sections an agent applies together:

- **SOLID** (Robert C. Martin) — with SRP treated as the anchor and the
  other four principles framed as its consequences; includes API
  stability/versioning and an explicit YAGNI principle
- **Domain-Driven Design** (Eric Evans, Vaughn Vernon) — ubiquitous
  language and bounded contexts always; the heavier tactical patterns
  (Aggregates, Repositories, Domain Events) only where a subdomain is
  complex enough to earn them
- **Clean Code** (Robert C. Martin) — naming, function size, error
  handling
- **Security by design** (OWASP-aligned) — input validation, secrets
  handling, least privilege, fail-closed defaults — treated as a standing
  concern, not a separate review pass
- **Design Patterns** (the "Gang of Four") — applied only to problems
  that are actually present, never speculatively
- **Refactoring** (Martin Fowler) — code smells and safe, incremental
  restructuring, plus Michael Feathers' approach to safely refactoring
  legacy/undertested code
- **The Pragmatic Programmer** (David Thomas, Andrew Hunt) — DRY,
  orthogonality, automation, contracts, and observability practices
- **TDD and BDD** (Kent Beck; Dan North) — scoped to application code
  with business logic, not to infrastructure-as-code
- **Infrastructure/IaC** — a separate, deliberately narrower section for
  Terraform/CloudFormation/Kubernetes/pipeline work: only SRP-driven
  cohesion/coupling, DRY, and security carry over from the rest of the
  document, plus a rule requiring centralized configuration (a single
  JSON file as the default) instead of values scattered or hardcoded
  across modules

Full citations are listed at the bottom of `STEERING.md`.

## A note on conflicts

These sources don't always agree with each other, and rather than leave
that ambiguous for an agent to resolve inconsistently, a few explicit
calls were made when this document was assembled:

- Test doubles: fakes at internal seams, mocks only at true I/O
  boundaries — not full classicist, not full mockist.
- Tests are allowed to duplicate setup for readability, even where that
  breaks strict DRY.
- GoF's Singleton pattern is left out entirely in favor of dependency
  injection.
- Domain logic lives on rich Entities/Value Objects, not in thin
  "anemic" data classes with separate service-layer logic.
- DDD's tactical patterns are gated to core/complex subdomains — simple
  CRUD subdomains don't need the full toolkit.

If you disagree with any of these calls, they're worth revisiting
directly in `STEERING.md` rather than working around them per-project.

## Using this with an agent

Point your agent's instructions (a `CLAUDE.md`, `.cursorrules`, repo-level
system prompt, or equivalent) at `dev/STEERING.md`, or paste its contents
directly into the agent's context for a session. The document is fully
self-contained — an agent doesn't need anything else from this repo to
apply it.

## Scope

`STEERING.md`'s full design sections (SRP, SOLID, DDD, Clean Code,
security, patterns, refactoring, Pragmatic Programmer practices) and its
testing section (TDD/BDD) apply to software-development projects —
application, service, and library code. They explicitly do not apply in
full to infrastructure-as-code or platform/ops repositories, which get
their own, much narrower section instead: only single-responsibility-
driven cohesion/coupling, DRY, and security carry over, plus a
requirement to centralize configuration in one file rather than scatter
it across modules. See the scope note and infrastructure/IaC section
inside `STEERING.md` for the full reasoning.

## Guardrail templates

Hooks, skills and checks for Claude Code and Kiro that build on `STEERING.md`: see [`templates/README.md`](templates/README.md).
