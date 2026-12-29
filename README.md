# WasItRed

[![CI](https://github.com/lastejhenpames/wasitred/actions/workflows/test.yml/badge.svg)](https://github.com/lastejhenpames/wasitred/actions/workflows/test.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Alpha 0.2.0a2](https://img.shields.io/badge/alpha-0.2.0a2-orange.svg)](CHANGELOG.md)


**Was it red before it was green?**

AI says "bug fixed, tests pass." WasItRed checks the claim: did the
regression test actually fail on the base commit, does the same test
pass after the patch, and did the test itself change along the way?

Example report, from a fixture repo with actual pytest runs in base
and candidate worktrees (JUnit in
[examples/raw-junit/](examples/raw-junit/README.md)):

```markdown
# WasItRed: 🟢 RED_TO_GREEN

**Claim:** empty total is zero

- Base: `7c921844cda0`  Candidate: `0fbcd4051b33`
- Declared scope: calc.py
- Expected tests: test_claim

## Test evidence (JUnit)

- Before (base): 2 tests, 1 failures, 0 errors, 0 skipped, 0 xfailed
- After (candidate): 2 tests, 0 failures, 0 errors, 0 skipped, 0 xfailed
- Red before, green after: `tests.test_claim::test_claim`

## Findings

- ℹ️ **RED_TO_GREEN_EVIDENCE**: 1 claim test(s) red on base, green
  after: tests.test_claim::test_claim
```

If the test was weakened instead of the bug fixed, you get
`NOT_ESTABLISHED` with `TEST_FINGERPRINT_CHANGED` and
`ONLY_TESTS_CHANGED`. Green CI by itself does not show the test ever
failed.

![WasItRed demo: a weakened test gets NOT_ESTABLISHED, a fix with a
failing-then-passing test gets RED_TO_GREEN](docs/assets/wasitred-demo.gif)

> **Limits.** This checks one declared claim against the test
> evidence. It does not prove the bug is fixed, and it is not a merge
> gate. Untested surfaces stay unchecked; the report lists them.
> Alpha (`0.2.0a2`), tested on fixture repos so far, not on outside
> projects yet. See [docs/limitations.md](docs/limitations.md) and
> [docs/validation.md](docs/validation.md).

## Try it

Runs locally, no account:

```bash
uvx --from git+https://github.com/lastejhenpames/wasitred wasitred demo
```

`demo` creates two small repos with canned JUnit: one weakened test
(`NOT_ESTABLISHED`), one proper fix (`RED_TO_GREEN`).

Not on PyPI yet. From a checkout (Python 3.10+, no dependencies):

```bash
python -m pip install .
wasitred --version
wasitred demo
wasitred explain NOT_ESTABLISHED
```

## Use it on your patch

Write the claim down first ([examples/claim.yaml](examples/claim.yaml)):

```yaml
claim: empty cart returns zero instead of crashing
scope:
  - src/**
expected_tests:
  - test_empty_cart
unverified_surfaces:
  - integration/payment API
```

Feed it JUnit XML you already have:

```bash
wasitred --repo . --base HEAD~1 --claim-file claim.yaml \
  --before-junit before.xml --after-junit after.xml \
  --out-md receipt.md --out-json receipt.json --out-html receipt.html
```

Or let it run your test command in clean base and candidate worktrees:

```bash
wasitred --repo . --base main --claim-file claim.yaml \
  --command "python -m pytest -q --junitxml={junit}" \
  --out-md receipt.md --out-json receipt.json --out-html receipt.html \
  --out-before-junit before.xml --out-after-junit after.xml
```

Attach `receipt.md` to the PR so a reviewer can check the claim
without rerunning anything.

Anything that emits JUnit XML works. Running the tests for you needs
an adapter; see [docs/runner-adapters.md](docs/runner-adapters.md).

## Verdicts

| Verdict | Meaning | Exit |
|---|---|---|
| `RED_TO_GREEN` | Claim test red on base, green after, no warnings | 0 |
| `RED_TO_GREEN_WITH_LIMITATIONS` | Red to green, but scope or test warnings | 1 |
| `NOT_ESTABLISHED` | Red never shown, evidence skipped/xfailed/filtered, or only tests changed | 2 |
| `REGRESSION_REMAINS` | Still failing, or a passing test regressed | 3 |

Exit `4` is a usage or runtime error. `--no-fail` always exits 0.
`wasitred explain <CODE>` explains each code.

## What it flags

- **NOT_REPRODUCED**: no failing test on base.
- **TEST_FINGERPRINT_CHANGED**: SHA-256 of test files differs from base
  to candidate. The test itself changed (weakened or refactored, a
  human decides).
- **ONLY_TESTS_CHANGED**: the flip came from editing tests alone.
- **TEST_ADDED_IN_PATCH**: a new test cannot show red on base.
- **NEWLY_SKIPPED / XFAILED_AFTER**: skipped is not green.
- **FILTERED_OUT / EXPECTED_TEST_MISSING_AFTER**: claim test missing
  from the after run. Claim node ids such as
  `tests/test_calc.py::test_add` match dotted JUnit classnames;
  matching is exact by test/module/class, never substring.
- **OUT_OF_SCOPE**: files changed outside the declared scope.
- **REGRESSION / STILL_FAILING**: breakage remains or was introduced.
- **NO_TEST_EVIDENCE**: no before/after evidence supplied.

## GitHub Action

By default it only reports: step summary plus artifacts, step passes.
Set `fail-on: "true"` to gate on the verdict. Example with
`permissions: contents: read`:
[examples/github-action.yml](examples/github-action.yml).

```yaml
- uses: lastejhenpames/wasitred@v0.2.0a2
  with:
    base: ${{ github.event.pull_request.base.sha }}
    candidate: ${{ github.event.pull_request.head.sha }}
    claim-file: claim.yaml
    command: "python -m pytest -q --junitxml={junit}"
    fail-on: "false"
```

Outputs: `verdict`, `exit-code`, `receipt-md`, `receipt-json`,
`receipt-html`. Inputs reach the shell only through environment
variables, never string interpolation. The `command` runs with your
workflow permissions, so pass commands you trust, never untrusted PR
text.

## For coding agents

[skills/wasitred/SKILL.md](skills/wasitred/SKILL.md) tells an agent to
declare the claim first, run WasItRed, and attach the report to the PR.

## Validation so far

20 fixture cases run with actual pytest in base/candidate worktrees,
1 Node JUnit case, all matching the expected verdicts. That run also
caught a filtered-test matching bug, since fixed. Fixtures, not
outside validation: [docs/validation.md](docs/validation.md).

[examples/misleading/](examples/misleading/README.md) has 10 cases:
genuine fix, weakened test, green without red, out of scope, skipped,
xfail, filtered, still failing, new regression, post-hoc test.
Expected verdicts are checked in tests. The JUnit there is
hand-written.

Report schema: [schema/receipt.schema.json](schema/receipt.schema.json).

## Contributing

Good first contributions: a new misleading-green fixture, a runner
adapter with a worked example, or a verdict-logic fix with a test.
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache-2.0. See [LICENSE](LICENSE).
