---
target: requirements-analysis
plugin: agent-steering
adds:
  sensors:
    - steering-quality-proposal
fragments:
  - anchor: end-of-steps
    order: 100
---

## fragment: end-of-steps

### Step (agent-steering): Requirements as approved-to-be features and quality scenarios

1. Read the approved features (features folder in `docs/language.md`) and `quality/attributes.yaml`: they
   are the specification. A requirement they already cover needs nothing new.
2. Write each new behaviour as a Gherkin feature tagged `@proposed`, first line
   `# AI-DLC: <this intent's record folder> requirements-analysis`. Name each FR's feature by its path in
   `requirements.md`: only a feature the reviewed document names is promoted by the approval.
3. Write each new non-functional requirement as a quality scenario in this stage's `quality-proposal.yaml`
   (format in this team's rules), with a fitness function and any new threshold. Link each NFR id to it.
4. List the proposed features and scenarios in the review brief. After the person approves, promote them as
   this team's rules say, then run `python3 scripts/quality/catalogue.py check`.
