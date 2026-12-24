# AI-DLC with the harness

[AI-DLC](https://github.com/awslabs/aidlc-workflows) (AWS, MIT-0) takes a request through requirements,
stories, design, NFRs, code and test, with a person approving each stage and an audit trail. The harness
proves the result: guard, sandbox, signed commits, the quality catalogue, test-first and `./scripts/verify.sh`.
The `agent-steering` plugin in this folder joins the two, through AI-DLC's own extension points.

| AI-DLC stage | With the plugin |
|---|---|
| Plan question (start) | The agent proposes the smallest plan that fits (`express`, `bugfix`, `feature`, ...) by the criteria in `memory/rules.md`; the person confirms with one click |
| Requirements Analysis, User Stories | New behaviour becomes Gherkin features tagged `@proposed`; NFRs become quality scenarios in the stage's `quality-proposal.yaml` |
| Domain Design | Diagrams as Mermaid or PlantUML in `docs/architecture/diagrams/`, decisions as ADRs in `docs/adr/`, arc42 updated; gate sensor `steering-architecture`. The building-block diagram is an architecture rule (Java and Python), so the architect approves its change |
| NFR Requirements | Scenarios and thresholds in `quality-proposal.yaml`; gate sensor `steering-quality-proposal` applies the catalogue rules |
| Code Generation | Skill `bdd-tdd`; the team's testing posture is test-first |
| Build and Test | Gate sensor `steering-verify`: the gate opens only when `./scripts/verify.sh` passes |

## One approval counts for both

Without AI-DLC, a proposed feature or quality scenario needs the architect twice in a row: once to agree, and
once more to edit the protected file (Claude Code asks, Kiro blocks). With the plugin, the person's approval at
the AI-DLC stage gate is that approval:
- The agent writes its proposals during the stage: features tagged `@proposed` with a first line
  `# AI-DLC: <intent record folder> <stage>`, and `quality-proposal.yaml` in the stage's folder.
- At the gate, the person approves. AI-DLC's engine writes `GATE_APPROVED`, with the person's own reply, to the
  intent's audit trail. It does so only after its hook has recorded a message from the person.
- Right after that, the agent removes the `@proposed` tag and adds the approved scenarios and thresholds to
  `quality/`. The guard (`scripts/agent-hooks/aidlc_gates.py`) lets these edits through without asking, but
  only when all of the following hold:
  - the edit does exactly that and nothing else;
  - the approval is for that stage of that intent;
  - the feature is named by its path in that stage's own document (`requirements.md`, `stories.md`);
  - the approval is newer than the last change to the feature, that document or the proposal, so it covers
    what the person saw.
- Anything else still needs the architect. That includes changing an existing scenario or threshold, adding an
  attribute, or a feature without an AI-DLC origin. In Kiro, which cannot ask, the gate approval is now the
  way to promote without handing the edit to a person.
- Check `FF-SEC-AIDLC` (scenario QA-S5, in `verify.sh`, skipped without AI-DLC) fails when:
  - a promoted feature has no `GATE_APPROVED` in the committed audit trail;
  - the plugin is not selected;
  - a space's testing posture is not test-first.
- The agent's own tools cannot write the audit trail (guard). AI-DLC calls its approval record a guardrail,
  not a security boundary: the code owner review of the pull request stays the merge gate. The code owners
  review `quality/`, the features, `/aidlc/spaces/*/memory/` and `/.aidlc-plugins/`.

## Choosing how much AI-DLC to run

AI-DLC has this built in. At the start of a request, the agent proposes a plan (a "scope"): `express`
(requirements, code, build and test), `bugfix`, `security-patch`, `feature`, `mvp`, `classic` and others. It
can also compose a tailored one (`/aidlc compose`). The person confirms the plan before anything starts. The
engine accepts the answer only after a real message from the person, so the agent cannot choose for them.
A plan can grow later: `--add <stage>`, or "Approve, and add User Stories next" at the requirements gate.

The plugin adds the criteria the agent uses to propose (`memory/rules.md`). Every plan is safe to pick,
because the harness rules hold outside AI-DLC: guard, sandbox, the Stop hook's `./scripts/verify.sh` and CI.
One caveat: `express` switches gate sensors off, so the agent runs `./scripts/verify.sh` itself before its
Build and Test gate. An express run that adds a top-level building block still fails verify until a diagram
names it.

## Install

1. Install the harness: `templates/install.sh <language> <repo> <github-owner>`. It must come first: AI-DLC
   merges its hooks and permissions into the harness's `.claude/settings.json` and keeps the harness's
   sandbox and hooks.
2. Install AI-DLC in the project (`aidlc config --harness claude` or `--harness kiro`; see AI-DLC's
   install guide). Allow its runtime in the agent's sandbox if it needs paths outside the project, for example
   `~/.bun` on the copy channel.
3. `templates/aidlc/install.sh <repo>`. It copies the plugin to `.aidlc-plugins/agent-steering/`, which is
   developer-only, and sets a test-first testing posture in each space's `memory/team.md` where the team has
   none. AI-DLC's default is "tests written after the code", and a plugin may not set it. Then it prints
   AI-DLC's own steps: validate, compose test, build, add to Claude Code or Kiro, and
   `aidlc engine plugin select aidlc,agent-steering`.
4. Commit everything with your signature (`.claude/` and `.aidlc-plugins/` are developer-only), then run
   `./scripts/verify.sh`.

## Not verified here

This repository's tests check the plugin against the rules AI-DLC documents: manifest, sensor and
contribution format, the audit trail and memory files. They also check the guard, the check, the sensors and
the installer. AI-DLC itself was not run: `aidlc plugin validate`, `aidlc plugin test` and a real workflow
still have to be run once in a project. In particular, check that:
- AI-DLC's `Edit(/**)` permission does not stop Claude Code from asking where the guard says "ask";
- AI-DLC's engine works inside the strict sandbox.
