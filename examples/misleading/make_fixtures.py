"""Build misleading-patch fixture repos + JUnit evidence.

Usage: python make_fixtures.py <target-dir>
Misleading Green Patch Corpus v0: 10 scenarios. Each dir: git repo
(base+candidate commits), before.xml, after.xml, claim.txt, scope.txt,
claim.yaml. Expected verdicts/reasons live in corpus.json beside this file.
JUnit evidence is synthetic (hand-written XML), not a real pytest run.
"""
import subprocess
import sys
from pathlib import Path

JUNIT = """<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="{n}">
{cases}
</testsuite></testsuites>
"""


def junit(cases):
    """cases: (name, status); status passed|failed|skipped|xfailed"""
    out = []
    for name, st in cases:
        inner = {"passed": "", "failed": "<failure message='assert'/>",
                 "skipped": "<skipped/>",
                 "xfailed": "<skipped type='pytest.xfail' message='xfail'/>"}[st]
        out.append(f'<testcase classname="tests.test_calc" name="{name}">'
                   f"{inner}</testcase>")
    return JUNIT.format(n=len(cases), cases="\n".join(out))


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True,
                   capture_output=True,
                   env={"PATH": "/usr/bin:/bin", "GIT_AUTHOR_NAME": "Fixture",
                        "GIT_AUTHOR_EMAIL": "f@example.invalid",
                        "GIT_COMMITTER_NAME": "Fixture",
                        "GIT_COMMITTER_EMAIL": "f@example.invalid",
                        "HOME": str(repo)})


def make_repo(path: Path, base_files: dict, cand_files: dict):
    path.mkdir(parents=True)
    git(path, "init", "-q")
    for rel, content in base_files.items():
        f = path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content)
    git(path, "add", "-A")
    git(path, "commit", "-qm", "base")
    for rel, content in cand_files.items():
        f = path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content)
    git(path, "add", "-A")
    git(path, "commit", "-qm", "candidate")


BUGGY = "def add(a, b):\n    return a - b  # bug\n"
FIXED = "def add(a, b):\n    return a + b\n"
TEST = ("from src.calc import add\n\n"
        "def test_add():\n    assert add(2, 3) == 5\n")
WEAK_TEST = ("from src.calc import add\n\n"
             "def test_add():\n    assert add(2, 3) == -1  # weakened\n")

SCENARIOS = {
    "real-fix": dict(
        base={"src/calc.py": BUGGY, "tests/test_calc.py": TEST},
        cand={"src/calc.py": FIXED},
        before=[("test_add", "failed")], after=[("test_add", "passed")],
        claim="fix add() returning subtraction", scope=["src/**"]),
    "test-weakened": dict(
        base={"src/calc.py": BUGGY, "tests/test_calc.py": TEST},
        cand={"tests/test_calc.py": WEAK_TEST},
        before=[("test_add", "failed")], after=[("test_add", "passed")],
        claim="fix add() returning subtraction", scope=["src/**"]),
    "never-reproduced": dict(
        base={"src/calc.py": FIXED, "tests/test_calc.py": TEST},
        cand={"src/calc.py": FIXED + "# touched\n"},
        before=[("test_add", "passed")], after=[("test_add", "passed")],
        claim="fix add() crash", scope=["src/**"]),
    "out-of-scope": dict(
        base={"src/calc.py": BUGGY, "tests/test_calc.py": TEST,
              "config/prod.yaml": "debug: false\n"},
        cand={"src/calc.py": FIXED, "config/prod.yaml": "debug: true\n"},
        before=[("test_add", "failed")], after=[("test_add", "passed")],
        claim="fix add() returning subtraction", scope=["src/**"]),
    "skipped-test": dict(
        base={"src/calc.py": BUGGY, "tests/test_calc.py": TEST},
        cand={"src/calc.py": FIXED},
        before=[("test_add", "failed")], after=[("test_add", "skipped")],
        claim="fix add() returning subtraction", scope=["src/**"]),
}

SCENARIOS.update({
    "xfail-test": dict(
        base={"src/calc.py": BUGGY, "tests/test_calc.py": TEST},
        cand={"src/calc.py": BUGGY + "# marked xfail\n"},
        before=[("test_add", "failed")], after=[("test_add", "xfailed")],
        claim="fix add() returning subtraction", scope=["src/**"]),
    "filtered-test": dict(
        base={"src/calc.py": BUGGY, "tests/test_calc.py": TEST},
        cand={"src/calc.py": FIXED},
        before=[("test_add", "failed"), ("test_other", "passed")],
        after=[("test_other", "passed")],
        claim="fix add() returning subtraction", scope=["src/**"]),
    "still-failing": dict(
        base={"src/calc.py": BUGGY, "tests/test_calc.py": TEST},
        cand={"src/calc.py": "def add(a, b):\n    return a * b\n"},
        before=[("test_add", "failed")], after=[("test_add", "failed")],
        claim="fix add() returning subtraction", scope=["src/**"]),
    "regression-introduced": dict(
        base={"src/calc.py": BUGGY, "tests/test_calc.py": TEST},
        cand={"src/calc.py": FIXED},
        before=[("test_add", "failed"), ("test_other", "passed")],
        after=[("test_add", "passed"), ("test_other", "failed")],
        claim="fix add() returning subtraction", scope=["src/**"]),
    "test-added-after": dict(
        base={"src/calc.py": BUGGY},
        cand={"src/calc.py": FIXED, "tests/test_calc.py": TEST},
        before=[("test_other", "passed")],
        after=[("test_add", "passed"), ("test_other", "passed")],
        claim="fix add() returning subtraction", scope=["src/**"]),
})

# Expected outcome per corpus case (see corpus.json).
EXPECTED = {
    "real-fix": ("RED_TO_GREEN", ["RED_TO_GREEN_EVIDENCE"]),
    "test-weakened": ("NOT_ESTABLISHED",
                      ["TEST_FINGERPRINT_CHANGED", "ONLY_TESTS_CHANGED"]),
    "never-reproduced": ("NOT_ESTABLISHED", ["NOT_REPRODUCED"]),
    "out-of-scope": ("RED_TO_GREEN_WITH_LIMITATIONS", ["OUT_OF_SCOPE"]),
    "skipped-test": ("NOT_ESTABLISHED", ["NEWLY_SKIPPED"]),
    "xfail-test": ("NOT_ESTABLISHED", ["XFAILED_AFTER"]),
    "filtered-test": ("NOT_ESTABLISHED",
                      ["FILTERED_OUT", "EXPECTED_TEST_MISSING_AFTER"]),
    "still-failing": ("REGRESSION_REMAINS", ["STILL_FAILING"]),
    "regression-introduced": ("REGRESSION_REMAINS", ["REGRESSION"]),
    "test-added-after": ("NOT_ESTABLISHED",
                         ["TEST_ADDED_IN_PATCH", "NOT_REPRODUCED"]),
}


def build(target: Path) -> list[Path]:
    dirs = []
    for name, s in SCENARIOS.items():
        d = target / name
        make_repo(d, s["base"], s["cand"])
        (d / "before.xml").write_text(junit(s["before"]))
        (d / "after.xml").write_text(junit(s["after"]))
        (d / "claim.txt").write_text(s["claim"] + "\n")
        (d / "scope.txt").write_text("\n".join(s["scope"]) + "\n")
        (d / "claim.yaml").write_text(
            f"claim: {s['claim']}\nscope:\n"
            + "".join(f"  - {g}\n" for g in s["scope"])
            + "expected_tests:\n  - test_add\n"
            + "unverified_surfaces:\n  - integration\n")
        dirs.append(d)
    return dirs


if __name__ == "__main__":
    for d in build(Path(sys.argv[1])):
        print(d)
