---
name: bdd-tdd
description: Use when adding or changing behaviour, or fixing a bug, in application code. Test-first workflow with BDD acceptance scenarios and TDD unit cycles. Not for infrastructure code.
---
# BDD and TDD

Test principles (test doubles, DAMP tests): `docs/STEERING.md` section 9.

1. New user-visible behaviour: write a Given/When/Then scenario in domain language. Confirm it with the user if the behaviour is ambiguous.
2. Red: write one small failing test. Run it and check that it fails for the expected reason.
3. Green: write the minimum code to pass.
4. Refactor with tests green. Keep refactoring separate from behaviour changes.
5. Repeat until the scenario passes, then run `./scripts/verify.sh`.

Bug fix: start with a failing regression test.
Throwaway spike: allowed without tests if you label it and discard it.
