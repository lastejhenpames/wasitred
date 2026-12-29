# Contributing to WasItRed

Alpha project. The most useful contributions, in order:

1. **Misleading-green fixtures** - a base/candidate pair where CI looks
   green but the claimed regression was never demonstrated (never red,
   weakened assertion, skip/xfail/filter hides failure, wrong test
   target, out-of-scope change, flaky evidence, partial fix,
   environment mismatch). Include claim file, expected verdict, and a
   short note on why ordinary CI misleads. Start from the
   "Misleading-green fixture" issue form.
2. **Runner adapters** - anything that produces JUnit XML WasItRed can
   ingest, with a real executed example (raw XML kept, hostnames and
   temp paths removed). See `docs/runner-adapters.md`.
3. **Receipt-semantics fixes** - cases where a verdict misleads, with a
   regression test.

Rules:

- Honest wording only. No "verified", "proof", "certifies", or
  "prevents bad code" claims in code, docs, or receipts. A receipt is
  claim-scoped evidence, not correctness or security certification.
- Fixtures you submit must be yours to license under Apache-2.0.
  Do not paste proprietary code, secrets, personal data, local
  hostnames, or absolute temp paths.
- Never label a real project misleading from static evidence alone;
  synthetic or clearly licensed examples only.
- Run the tests before proposing changes:

  ```bash
  python -m pip install .
  wasitred demo
  python -m unittest discover -s tests -v
  ```

- Keep the core stdlib-only and local-only: no network calls, no
  telemetry, no hosted service.

By contributing you agree your contribution is licensed under
Apache-2.0 (see `LICENSE`).
