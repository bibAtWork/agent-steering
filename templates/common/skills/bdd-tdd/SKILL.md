---
name: bdd-tdd
description: Use when adding or changing behaviour, or fixing a bug, in application code. Test-first workflow with approved BDD scenarios and TDD unit cycles. Not for infrastructure code.
---
# BDD and TDD

Test principles (test doubles, DAMP tests): `docs/STEERING.md` section 9. Feature folder and runner: `docs/language.md`.

Design first: a change to structure (new package, port, adapter, external system or runtime flow) starts with the design step of skill `architecture-as-code`: diagrams and `docs/architecture/arc42.md` before the code.

1. Read the approved feature files and the scenarios in `quality/attributes.yaml`. They are the specification, owned by the architect and product owner. Never edit an approved feature; if one looks wrong, stop and ask.
2. Behaviour without an approved scenario: write it in domain language as a new `.feature` file tagged `@proposed` before `Feature:`. A quality attribute scenario carries its id as a tag, e.g. `@QA-R1`. Tell the user it needs approval; CI rejects `@proposed` on the default branch.
3. Automate the scenario with step definitions in the glue package (`docs/language.md`). Every `Then` line is implemented by a `@Then` method that asserts; verify rejects other step definitions for `Then` lines and `@Then` methods without an assertion. Changes to step definitions are reviewed by the architect. Reliability scenarios inject the fault with a fake at the seam (a port), never with real I/O.
4. Red: write one small failing unit test. Run it and check that it fails for the expected reason.
5. Green: write the minimum code to pass.
6. Refactor with tests green. Keep refactoring separate from behaviour changes.
7. Repeat until the scenario passes, then run `./scripts/verify.sh`.

Bug fix: start with a failing regression test.
Throwaway spike: allowed without tests if you label it and discard it.

## Review new tests for overlap
Before finishing, go through the tests you added:
1. Say what would go wrong without each one: a behaviour, a boundary or a failure no other test checks.
2. Look for tests and scenarios that already check it; `docs/language.md` names a helper that lists tests running the same lines. Same lines is a hint, not proof: compare what they assert.
3. Merge or drop a new test that adds nothing. Propose, and wait for approval, before changing or removing an existing one.
