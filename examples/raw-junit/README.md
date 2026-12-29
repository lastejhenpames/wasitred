# Raw JUnit example

Real runner output from the `g01-empty-total` real-execution case
(pytest in base/candidate git worktrees), copied here so the raw
evidence is visible without digging through artifacts:

- `before.xml` — base run: 2 tests, 1 failure (`test_claim` red)
- `after.xml` — candidate run: 2 tests, 0 failures (green)
- `claim.yaml` — the declared claim, scope, and expected test
- `receipt.md` — the WasItRed receipt generated from this evidence

Summary of all 21 cases: `../../docs/validation.md`. Per-case raw
artifacts are not shipped in this alpha; `hostname`/`timestamp`
attributes were removed from the XML copies here for publication.
Test results are unchanged.

Filtered-out regression fixture (claim test present before, absent
after, verdict `NOT_ESTABLISHED` with `FILTERED_OUT` +
`EXPECTED_TEST_MISSING_AFTER`):
the i04-filtered-out validation case (see `../../docs/validation.md`),
reproducible via the `filtered-test` fixture in `../misleading/`.
This fixture covers the bug
where substring matching masked a filtered claim test; matching is
now exact node/test-name.
