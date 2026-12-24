Approved Gherkin features: owned by the architect and product owner (CODEOWNERS), protected from agents.
Agents add new scenarios only as new `.feature` files tagged `@proposed` before `Feature:`; CI rejects
`@proposed` on the default branch, so the architect approves by removing the tag.
Quality attribute scenarios are tagged with their id from `quality/attributes.yaml`, e.g. `@QA-R1`.
