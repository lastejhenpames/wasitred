# Runner adapters

WasItRed is language-agnostic at the receipt layer and adapter-based
for runners. The receipt layer ingests JUnit XML; producing that XML
is your test command's job.

## Contract

Your command runs in a clean base worktree and a clean candidate
worktree. It must write JUnit XML to the path substituted for
`{junit}`:

```bash
wasitred --repo . --base main --claim-file claim.yaml \
  --command "<your test command> --junitxml={junit}"
```

Or skip `--command` and pass existing XML with `--before-junit` /
`--after-junit`.

## Known shapes

- **pytest** (executed, real): `python -m pytest -q --junitxml={junit}`.
  Xfails are detected via `type="pytest.xfail"`.
- **Node built-in runner** (executed, real):
  `node --test --test-reporter=junit --test-reporter-destination={junit}`.
- **Jest** (synthetic example only, not executed): a JUnit reporter
  such as jest-junit emitting the shape in
  `examples/non-python-junit/`.
- **Go** (not executed): `go test` plus a JUnit converter such as
  go-junit-report would feed the same layer.

## Contributing an adapter

Use the "Runner adapter" issue form. Include the exact command, one
real executed before/after XML pair (remove hostnames, timestamps,
and absolute paths first), and note how skips/xfails are marked.
Synthetic XML must be labeled synthetic.
