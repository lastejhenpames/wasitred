# Changelog

## 0.2.0a2 (alpha)

- Expected-test matching now accepts pytest node ids in claim files
  (for example `tests/test_calc.py::test_add` and
  `tests/test_calc.py::TestCalc::test_add`) against dotted JUnit
  classnames (`tests.test_calc::test_add`,
  `tests.test_calc.TestCalc::test_add`). Path separators and the
  `.py` suffix are normalized; matching stays exact by test name and
  module/class components, never substring.
- Example GitHub workflow verdict echo no longer contains a
  colon-space that can break YAML parsing when copied as a plain
  scalar.

## 0.2.0a1 (alpha)

First public alpha candidate.

- `wasitred demo`: 60-second tour on two purpose-built repos
  (weakened test -> `NOT_ESTABLISHED`, honest fix -> `RED_TO_GREEN`),
  synthetic JUnit labeled as such.
- `wasitred explain [CODE]`: plain-word meanings for every verdict
  and finding code. `wasitred check` accepted as an explicit alias
  for the default check command.
- `wasitred --version`.
- GitHub Action moved to the repository root (`action.yml`):
  report-only by default (`fail-on: "false"`), `verdict` / `exit-code`
  / receipt-path outputs, inputs passed only via environment variables
  (no script interpolation), raw before/after JUnit uploaded as
  artifacts. Example workflow uses `permissions: contents: read`.
- README leads with a real receipt and the not-proof boundary;
  `uvx` demo one-liner; demo GIF and social preview assets.
- Agent skill wrapper at `skills/wasitred/SKILL.md`.
- Issue forms (bug, misleading-green fixture, runner adapter),
  PR template, CI workflow.
- Curated examples only: per-case raw artifacts with local hostnames
  and temp paths are not shipped; validation summarized in
  `docs/validation.md`. The deprecated `patchreceipt` alias package
  is dropped.
- License finalized as Apache-2.0.

## 0.2.0 (local prototype, never published)

- Renamed PatchReceipt to WasItRed (old name taken).
- Verdicts `RED_TO_GREEN` / `RED_TO_GREEN_WITH_LIMITATIONS` /
  `NOT_ESTABLISHED` / `REGRESSION_REMAINS`; no VERIFIED headline.
  Every receipt states it concerns only the declared claim and
  executed evidence and is not a correctness or security
  certification.
- Test-file SHA-256 fingerprints base to candidate; only-test
  changes never establish a claim.
- Skip/xfail/filter detection; exact node/test-name matching for
  expected tests (fixes a filtered claim test masked by substring
  match against its module name).
- Claim file (JSON / YAML subset), HTML receipt, composite
  GitHub Action example.
- Real-execution gate: 20 Python cases with real pytest in
  base/candidate worktrees plus 1 real Node JUnit case (21/21
  expectations).
- Misleading Green Patch Corpus: 10 synthetic fixtures with
  expected verdicts (hand-written JUnit, labeled synthetic).
