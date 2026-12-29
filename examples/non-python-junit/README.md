# Non-Python JUnit adapter boundary

WasItRed is language-agnostic at the receipt layer: any runner that emits
JUnit XML can feed it, but runner support is adapter-based (the command
that produces the XML is yours).

Real executed example: The validation run (see `../../docs/validation.md`) case `n01-node-junit` ran
Node's built-in test runner with `--test-reporter=junit` in base/candidate
git worktrees. That is real non-Python execution, not synthetic.

Synthetic example in this folder: `jest-synthetic-before.xml` and
`jest-synthetic-after.xml` are hand-written Jest-style JUnit XML, clearly
synthetic, included only to show the shape a Jest JUnit reporter
(e.g. jest-junit) would produce. Jest was not executed for these files.
Go (`go test` + a JUnit converter such as go-junit-report) would feed the
same layer the same way; not executed here.
