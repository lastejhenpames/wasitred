# Validation: what has and has not been shown

Honest status for `0.2.0a2`. Nothing here is external validation.

## Shown (local, purpose-built fixtures)

Real-execution run: 20 Python cases executed with real pytest
(9.2.0, Python 3.12.3) in actual base/candidate git worktrees, plus
1 real Node case (built-in test runner, JUnit reporter). Raw
before/after JUnit and receipts were retained during development;
per-case artifacts are not shipped in this alpha because they carry
local hostnames and temp paths. One curated real example ships in
`examples/raw-junit/` (hostname/timestamp attributes removed, test
results unchanged).

21/21 expectations matched:

| Category | Cases | Outcomes |
|---|---|---|
| Genuine fixes | 10 | all `RED_TO_GREEN` |
| Misleading | 5 | weakened test, skip-hides, xfail-hides, post-hoc test -> `NOT_ESTABLISHED`; out-of-scope -> `RED_TO_GREEN_WITH_LIMITATIONS` |
| Inconclusive | 5 | never-red, filtered-out -> `NOT_ESTABLISHED`; still-failing, regression-introduced, partial-fix -> `REGRESSION_REMAINS` |
| Non-Python (Node JUnit) | 1 | `RED_TO_GREEN` |

That run also found and fixed a real bug: expected-test matching used
substring matching, so a filtered claim test could be masked by a
different test in a similarly named module. Matching is now exact
node/test-name, with a regression test
(`test_expected_name_does_not_match_module_substring`).

The Misleading Green Patch Corpus (`examples/misleading/`) is
separate: 10 synthetic fixtures with hand-written JUnit, expected
verdicts asserted by the test suite. Synthetic, labeled, not real
pytest runs and not collected PRs. Jest-style JUnit examples are
likewise synthetic; Jest and Go were not executed.

## Not shown (owed before any strong claim)

- External repositories running WasItRed on real PRs.
- Receipts attached to real pull requests or issues.
- A blinded reviewer study: does a receipt catch misleading patches
  better or faster than ordinary CI, CI + JUnit, or CI + diff
  checklist?
- External fixture, runner, or integration contributions.
- The GitHub Action run end-to-end on a public repository
  (locally simulated with real pytest so far).

Until those exist, the honest claim is: *a local alpha that produces
claim-scoped regression receipts.* Not: *a validated improvement to
code review.*
