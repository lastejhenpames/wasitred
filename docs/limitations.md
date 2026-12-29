# Limitations

Read this before trusting a receipt.

- `RED_TO_GREEN` does not prove correctness. It records that a declared
  regression was red on base and green after, within declared scope,
  with the executed evidence shown. This verdict concerns only the
  declared claim and executed evidence; it is not a correctness or
  security certification.
- Test fingerprint changes are flagged, not judged: tests legitimately
  change with some fixes. A human decides whether a change weakened or
  refactored the test. Only-test changes never establish a claim.
- Scope and expected tests are only as honest as the declared claim
  file. Without `expected_tests`, any red-to-green test counts as
  claim evidence.
- JUnit XML is the only evidence format. Filtered/deselected tests are
  inferred from absence; a renamed test looks filtered out. Matching
  is exact node/test-name, never substring.
- Skip/xfail detection depends on runner marking (pytest writes
  `type="pytest.xfail"`); unmarked xfails look like skips.
- Flaky tests can produce misleading transitions; rerun before
  trusting. Environment/dependency differences between base and
  candidate runs are recorded only as far as the receipt's
  environment block shows.
- No security, performance, UI, or cross-platform verification.
- Commands run via `--command` execute locally in git worktrees with
  your permissions. Only run commands you trust.
- Alpha status: no external repositories run this yet and no blinded
  reviewer study has measured whether receipts improve review over
  ordinary CI plus a diff. See `docs/validation.md` for what has and
  has not been shown.
