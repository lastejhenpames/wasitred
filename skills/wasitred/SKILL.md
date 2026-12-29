---
name: wasitred
description: >-
  Before claiming a bug fix, prove the regression was red before it was
  green. Use when an AI or human patch claims to fix a bug, when
  reviewing an AI-generated PR, or when tests pass but nobody showed
  the failure first. Produces a claim-scoped WasItRed receipt; never
  call it proof of correctness.
---

# WasItRed: was it red before it was green?

Green tests can lie: the test was never red, the assertion was
weakened, the failing test got skipped or filtered, or only tests
changed. WasItRed checks the declared claim and emits a receipt a
reviewer can verify in under a minute.

## Workflow

1. **Declare the claim before executing anything.** Write `claim.yaml`:

   ```yaml
   claim: empty cart returns zero instead of crashing
   scope:
     - src/**
   expected_tests:
     - test_empty_cart
   unverified_surfaces:
     - integration/payment API
   ```

2. **Run WasItRed** (zero dependencies, Python 3.10+):

   ```bash
   uvx --from git+https://github.com/lastejhenpames/wasitred \
     wasitred --repo . --base <base-ref> --claim-file claim.yaml \
     --command "python -m pytest -q --junitxml={junit}" \
     --out-md receipt.md --out-json receipt.json
   ```

   Already have JUnit XML? Use `--before-junit` / `--after-junit`
   instead of `--command`. Any runner that emits JUnit works.

3. **Read the verdict honestly.**
   - `RED_TO_GREEN`: claim test red on base, green after, no warnings.
   - `RED_TO_GREEN_WITH_LIMITATIONS`: evidence plus warnings; read them.
   - `NOT_ESTABLISHED`: the claim was not demonstrated. Do not present
     the patch as a proven fix. Fix the evidence or the patch.
   - `REGRESSION_REMAINS`: still failing or newly broken. Keep working.
   - `wasitred explain <CODE>` defines every finding in plain words.

4. **Attach `receipt.md` to the PR** next to the claim. Keep raw
   before/after JUnit (`--out-before-junit`, `--out-after-junit`)
   when the claim matters.

## Rules

- Never weaken, skip, xfail, filter, or rename the claim test to reach
  green. WasItRed flags all of these; reviewers will see it.
- Never describe a receipt as proof, verification, or certification.
  It concerns only the declared claim and executed evidence.
- Declare scope and unverified surfaces honestly. A narrow claim with
  a clean receipt beats a broad claim with limitations.
- Only run `--command` values you trust, on repositories you trust;
  the command executes with your permissions.
- New here? `wasitred demo` shows a weakened test earning
  `NOT_ESTABLISHED` and an honest fix earning `RED_TO_GREEN`.
