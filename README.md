# WasItRed

**Was it red before it was green?**

AI says "bug fixed, tests pass." WasItRed asks for the receipt: was the
claimed regression test actually failing on the base commit, does the same
test pass after the patch, and did anyone move the referee on the way?

Here is a real receipt (purpose-built fixture, real pytest in base and
candidate git worktrees; raw JUnit in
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

And when the "fix" is really a weakened test, the receipt says so:
`NOT_ESTABLISHED`, with `TEST_FINGERPRINT_CHANGED` and
`ONLY_TESTS_CHANGED` findings. Green CI alone established nothing.

![WasItRed demo: a weakened test earns NOT_ESTABLISHED, an honest fix earns RED_TO_GREEN](docs/assets/wasitred-demo.gif)

> **Boundary, up front.** A receipt concerns only the declared claim and
> the executed evidence. It is **not** a correctness or security
> certification, not a merge gate, and not proof the bug is fixed.
> Untested surfaces stay unchecked, and the receipt lists them.
> This is an alpha (`0.2.0a1`): external repositories and a blinded
> reviewer study have not validated it yet. See
> [docs/limitations.md](docs/limitations.md) and
> [docs/validation.md](docs/validation.md).

## Try it in 60 seconds

No install, no account, nothing leaves your machine:

```bash
uvx --from git+https://github.com/lastejhenpames/wasitred wasitred demo
```

`demo` builds two tiny purpose-built repos (synthetic JUnit, labeled):
one where the test was weakened to expect the bug
(`NOT_ESTABLISHED`), one honest fix (`RED_TO_GREEN`).

Not on PyPI yet. From a checkout (Python 3.10+, zero dependencies):

```bash
python -m pip install .
wasitred --version
wasitred demo
wasitred explain NOT_ESTABLISHED
```

## Use it on a real patch

Declare the claim first, before execution
([examples/claim.yaml](examples/claim.yaml)):

```yaml
claim: empty cart returns zero instead of crashing
scope:
  - src/**
expected_tests:
  - test_empty_cart
unverified_surfaces:
  - integration/payment API
```

Then either feed it JUnit XML you already have:

```bash
wasitred --repo . --base HEAD~1 --claim-file claim.yaml \
  --before-junit before.xml --after-junit after.xml \
  --out-md receipt.md --out-json receipt.json --out-html receipt.html
```

or let it run your test command in clean base + candidate worktrees:

```bash
wasitred --repo . --base main --claim-file claim.yaml \
  --command "python -m pytest -q --junitxml={junit}" \
  --out-md receipt.md --out-json receipt.json --out-html receipt.html \
  --out-before-junit before.xml --out-after-junit after.xml
```

Attach `receipt.md` to the PR. That is the whole workflow: one declared
claim, one receipt a reviewer can check in under a minute.

## Verdicts

No "VERIFIED" headline. Green evidence is not proof.

| Verdict | Meaning | Exit |
|---|---|---|
| `RED_TO_GREEN` | Claim test red on base, green after, no warnings | 0 |
| `RED_TO_GREEN_WITH_LIMITATIONS` | Red-to-green, but scope/test warnings | 1 |
| `NOT_ESTABLISHED` | Red never shown, evidence skipped/xfailed/filtered, or only tests changed | 2 |
| `REGRESSION_REMAINS` | Still failing, or a passing test regressed | 3 |

Exit `4` is usage/runtime error. `--no-fail` always exits 0
(report-only). `wasitred explain <CODE>` explains every verdict and
finding in plain words.

## What it catches

- **NOT_REPRODUCED** - no failing test on base; green after means little.
- **TEST_FINGERPRINT_CHANGED** - SHA-256 of test files differs
  base to candidate; the referee may have been edited (weakened or
  refactored - a human decides).
- **ONLY_TESTS_CHANGED** - red-to-green flip from editing tests alone.
- **TEST_ADDED_IN_PATCH** - post-hoc test cannot show red on base.
- **NEWLY_SKIPPED / XFAILED_AFTER** - skip/xfail is not green evidence.
- **FILTERED_OUT / EXPECTED_TEST_MISSING_AFTER** - claim test absent from
  the after run (filtered, deselected, renamed, not collected). Matching
  is exact node/test-name, never substring.
- **OUT_OF_SCOPE** - files changed outside declared scope.
- **REGRESSION / STILL_FAILING** - breakage remains or was introduced.
- **NO_TEST_EVIDENCE** - no before/after evidence supplied.

## GitHub Action

Report-only by default: the receipt lands in the step summary and as
artifacts; the step passes unless you opt into `fail-on: "true"`.
Least-privilege example with `permissions: contents: read`:
[examples/github-action.yml](examples/github-action.yml).

```yaml
- uses: lastejhenpames/wasitred@v0.2.0a1
  with:
    base: ${{ github.event.pull_request.base.sha }}
    candidate: ${{ github.event.pull_request.head.sha }}
    claim-file: claim.yaml
    command: "python -m pytest -q --junitxml={junit}"
    fail-on: "false"
```

Outputs: `verdict`, `exit-code`, `receipt-md`, `receipt-json`,
`receipt-html`. Inputs reach the shell only through environment
variables, never string interpolation. The `command` you pass executes
with your workflow permissions: pass commands you trust, never
untrusted PR text.

## For coding agents

[skills/wasitred/SKILL.md](skills/wasitred/SKILL.md) is a drop-in agent
skill: declare the claim, run WasItRed, attach the receipt, never call
it proof. If your agent claims a fix, ask it one question:
*was it red?*

## Evidence and corpus

- **Real-execution validation:** 20 purpose-built Python cases with real
  pytest in base/candidate worktrees plus 1 real Node JUnit case,
  21/21 expectations matched, including a filtered-test bug found and
  fixed by that run. Fixtures, not external validation:
  [docs/validation.md](docs/validation.md).
- **Misleading Green Patch Corpus:**
  [examples/misleading/](examples/misleading/README.md) - 10 synthetic
  fixtures (genuine fix, weakened test, green-without-red, out-of-scope,
  skipped, xfail, filtered, still-failing, new regression, post-hoc
  test) with expected verdicts asserted by the test suite. Hand-written
  JUnit, labeled synthetic.
- **Receipt schema:** [schema/receipt.schema.json](schema/receipt.schema.json).
- **Runner boundary:** language-agnostic at the receipt layer (any JUnit
  XML), adapter-based for runners:
  [docs/runner-adapters.md](docs/runner-adapters.md).

## Contributing

The contribution unit is one misleading-green fixture, one runner
adapter with a real executed example, or one receipt-semantics fix with
a regression test. See [CONTRIBUTING.md](CONTRIBUTING.md). Honest
wording only: no "verified", "proof", or "certifies" claims.

## License

Apache-2.0. See [LICENSE](LICENSE).
