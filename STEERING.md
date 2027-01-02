# Developer Agent Steering

Steering for AI coding agents working on **software development projects**
(application/service/library code with business logic — see the scope
note near the end for how this differs from infrastructure-as-code work).

## Core principle

> **High cohesion, low coupling — achieved primarily through the Single
> Responsibility Principle (SRP), at every scale from a function up to a
> bounded context.**

Every rule below is either a direct expression of this principle or a
tool for restoring it once it's been violated. When two guidelines in
this document seem to pull in different directions, resolve the conflict
in favor of whichever choice increases cohesion within a module (or
context) and decreases coupling between modules (or contexts).

**A note on multiple languages.** In a polyglot repository, idiomatic
style in the language actually being written takes precedence over a
literal transliteration of any pattern below — e.g., don't force
Java-style explicit interfaces into idiomatic Python, or class-based
Strategy objects into a language with first-class functions. Apply the
underlying principle (cohesion, coupling, SRP, DRY, etc.), not the
syntactic shape a pattern happens to take in the language it originated
in.

---

## 1. Single Responsibility as the primary design lens

**Definition:** a module (function, class, service) should have one, and
only one, reason to change — mapping to a single actor or stakeholder
concern, not a single method or line.

- Before creating or extending a module, state its responsibility in one
  sentence with no "and." If "and" is unavoidable, split it.
- When adding logic to an existing module, ask whether it shares the same
  reason-to-change as everything already there, or represents a different
  concern (business rule vs. persistence vs. formatting vs. transport vs.
  validation vs. orchestration). If different, extract a new module.
- Watch for `Manager`/`Helper`/`Util`/`Processor` names — they often hide
  a responsibility that hasn't actually been identified or narrowed.
- A module that touches many unrelated subsystems, or draws reviewers
  from multiple unrelated teams, is a structural signal of an SRP
  violation before it's a signal of anything else.

**Self-check questions:**

- *Cohesion:* do all members of this module get used together, by the
  same callers, for the same reason? If a subset of methods/fields serves
  only a subset of callers, split along that seam.
- *Coupling:* if I change this module's internals without changing its
  public contract, does anything else need to change? If yes, the
  interface isn't narrow enough.

### YAGNI — don't build for a future that hasn't arrived

*You Aren't Gonna Need It* (from Extreme Programming, and closely tied to
Beck's TDD in §9). Don't add configurability, abstraction, or generality
that isn't needed by a concrete, currently known requirement. This
discipline recurs throughout the rest of this document under different
names — §4's "no speculative generality," §6's "never introduce a
[design] pattern speculatively," §3's gating of DDD's tactical patterns to
subdomains that actually need them — it's named once here so the other
sections can point back to it instead of restating it.

## 2. The rest of SOLID (secondary — mostly consequences of SRP)

- **Open/Closed:** add new behavior by adding new code (new class behind
  an existing interface) rather than editing an already-tested module's
  internals. A well-isolated responsibility naturally has an extension
  point; if it doesn't, that's often the actual thing to fix.
- **Liskov Substitution:** a subtype must be usable anywhere its
  supertype is expected without surprising the caller (no strengthened
  preconditions, no weakened postconditions, no unexpected new
  exceptions). Violations force callers to know concrete subtypes,
  defeating the abstraction and adding coupling.
- **Interface Segregation:** prefer several small, client-specific
  interfaces over one large general one. Every unused method a client
  depends on is a source of coupling to change it doesn't care about.
- **Dependency Inversion:** high-level (business/policy) modules should
  depend on abstractions, not concrete low-level (I/O, framework,
  specific database) modules; both depend on an abstraction owned by the
  high-level side. Prefer constructor injection over constructing
  dependencies internally — this is what lets SRP-separated modules
  compose and be tested independently.

### API stability and versioning

This is Open/Closed applied at the level of a module's *public* contract:
once a function, class, or service interface has callers (internal or
external), changing its shape is a breaking change, not a routine
modification.

- Prefer additive changes (a new optional parameter, a new method, a new
  field) over altering an existing signature.
- When a breaking change is genuinely necessary, version explicitly (a
  new major version, a new endpoint path, a new interface) and deprecate
  the old one with a clear, communicated removal timeline, rather than
  silently changing behavior under existing callers.
- Don't remove a deprecated interface before its stated removal timeline
  has passed.

## 3. Domain-Driven Design (Evans, Vernon)

DDD operates one level above SOLID's class-level design: it's about
drawing the right boundaries around the domain *model itself*, so
cohesion/coupling decisions get made at model scale before they get made
at class scale.

**Ubiquitous Language** — build and use one domain vocabulary shared by
developers and domain experts, and use it verbatim in code (types,
methods, module names), even where it diverges from generic technical
naming conventions. A mismatch between code vocabulary and how domain
experts describe a concept is a defect to fix, not a translation layer to
maintain.

**Bounded Context** — the boundary within which one domain model and one
ubiquitous language apply consistently. The same term can mean different
things in different bounded contexts (e.g., "Customer" in Billing vs.
Support) — resolve that by explicit context mapping, never by forcing one
global model across contexts. A bounded context is the macro-scale
analogue of §1: everything inside it should share one cohesive model and
one reason to evolve.

**Context Mapping** — define explicit relationships between bounded
contexts (partnership, shared kernel, customer–supplier, conformist,
anticorruption layer). Use an anticorruption layer at the boundary of
your core domain when integrating with a legacy or external system whose
model would otherwise leak in and corrupt your ubiquitous language.

### Strategic classification — gates how much tactical modeling is warranted

- **Core domain** — the part that gives the business its competitive
  advantage. Deserves the most design investment and the full tactical
  toolkit below.
- **Supporting subdomain** — necessary but not differentiating; simpler
  modeling is fine.
- **Generic subdomain** — an already-solved problem (auth, billing,
  email). Prefer buying/using an off-the-shelf solution; minimal custom
  modeling.

**Agent rule:** apply the tactical patterns below to core/complex
subdomains, where domain logic genuinely has multiple rules, invariants,
and behavior worth encapsulating. For supporting/generic subdomains,
plain CRUD or transaction-script style is fine — forcing the full
tactical toolkit onto a simple subdomain violates YAGNI (§1) and the
"don't apply patterns speculatively" rule in §6.

### Tactical patterns

- **Entity** — an object with identity that persists across state
  changes (identity, not attribute equality, defines it). This document
  prescribes a **rich domain model**: an Entity enforces its own
  invariants and exposes behavior (methods that change its state safely)
  rather than being a bag of getters/setters. Business logic belongs on
  the entity/value object it concerns, not scattered into generic service
  classes — pushing it out into a service just to keep the entity "thin"
  recreates the anemic-model / `Manager`-class problem §1 already warns
  about, one layer up.
- **Value Object** — immutable, defined entirely by its attributes, no
  identity; two value objects are equal if all attributes are equal. Use
  for concepts like money, date ranges, or addresses. Prefer a small,
  well-named Value Object over passing primitive types around (primitive
  obsession).
- **Aggregate** — a cluster of entities/value objects treated as a single
  consistency boundary, with one **Aggregate Root** as its only external
  entry point; outside code references the root, never the internals
  directly. Keep aggregates as small as consistency requirements allow —
  an oversized aggregate creates hidden coupling and write contention,
  which is the aggregate-scale version of the coupling check in §1.
- **Repository** — gives the illusion of an in-memory collection of
  aggregate roots, decoupling the domain model from persistence
  mechanics. This is the DDD-specific name for the persistence-decoupling
  role already implied by Dependency Inversion (§2) — don't introduce a
  second, differently named abstraction for the same purpose.
- **Domain Service** — a stateless operation that doesn't naturally
  belong to one Entity or Value Object because it spans multiple
  aggregates. Use sparingly, only when behavior genuinely doesn't fit an
  entity — a Domain Service that accumulates unrelated cross-aggregate
  logic over time is a `Manager` class with a DDD name.
- **Domain Event** — represents something meaningful that happened in the
  domain. Use to decouple side effects (notifications, cross-aggregate
  consistency, integration with other bounded contexts) from the
  aggregate that raised them (ties to Observer, §6).
- **Application Service (Use Case)** — a thin orchestration layer that
  coordinates domain objects and repositories for one use case. It holds
  no business logic itself — only sequencing, transaction boundaries, and
  translation to/from external representations (HTTP, messages, etc.).

## 4. Clean Code practices

**Naming** — names should reveal intent (why it exists, what it does, how
it's used) without needing a comment. Class names are noun phrases for a
single concept; function names are verb phrases for the one thing they
do. Where §3's ubiquitous language applies, domain-facing names must
match it exactly, even over a shorter generic alternative.

**Functions**

- Do one thing, at one level of abstraction; don't mix high-level
  orchestration with low-level detail in the same body.
- Prefer short functions; a long function is a strong signal of hidden,
  bundled responsibilities.
- Minimize argument count (0–2 preferred); more than 3 usually means the
  arguments want to be grouped into their own object (or Value Object,
  per §3).
- Command–query separation: a function either does something or answers
  something, not both. No side effects hidden behind an innocuous name.
- No speculative generality (YAGNI, §1) — don't add parameters, hooks, or
  configuration options for a use case that doesn't exist yet.

**Comments** — prefer expressing intent through naming and small
functions over explaining unclear code with a comment. Good comments
explain *why* (a non-obvious constraint, a legal requirement, a
workaround), not *what*. Delete commented-out code.

**Formatting** — vertical distance should reflect conceptual relatedness;
files should read top-to-bottom like a narrative, high-level policy near
the top.

**Error handling**

- Prefer exceptions (or typed `Result`/`Either` values) over error codes.
- Extract try/catch bodies into well-named functions when they grow, so
  error handling doesn't obscure the primary logic path.
- Avoid `null` returns/params where callers would have to guard; prefer
  empty collections, `Optional`/`Maybe`, or explicit sentinel objects.

**Configure, do not hard-code.** A value that someone running the software may need to change without a new
release is a setting: limits, timeouts, schedules, batch sizes, addresses, the list of things processed. Give it a
validated default, reject unknown keys and out-of-range values at start-up, and keep secrets out of the settings
file. This is not a licence for speculative options (YAGNI, §1): make configurable what has a value that can
differ between runs or installations, not what could be imagined to vary.

## 5. Security by design

Security is a cross-cutting responsibility, not a feature bolted on
later — treat getting it right as part of a module's single
responsibility (§1), not an afterthought layered on top once the "real"
logic works.

- Validate and sanitize all input at trust boundaries (API request
  bodies, CLI args, file uploads, message payloads) before it reaches
  business logic. Treat every external input as untrusted, regardless of
  the caller's apparent identity.
- Prefer allowlists over denylists when validating input shape or format.
- Never build queries, shell commands, or file paths by concatenating
  untrusted input — use parameterized queries, prepared statements, and
  language/framework APIs designed for the purpose instead.
- Secrets (API keys, credentials, tokens, connection strings) never live
  in source code, commit history, or a config file (including the
  centralized config file described in §10) — reference them by name from
  config and resolve actual values through a secrets manager or runtime
  environment injection.
- Apply least privilege: a service, function, or credential should have
  only the permissions its single responsibility (§1) actually requires —
  no broader IAM role, database grant, or API scope than the task needs.
- Don't design custom cryptographic primitives or authentication schemes;
  use vetted, well-maintained libraries and standard protocols
  (OAuth2/OIDC, standard password hashing such as bcrypt/argon2), and keep
  dependencies patched.
- Fail closed: when an authentication or authorization check errors or
  times out, deny access rather than defaulting to allow.
- Log security-relevant events (auth failures, permission denials, input
  validation rejections) without logging the secret, credential, or PII
  involved in them (see §8's Observability guidance).

**Installing a dependency must not run its code.** Install scripts are a common way into developer machines and
build runners.

- Python: install ready-built wheels only (`UV_NO_BUILD=1`, `pip install --only-binary=:all:`).
- Node: `ignore-scripts=true` (and `allowBuilds`-style exceptions only by review).
- Where a tool cannot forbid it (build plugins), pin exact versions, verify checksums and add few.
- An exception is a recorded decision, not a default. This narrows one way in; code of a dependency still runs
  when the program and its tests run, so pinning, scanning and reviewing dependencies stay necessary.

## 6. Design patterns (GoF) — apply only to a problem that already exists

Patterns give a responsibility a clean, well-known seam to live behind.
**Never introduce a pattern speculatively** — only when the structural
problem it solves is actually present (observed duplication, rigidity, or
coupling), not because it's idiomatic. This is YAGNI (§1) applied to
structure; overused patterns add indirection without benefit, which is
itself a cohesion/coupling problem. (The same rule is what gates DDD's
tactical patterns in §3 to core/complex subdomains.)

- **Factory Method / Abstract Factory** — extract object creation out of a
  business-logic module so it depends only on an abstraction (ties to
  DIP). *(Singleton is intentionally omitted from this catalog — prefer
  dependency injection of a single configured instance wherever the
  "exactly one instance" guarantee is needed.)*
- **Builder** — for multi-step or optional-part construction that would
  otherwise bloat a constructor or create partially-valid states.
- **Adapter** — decouple your domain interface from a third-party/legacy
  shape, so your code's reason-to-change doesn't include "the vendor
  changed their API." The DDD equivalent at context-boundary scale is the
  anticorruption layer (§3).
- **Facade** — a single, narrow entry point for a specific responsibility
  over a subsystem with many moving parts.
- **Decorator** — add responsibilities incrementally (logging, caching,
  retry) without subclass explosion, when each added behavior is itself a
  distinct, single responsibility.
- **Proxy** — control access to an object (lazy loading, access control,
  remote access) without the object taking on that responsibility itself.
- **Composite** — treat individual objects and groups uniformly instead of
  each caller re-implementing "is this one item or a collection?"
- **Strategy** — extract the varying part of a responsibility behind an
  interface; the direct fix when an `if`/`switch` on type is selecting
  between algorithm variants.
- **Observer** — decouple a subject's core responsibility from the
  (potentially unrelated) things that react to its state changes. This is
  the general-purpose version of a Domain Event (§3).
- **Command** — turn a request into a first-class object to queue, log,
  undo, or parameterize operations.
- **Template Method** — shared algorithm skeleton in one place, varying
  steps in subclasses.
- **State** — replace large conditionals on an internal state field with
  one class per state, each with a single responsibility.
- **Chain of Responsibility** — decouple a sender from which of several
  possible handlers processes a request.

**Anti-patterns to flag:** applying a pattern to a problem that doesn't
exist yet; inheritance where composition would keep responsibilities more
separable; a "God" factory/service that itself violates SRP by knowing
about too many unrelated types.

## 7. Refactoring (Fowler) — how design is improved incrementally

Refactoring changes internal structure without changing observable
behavior. Never mix refactoring with behavior change in the same step.

**Method:** small, mechanical, individually reversible steps; run tests
after every step, not just at the end; commit/checkpoint at each stable
point.

**Smells to watch for** (mapped to the core principle):

- *Cohesion smells:* Long Function / Large Class (bundled
  responsibilities); Divergent Change (one class changed for many
  unrelated reasons — a direct SRP violation); Data Clumps (a missing
  class, or DDD Value Object per §3, to hold a repeated group of fields).
- *Coupling smells:* Shotgun Surgery (one logical change touches many
  classes — responsibilities scattered instead of encapsulated); Feature
  Envy (a method more interested in another class's data — move it, or in
  DDD terms, the logic likely belongs on the Entity/Aggregate it envies);
  Inappropriate Intimacy (two classes reaching into each other's
  internals, or code outside an Aggregate reaching into its internals
  instead of going through the root); Message Chains
  (`a.getB().getC().getD()` — callers coupled to object-graph shape);
  Middle Man (a class that only delegates).

**Core refactorings:** Extract Function/Class (restore SRP); Inline
Function/Class (remove abstraction that no longer earns its keep); Move
Function/Field (fix Feature Envy); Rename (cheap, do liberally — including
renaming to match ubiquitous language, §3); Replace Conditional with
Polymorphism (fixes a type-switch recurring across callers — see
Strategy/State above); Introduce Parameter Object (fixes Data Clumps and
long parameter lists, often becoming a Value Object); Extract
Interface/Superclass or Replace Constructor with Factory Function
(introduce seams for DIP and testability).

### Working with legacy or undertested code

Source: Michael Feathers, *Working Effectively with Legacy Code* (Prentice
Hall, 2004) — the standard reference for this specific situation, which
defines "legacy code" simply as code without tests.

- Before refactoring code with no test coverage, find a *seam* — a point
  where behavior can be observed or substituted without editing the code
  itself (e.g., wrapping an external call, injecting a dependency that
  was previously hardcoded) — and use it to write **characterization
  tests** that pin down current behavior, bugs included.
- Characterization tests describe what the code *actually does*, not what
  it *should* do. Don't fix a discovered bug in the same step as adding
  coverage for it — capture the current behavior first, then treat the
  fix as its own separate, later change.
- Make the smallest structural change needed to introduce a seam (e.g.,
  Extract Interface, Parameterize Constructor) before attempting any
  larger refactor — don't restructure broadly through code you can't yet
  verify.

**Workflow when asked to "clean up" or "refactor":**

1. Confirm a passing test suite exists (write characterization tests
   first, per above, if coverage is thin or absent).
2. Name the specific smell(s) present.
3. Apply the smallest refactoring addressing that smell; re-run tests.
4. Repeat, committing at each stable point.
5. Summarize which smells were addressed and which refactorings were
   applied in the commit/PR message.

## 8. Pragmatic Programmer practices — organizing and automating the work

- **DRY** is about knowledge, not text — two similar-looking blocks are
  only a violation if they represent the *same business decision* that
  must now be kept in sync manually (an implicit coupling). Prefer one
  authoritative source per piece of knowledge. **Exception: test code.**
  Tests may favor readability over strict DRY — some duplication in test
  setup/assertions is acceptable when it keeps each test independently
  readable (see §9 for the testing-specific rationale).
- **Orthogonality** — a change in one component should have no effect on
  unrelated others; this is the practical, systems-level framing of low
  coupling. Ask: if I change this component's internals, what else needs
  to change? In an orthogonal design, nothing outside its own interface.
- **Reversibility / tracer bullets** — avoid expensive-to-reverse
  decisions (e.g., a vendor SDK call scattered through business logic
  instead of behind an interface); use thin, end-to-end "tracer bullet"
  implementations to validate architecture early.
- **Design by contract** — make preconditions, postconditions, and
  invariants explicit at module boundaries (types, assertions,
  validation), especially at the boundary of a single-responsibility
  module or DDD Aggregate (§3) — the contract is what lets others depend
  on it without depending on its internals. Fail fast and loudly on
  invariant violations rather than letting bad state propagate.
- **Automation and tooling discipline** — automate anything done more
  than once or twice (build, test, lint, format, deploy); fix small
  visible defects immediately ("broken windows") rather than letting them
  accumulate; keep tooling/config version-controlled, not tribal
  knowledge.
- **Work in small increments** — prefer many small, independently
  deliverable changes over large batches; prototype to learn when
  uncertain rather than committing to a design under false confidence.

### Observability

- Prefer structured, machine-parseable logs (key–value or JSON) over
  free-text string concatenation, so logs stay queryable at scale.
- Use the right signal for the question: logs for discrete events and
  debugging context, metrics for aggregate trends and alerting
  thresholds, traces for following one request across module/service
  boundaries. Don't try to answer a metrics-shaped question ("how is p99
  latency trending") by grepping logs.
- Log at a module's public boundary (entry, exit, error) rather than
  scattering log statements through internal implementation detail — this
  mirrors §1's coupling check: internal logging detail shouldn't leak
  into what callers depend on.
- Never log secrets, credentials, or PII (ties to §5's security
  guidance).

**What every deployed application offers, and no more than it needs**

- Health: one address that answers whether it can do its work (a check of what it depends on, not only that the
  process runs), and an alert when it cannot or when a scheduled job did not run.
- Logs: structured, one line per event, with an id that ties the events of one request or run together.
- Metrics: request or run rate, errors, duration and saturation, and one usage count per feature, so that unused
  and failing features are visible. Count uses, never people.
- Traces: where a request crosses a process or network boundary. A single process gains little from them.
- Quality goals in production: each runtime scenario names the metrics that watch it (`monitored_by`) or says why
  there are none; alerts follow its response measure. Goals checked by the build (structure, style, coverage)
  are not watched in production.
- Learning cycle: after a release and at a fixed interval, compare the metrics with the scenarios and with what was
  expected of each feature, and turn what differs into a change, an ADR or a removed feature. A signal nobody
  looks at and no alert uses should be removed.

## 9. Testing: TDD and BDD

**Scope: applies to software-development projects only.** It does not
apply as written to infrastructure-as-code or platform/ops repositories —
see the scope note near the end of this document.

A design with high cohesion and low coupling is what makes fast, isolated
tests possible: a module with one responsibility and injected
dependencies (DIP) can be tested without standing up unrelated parts of
the system. If a unit is hard to test in isolation, treat that as an
SRP/coupling problem to fix first, not a reason to write a heavier, more
coupled test.

**TDD — Red, Green, Refactor**

1. *Red:* write a small failing test expressing the next bit of desired
   behavior, before writing the implementation.
2. *Green:* write the minimum code to pass — no speculative generality
   (YAGNI, §1).
3. *Refactor:* with tests green as a safety net, apply §7 to clean up
   implementation and test code, keeping tests green throughout.

Never write production code without a failing test driving it, outside an
explicit, discardable/spike context. Keep unit tests fast and isolated;
one logical behavior per test; test names read as a sentence describing
behavior under a condition.

**Test doubles — pragmatic middle ground.** Use fakes (lightweight
working implementations, e.g. an in-memory Repository per §3) at internal
architectural seams where realistic collaboration matters. Reserve mocks
(interaction verification) for true I/O/external boundaries — network
calls, third-party APIs, message publishing — where you specifically need
to verify an interaction occurred rather than observe resulting state.
Avoid mocking internal collaborators by default; prefer testing through a
module's public contract over asserting on internals, which keeps tests
from becoming a second source of coupling that resists refactoring. For
a rich domain model (§3), this means testing Entities/Aggregates directly
through their behavior, with no mocking needed at all, since they should
have no external dependencies of their own.

**DRY exception for tests.** Some duplication in test setup and
assertions is acceptable, and often preferable, when it keeps each test
independently readable — don't force shared test helpers or fixtures onto
tests just to satisfy strict DRY if doing so makes an individual test
harder to understand on its own.

**BDD — specifying behavior before implementing it**

- Express behavior as scenarios in **Given/When/Then** form: a starting
  context, an action/event, an observable outcome.
- Scenarios describe behavior from the outside, in domain language (§3's
  ubiquitous language, specifically) — they shouldn't need to change just
  because an internal refactor happened.
- Use BDD scenarios primarily at feature/acceptance level; use plain TDD
  unit tests for internal design-level detail.
- A scenario requiring several unrelated "Given" preconditions to set up
  is often a sign the feature itself bundles multiple responsibilities
  and should be decomposed.

**Applying this alongside the rest of this document:** for a new feature,
write the BDD-level scenario first (if tooling supports it), then drive
implementation with TDD unit cycles while applying §§1–8. For a bug fix,
write a failing regression test first. During a pure refactor (§7), don't
add or change test *behavior* coverage — tests should already exist and
stay green throughout.

**Keep verification fast.** A check that takes long is run rarely and late.

- Give verification a time budget and treat exceeding it as a defect.
- Measure where the time goes before optimising it.
- Prepare an expensive fixture (a server, a database, a large data set) once per run and give each test a cheap
  copy, rather than building it again.
- Do not wait in tests: inject clocks, pauses and rate limits.
- Use the cheapest tool setting that gives the same verdict (a lighter coverage measurement, for example), and
  move a check that takes hours into a scheduled job rather than into every change.
- Never buy speed by checking less without saying so: record it as a trade-off in the quality catalogue.

**Test with a snapshot of real data.** Made-up data only holds the cases its author thought of: wrong units,
unexpected spellings, gaps.

- Take a snapshot of real data once, and test against that copy. Tests never query a live source: they would be
  slow, change between runs and load someone else's system.
- Keep the fast tests on small made-up data; run the snapshot as an acceptance step before merging a change that
  reads or works out data.
- Keep the snapshot outside the repository when it is personal, confidential or not yours to pass on, and record
  when and how it was taken so it can be renewed.

## 10. Infrastructure and Infrastructure-as-Code (IaC)

For infrastructure/platform work — Terraform, CloudFormation, Kubernetes
manifests, Ansible, CI/CD pipeline definitions, and similar declarative
or scripted infrastructure — most of the object-oriented and
domain-modeling guidance in §§2–4 and §§6–7 does not apply as written.
IaC has no entities, aggregates, or class hierarchies in the sense those
sections assume, and §9's scope note already excludes IaC from TDD/BDD.

**What still applies, in full:**

- **Single Responsibility, cohesion, and coupling (§1)** — not diminished
  for infrastructure code; it applies exactly as strongly here as
  anywhere else in this document. A module, stack, or manifest should
  have one reason to change: one environment, one logical component, one
  team's concern. Watch for the infra equivalent of a `Manager` class: a
  single Terraform module or Helm chart that provisions unrelated pieces
  of the system just because they happen to be deployed together.
- **DRY (§8)** — infrastructure is where DRY violations are most
  expensive to leave in place, because duplicated configuration silently
  drifts between environments over time. Duplicated resource
  definitions, hardcoded values repeated across environments or modules,
  or copy-pasted pipeline steps are DRY violations, exactly as duplicated
  business logic would be in application code.
- **Security by design (§5)** — arguably more consequential here than in
  application code: least-privilege IAM policies and security-group
  rules, no secrets committed to source or written into state files in
  plaintext, and fail-closed defaults on network/access policy all apply
  directly.

**What does not apply as written, for IaC:** OCP/LSP/ISP/DIP (§2) —
inheritance and substitutability concepts translate awkwardly to
declarative config; DDD's strategic and tactical patterns (§3); Clean
Code's function-level guidance (§4) beyond basic naming clarity; GoF
patterns (§6); Fowler's named, class-oriented refactorings (§7) — though
the underlying smells worth watching for (duplication, unrelated concerns
bundled into one module) are the same ones §1 and §8 already cover;
TDD/BDD (§9) — use policy-as-code checks, `plan`/`validate` tooling, and
integration tests against sandboxed infrastructure instead.

**Centralized configuration.** All configuration values — environment
names, resource sizing, region/account identifiers, feature flags, naming
prefixes, tags — must live in one centralized, single-source-of-truth
location, never scattered or hardcoded inline across modules, scripts, or
pipeline definitions.

- Prefer a single structured config file as the default choice, a JSON
  file, that every module/stack reads from rather than duplicating values
  inline across multiple `.tf`/`.yaml`/`.sh` files. If values genuinely
  differ per environment, use one config file per environment scope
  (e.g. `config/dev.json`, `config/prod.json`) rather than branching
  values inline throughout the codebase.
- A value is defined exactly once, in the config file, and referenced
  everywhere else — never duplicated inline. This is DRY (§8) applied at
  the infrastructure level, and centralizing config is the primary tool
  for satisfying it in IaC.
- Keep the config file flat and structured enough to validate (a JSON
  Schema or equivalent) so typos and drift are caught before an apply, not
  as a runtime provisioning failure.
- Secrets do not belong in the config file itself (§5). Reference them by
  name/ARN/path from the config file, and resolve actual secret values
  through a secrets manager at apply/deploy time.

---

## Scope note: software development vs. infrastructure

Section 9 (TDD/BDD) applies to projects that ship application/service/
library behavior with business logic benefiting from executable
specifications and unit-level red-green-refactor cycles. It does **not**
apply as written to infrastructure-as-code, platform engineering, or
ops-focused repositories — those benefit from different verification
strategies described in §10, which is the section to use instead for
infrastructure/IaC work generally. For those repositories, §1
(SRP/cohesion/coupling), the DRY portion of §8, and §5 (security) apply
in full; §§2–4, §6–7, and §9 largely do not apply as written — see §10
for specifics, including the centralized-configuration rule. Sections
1–8 apply in full to application/service/library code regardless of
domain complexity, though §3's tactical DDD patterns are only worth the
overhead where there's a real domain model to protect. On a mixed repo,
apply §§1–8 to application-code paths, §10 to infrastructure/IaC paths,
and gate §9 to application-code paths only.

## How an agent should use this document

1. Start from §1 (SRP and YAGNI) — it sets the priority order for
   resolving conflicts between the other sections.
2. Use §3 (DDD) to draw the right boundaries around the domain model
   itself — bounded contexts and ubiquitous language always; tactical
   patterns only where subdomain complexity warrants them.
3. Apply §4 (Clean Code) continuously at the naming/function/file level.
4. Apply §5 (security) as a standing concern on every change that touches
   input, auth, secrets, or permissions — not a separate review pass.
5. Reach for §6 (GoF patterns) only when a recurring structural problem
   actually matches a named pattern.
6. Use §7 (refactoring) whenever changing existing code — small steps,
   tests green throughout, and find a seam before refactoring undertested
   code.
7. Apply §8 (Pragmatic Programmer practices, including observability) for
   practices above the single function/class level.
8. If the project is in scope for testing practices (see scope note),
   apply §9 for how work is specified and verified.
9. If the work is infrastructure/IaC rather than application code, use
   §10 instead of §§2–4, §6–7, and §9 — apply only §1, DRY from §8, §5,
   and §10's centralized-configuration rule.

## Sources

This document distills and paraphrases the following works; no text is
reproduced verbatim, and it is not a substitute for reading the
originals:

- Robert C. Martin, *Clean Code: A Handbook of Agile Software
  Craftsmanship* (Prentice Hall, 2008)
- Robert C. Martin, *Agile Software Development, Principles, Patterns, and
  Practices* (Prentice Hall, 2002) — original formulation of SOLID
- Erich Gamma, Richard Helm, Ralph Johnson, John Vlissides (the "Gang of
  Four"), *Design Patterns: Elements of Reusable Object-Oriented Software*
  (Addison-Wesley, 1994)
- Martin Fowler, *Refactoring: Improving the Design of Existing Code*, 2nd
  ed. (Addison-Wesley, 2018)
- Michael Feathers, *Working Effectively with Legacy Code* (Prentice Hall,
  2004)
- David Thomas and Andrew Hunt, *The Pragmatic Programmer: Your Journey to
  Mastery*, 20th Anniversary ed. (Addison-Wesley, 2019)
- Dan North, "Introducing BDD" (2006) and subsequent BDD community
  practice (Given/When/Then, `Cucumber`/`SpecFlow`/`behave`-style tooling)
- Kent Beck, *Test-Driven Development: By Example* (Addison-Wesley, 2002)
- Eric Evans, *Domain-Driven Design: Tackling Complexity in the Heart of
  Software* (Addison-Wesley, 2003)
- Vaughn Vernon, *Implementing Domain-Driven Design* (Addison-Wesley,
  2013)
- OWASP, *Application Security Verification Standard* and related
  guidance — general reference for §5's security practices

## Master checklist

- [ ] Can I state each touched module's responsibility in one sentence,
      no "and"?
- [ ] Do names make the responsibility obvious without reading the body,
      and do domain-facing names match the ubiquitous language (§3)?
- [ ] Is any `Manager`/`Helper`/`Util` name (or a Domain Service, §3)
      hiding an unclear or accumulating responsibility?
- [ ] Am I adding any abstraction, parameter, or configuration option that
      isn't needed by a concrete requirement (YAGNI, §1)?
- [ ] Is a value that an operator may need to change a validated setting, not a
      constant (§4)?
- [ ] Has a change that reads or works out data been tried against a snapshot of
      real data, without querying a live source (§9)?
- [ ] Would changing this module's internals require changes elsewhere
      outside its interface (coupling check)?
- [ ] If this changes a public interface, is it additive, or properly
      versioned/deprecated rather than silently breaking (§2)?
- [ ] Is this concept in the right bounded context, or does it belong to
      a neighboring context with its own model (§3)?
- [ ] Is this a core/complex subdomain (DDD tactical patterns warranted)
      or a supporting/generic one (simple CRUD is fine, §3)?
- [ ] Does this Entity/Aggregate enforce its own invariants, or has logic
      leaked out into a service class?
- [ ] Does this change validate untrusted input, avoid building
      queries/commands from unsanitized strings, and keep secrets out of
      source and config (§5)?
- [ ] Does the credential/role/permission involved use least privilege
      rather than a broader grant than the task needs (§5)?
- [ ] Is a GoF pattern here solving a real, observed problem, or applied
      speculatively?
- [ ] If this touches undertested code, is there a seam and
      characterization tests before restructuring it (§7)?
- [ ] Are tests green before, during (each step), and after this change?
- [ ] Is any duplicated *business decision* (not just similar-looking
      text) left unconsolidated?
- [ ] Do new logs use structured fields and avoid logging secrets/PII
      (§8)?
- [ ] For software-dev projects: does a failing test exist before the
      production code it drives? Are test doubles limited to true I/O
      boundaries, with fakes preferred at internal seams?
- [ ] For infrastructure/IaC changes: does this module/stack have one
      nameable responsibility, rather than bundling unrelated
      infrastructure together (§10)?
- [ ] For infrastructure/IaC changes: is every configuration value
      defined once in a centralized config file (preferably JSON) and
      referenced everywhere else, rather than duplicated or hardcoded
      inline (§10)?
