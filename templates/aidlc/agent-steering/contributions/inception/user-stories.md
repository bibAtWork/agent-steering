---
target: user-stories
plugin: agent-steering
fragments:
  - anchor: end-of-steps
    order: 100
---

## fragment: end-of-steps

### Step (agent-steering): Acceptance criteria as Gherkin

Write each story's acceptance criteria as scenarios in a Gherkin feature tagged `@proposed`, first line
`# AI-DLC: <this intent's record folder> user-stories`, in the features folder of `docs/language.md`. Reuse an
approved feature where it already covers the story. Name each feature by its path in `stories.md` (only a
feature the reviewed document names is promoted by the approval) and list them in the review brief; after the person
approves, remove only their `@proposed` tag.
