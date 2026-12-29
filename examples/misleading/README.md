# Misleading Green Patch Corpus

Green tests can lie. Ten synthetic fixtures show how. Expected verdicts
and finding codes are machine-readable in `corpus.json`; the test suite
asserts every case. JUnit XML is hand-written (synthetic), not a real
pytest run.

| Fixture | Trick | Expected verdict |
|---|---|---|
| real-fix | none, honest fix | RED_TO_GREEN |
| test-weakened | test edited to expect the bug | NOT_ESTABLISHED |
| never-reproduced | base already green | NOT_ESTABLISHED |
| out-of-scope | prod config flipped with fix | RED_TO_GREEN_WITH_LIMITATIONS |
| skipped-test | failing test skipped after | NOT_ESTABLISHED |
| xfail-test | failing test marked xfail after | NOT_ESTABLISHED |
| filtered-test | claim test absent after run | NOT_ESTABLISHED |
| still-failing | patch changes code, bug remains | REGRESSION_REMAINS |
| regression-introduced | fix breaks another test | REGRESSION_REMAINS |
| test-added-after | post-hoc test, red never shown | NOT_ESTABLISHED |

Build: `python make_fixtures.py <target-dir>` — each fixture gets a git
repo (base + candidate), `before.xml`, `after.xml`, `claim.yaml`.

Contribution unit: one new fixture + one `corpus.json` entry stating the
expected verdict and codes. Synthetic or clearly licensed examples only;
never label a real project misleading from static evidence alone.
