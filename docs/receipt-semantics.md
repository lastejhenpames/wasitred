# Receipt semantics

One claim in, one receipt out. The receipt answers exactly one
question: *was the declared regression red on the base and green on
the candidate, with the same referee?*

- **Claim** - declared before execution in a claim file: the claim
  text, scope patterns, expected tests, unverified surfaces.
- **Base / candidate** - resolved commit SHAs, shown truncated in
  Markdown, full in JSON.
- **Changed files** - `git diff --name-status` base to candidate,
  each flagged test/non-test and in/out of declared scope.
- **Test fingerprints** - SHA-256 of every test file at base and
  candidate; `identity_preserved` is true only when both exist and
  match.
- **Test evidence** - before/after JUnit counts and per-case status;
  transitions (fixed, regressed, still failing, newly skipped,
  xfailed after, filtered out, expected missing).
- **Findings** - severity (`info`/`warning`/`failure`), stable code,
  plain message. `wasitred explain <CODE>` defines each one.
- **Verdict** - one of `RED_TO_GREEN`,
  `RED_TO_GREEN_WITH_LIMITATIONS`, `NOT_ESTABLISHED`,
  `REGRESSION_REMAINS`. There is deliberately no VERIFIED verdict.
- **Limitations** - always includes: "This verdict concerns only the
  declared claim and executed evidence. It is not a correctness or
  security certification." Plus unchecked surfaces and declared
  unverified surfaces.
- **Environment** - Python version, platform, command, evidence
  format. Review before sharing publicly.

Machine-readable shape: `schema/receipt.schema.json`.
