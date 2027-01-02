## How much AI-DLC a request needs

At the start of every piece of work, propose the smallest plan that fits, with one line of reasons. The person
confirms it with one click at AI-DLC's plan question; never start work without that confirmation.

| Plan | Choose it when the change |
|---|---|
| `express` | stays inside the existing top-level building blocks (`docs/architecture/arc42.md`), adds no external system, public interface, quality scenario or threshold, and its behaviour is covered by approved features or one new `@proposed` feature |
| `bugfix` | fixes a defect: start with a failing regression test |
| `security-patch` | updates a dependency or fixes a vulnerability |
| `feature` | adds behaviour that changes an interface, a building block or a quality scenario |
| `classic` or `enterprise` | adds a service or an external system, or changes the architecture |

When unsure, propose the larger plan. A plan can grow later (`--add <stage>`, or "Approve, and add User Stories
next" at the requirements gate); say so when you propose a small one.
`express` runs no gate sensors: before its Build and Test gate, run `./scripts/verify.sh` yourself. The harness
rules below hold in every plan; the Stop hook and CI run `./scripts/verify.sh` whatever the plan.

## Only the increment goes through AI-DLC

- Feedback, a new requirement or the next build step after a delivery is its own piece of work. When AI-DLC asks,
  start separate work; never add it to the earlier piece of work as another step or phase.
- Its requirements, units, design and code plan cover the increment only. What was built before is input (code,
  approved features, `docs/adr/`, `docs/architecture/`), not work to run again: list no earlier unit, and confirm or
  approve nothing a second time.
- If AI-DLC asks to confirm or approve something already delivered, stop. Tell the person how many rounds that
  means and ask them; do not choose for them.
- Before the first stage, say how many confirmations and approvals the plan asks for before the first code.
- Closing or archiving a delivered piece of work is the person's decision: suggest it.

## The harness decides

- `AGENTS.md` and `docs/STEERING.md` hold the rules; where an AI-DLC stage says otherwise, the harness wins.
  Ask the person if they disagree.
- Done means `./scripts/verify.sh` passes. Never weaken a test, rule, threshold or suppression to make it pass.
- Test-first: approved Gherkin features drive each change, then Red, Green, Refactor unit tests (skill
  `bdd-tdd`). This team's testing posture says so; never change it.
- Never edit guardrail files (hooks, `scripts/`, CI, `.claude/`, `.kiro/`, `.aidlc-plugins/`) or the audit
  trail. Ask the person.

## Proposals and the one approval

- Behaviour goes into feature files in the features folder of `docs/language.md`, tagged `@proposed` before
  `Feature:`, with a first line `# AI-DLC: <this intent's record folder> <stage slug>`, for example
  `# AI-DLC: aidlc/spaces/default/intents/261219-orders requirements-analysis`. Name the feature by its path
  in the stage's own document (`requirements.md`, `stories.md`). Quality attribute scenarios carry their id as
  a tag (`@QA-R3`).
- New quality scenarios and thresholds go into `quality-proposal.yaml` in the stage's own folder, never straight
  into `quality/`:
  ```yaml
  attributes:
    REL:                      # an attribute id in quality/attributes.yaml
      - id: QA-R3
        title: ...
        source: ...
        stimulus: ...
        artifact: ...
        environment: ...
        response: ...
        characteristics: [Reliability / Fault tolerance]
        monitored_by: [orders_payment_pending_total]
        response_measure: within {payment.pending.max.seconds} s
        fitness_functions: [FF-FUN-ACCEPTANCE]
        gherkin: true
  thresholds:
    payment.pending.max.seconds: "2"
  ```
- Show each proposal in the gate's review brief. The person's approval at the gate is the approval: right after
  it, and before any other change, remove only the `@proposed` tag from those features and add the proposal's
  scenarios and thresholds to `quality/attributes.yaml` and the end of `quality/thresholds.properties`, as
  written. The harness checks that the gate approved them and does not ask again. Change nothing else in those
  edits; anything else still needs the architect.

## Design before code

- Diagrams are code: Mermaid (`.mmd`) or PlantUML (`.puml`) in `docs/architecture/diagrams/`, embedded in
  `docs/architecture/arc42.md` (skill `architecture-as-code`). Never a drawing tool's file. Where the language
  enforces the building-block diagram (Java: ArchUnit, Python: `tests/architecture`, read `building-blocks.puml`), it is an architecture rule
  that the architect approves.
- Architecture decisions are ADRs in `docs/adr/` (`# <number>. <title>`). An AI-DLC `decisions.md` or
  `components.md` links to them and to the diagrams instead of keeping its own copy.
- Keep arc42 high level: update it when the architecture changes, not for every change.
