"""WasItRed CLI - was it red before it was green?

Examples:
  wasitred demo
  wasitred explain NOT_ESTABLISHED
  wasitred --repo . --base HEAD~1 --claim-file claim.yaml \
      --before-junit before.xml --after-junit after.xml --out-html receipt.html
  wasitred --repo . --base main --claim "fix crash on empty input" \
      --scope "src/**" --expected-test test_empty \
      --command "python -m pytest -q --junitxml={junit}"

A receipt is claim-scoped evidence, not proof of correctness or security.
"""
from __future__ import annotations
import argparse, shutil, subprocess, sys, tempfile
from pathlib import Path
from . import __version__
from .core import (build_receipt, load_claim_file, parse_junit, render_html,
                   render_json, render_markdown, resolve_ref, _git)

EXIT = {"RED_TO_GREEN": 0, "RED_TO_GREEN_WITH_LIMITATIONS": 1,
        "NOT_ESTABLISHED": 2, "REGRESSION_REMAINS": 3}

EXPLAIN = {
    "RED_TO_GREEN": "The declared claim test was red on the base and green "
        "on the candidate, with no warnings. Evidence for the declared "
        "claim only; not proof the patch is correct or secure.",
    "RED_TO_GREEN_WITH_LIMITATIONS": "Red-to-green evidence exists, but "
        "warnings apply (for example out-of-scope files or changed tests). "
        "Read the findings before trusting the claim.",
    "NOT_ESTABLISHED": "The claim was not demonstrated: the test was never "
        "shown red, was skipped/xfailed/filtered, only tests changed, or "
        "evidence is missing. Green CI alone established nothing here.",
    "REGRESSION_REMAINS": "Tests that failed on the base still fail, or a "
        "previously passing test now fails.",
    "NOT_REPRODUCED": "No failing test on the base. If it was never red, "
        "green after the patch establishes little.",
    "TEST_FINGERPRINT_CHANGED": "A test file's SHA-256 changed between base "
        "and candidate. The referee may have been weakened, or legitimately "
        "refactored; a human decides.",
    "ONLY_TESTS_CHANGED": "Only test files changed. Flipping the referee "
        "does not establish the claimed fix.",
    "TEST_ADDED_IN_PATCH": "The test arrived with the patch, so it cannot "
        "by itself show red on the base.",
    "NEWLY_SKIPPED": "A test that ran before is skipped after. A skip is "
        "not green evidence.",
    "XFAILED_AFTER": "The test is marked expected-to-fail after the patch. "
        "That is not green evidence.",
    "FILTERED_OUT": "A test present in the before run is absent after "
        "(filtered, deselected, renamed, or not collected).",
    "EXPECTED_TEST_MISSING_AFTER": "A claim expected test is absent from "
        "the after run, so its green was never shown.",
    "EXPECTED_TEST_MISSING_BEFORE": "A claim expected test is absent from "
        "the before run, so its red was never shown.",
    "OUT_OF_SCOPE": "Files changed outside the declared scope patterns.",
    "REGRESSION": "A previously passing test now fails.",
    "STILL_FAILING": "A test failing on the base still fails after.",
    "NO_TEST_EVIDENCE": "No before/after test evidence was supplied.",
    "EMPTY_PATCH": "No files changed between base and candidate.",
}


def run_in_worktree(repo, ref, command, timeout):
    tmp = Path(tempfile.mkdtemp(prefix="wasitred-"))
    wt, junit = tmp / "wt", tmp / "junit.xml"
    _git(repo, "worktree", "add", "--detach", str(wt), ref)
    try:
        cmd = command.replace("{junit}", str(junit))
        r = subprocess.run(cmd, shell=True, cwd=wt, capture_output=True,
                           text=True, timeout=timeout)
        print(f"[wasitred] {ref[:12]} command exit {r.returncode}",
              file=sys.stderr)
        tail = (r.stdout + r.stderr)[-2000:]
        if tail.strip():
            print(tail, file=sys.stderr)
        if not junit.exists():
            raise RuntimeError(f"command produced no JUnit file: {cmd}")
        keep = Path(tempfile.mktemp(prefix="wasitred-junit-", suffix=".xml"))
        keep.write_bytes(junit.read_bytes())
        return keep
    finally:
        subprocess.run(["git", "-C", str(repo), "worktree", "remove",
                        "--force", str(wt)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def _demo_repo(root, weakened):
    """Tiny purpose-built repo; JUnit is synthetic and labeled as such."""
    root.mkdir(parents=True)
    def git(*a):
        subprocess.run(["git", "-C", str(root), *a], check=True,
                       capture_output=True, text=True)
    git("init", "-q")
    git("config", "user.email", "demo@wasitred.invalid")
    git("config", "user.name", "WasItRed demo")
    (root / "calc.py").write_text("def total(items):\n    return sum(items) - 1\n")
    (root / "tests").mkdir()
    (root / "tests/test_claim.py").write_text(
        "from calc import total\n\ndef test_claim():\n"
        "    assert total([]) == 0\n")
    git("add", "-A"); git("commit", "-qm", "base: empty total is -1")
    if weakened:
        (root / "tests/test_claim.py").write_text(
            "from calc import total\n\ndef test_claim():\n"
            "    assert total([]) == -1  # weakened to expect the bug\n")
        git("add", "-A"); git("commit", "-qm", "candidate: weaken the test")
    else:
        (root / "calc.py").write_text(
            "def total(items):\n    return sum(items)\n")
        git("add", "-A"); git("commit", "-qm", "candidate: fix empty total")
    def junit(failed):
        inner = "<failure message='assert -1 == 0'/>" if failed else ""
        p = root / ("before.xml" if failed else "after.xml")
        p.write_text("<testsuites><testsuite>"
                     "<testcase classname='tests.test_claim' "
                     f"name='test_claim'>{inner}</testcase>"
                     "</testsuite></testsuites>")
        return p
    return junit(True), junit(False)


def demo():
    print("WasItRed demo - two purpose-built cases, synthetic JUnit, "
          "real git history.\n")
    with tempfile.TemporaryDirectory(prefix="wasitred-demo-") as t:
        for label, weakened in (("1) AI 'fixes' it by weakening the test",
                                 True),
                                ("2) An honest fix", False)):
            repo = Path(t) / ("weakened" if weakened else "honest")
            before, after = _demo_repo(repo, weakened)
            r = build_receipt(repo, "HEAD~1", "HEAD",
                              "empty total is zero", ["calc.py"],
                              parse_junit(before), parse_junit(after),
                              expected_tests=["test_claim"],
                              unverified_surfaces=["everything outside "
                                                   "this demo"])
            print(f"== {label} ==\n")
            print(render_markdown(r))
    print("Next: declare a claim for your own patch (examples/claim.yaml), "
          "then run `wasitred --help`.")
    return 0


def explain(topic=None):
    if topic:
        key = topic.strip().upper().replace("-", "_")
        if key not in EXPLAIN:
            print(f"wasitred: unknown topic {topic!r}. Known topics: "
                  + ", ".join(sorted(EXPLAIN)), file=sys.stderr)
            return 4
        print(f"{key}\n\n{EXPLAIN[key]}")
        return 0
    print("WasItRed verdicts and findings - `wasitred explain <CODE>`\n")
    for k in sorted(EXPLAIN):
        print(f"- {k}: {EXPLAIN[k].split('. ')[0]}.")
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "demo":
        return demo()
    if argv and argv[0] == "explain":
        return explain(argv[1] if len(argv) > 1 else None)
    if argv and argv[0] == "check":
        argv = argv[1:]
    p = argparse.ArgumentParser(
        prog="wasitred", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Subcommands: `wasitred demo` (60-second tour), "
               "`wasitred explain [CODE]` (verdict/finding meanings). "
               "Exit codes: 0 RED_TO_GREEN, 1 WITH_LIMITATIONS, "
               "2 NOT_ESTABLISHED, 3 REGRESSION_REMAINS, 4 usage/runtime.")
    p.add_argument("--version", action="version",
                   version=f"wasitred {__version__}")
    p.add_argument("--repo", default=".")
    p.add_argument("--base", required=True,
                   help="base git ref (before the patch)")
    p.add_argument("--candidate", default="HEAD",
                   help="candidate git ref (default HEAD)")
    p.add_argument("--claim", help="declared claim (or use --claim-file)")
    p.add_argument("--claim-file", help="JSON/YAML claim file: claim, scope, "
                                        "expected_tests, unverified_surfaces, command")
    p.add_argument("--scope", action="append", default=[])
    p.add_argument("--expected-test", action="append", default=[])
    p.add_argument("--unverified-surface", action="append", default=[])
    p.add_argument("--before-junit")
    p.add_argument("--after-junit")
    p.add_argument("--command", help="run in clean base+candidate worktrees; "
                                     "{junit} = JUnit XML path")
    p.add_argument("--before-command")
    p.add_argument("--after-command")
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--format", choices=["md", "json", "html"], default="md")
    p.add_argument("--out-md")
    p.add_argument("--out-json")
    p.add_argument("--out-html")
    p.add_argument("--out-before-junit",
                   help="copy raw before-run JUnit XML here")
    p.add_argument("--out-after-junit",
                   help="copy raw after-run JUnit XML here")
    p.add_argument("--no-fail", action="store_true",
                   help="report only: always exit 0")
    a = p.parse_args(argv)

    claim, scope = a.claim or "", list(a.scope)
    expected, unverified, command = list(a.expected_test), \
        list(a.unverified_surface), a.command
    if a.claim_file:
        try:
            cf = load_claim_file(a.claim_file)
        except (OSError, ValueError) as e:
            print(f"wasitred: claim file: {e}", file=sys.stderr)
            return 4
        claim = claim or cf["claim"]
        scope = scope or cf["scope"]
        expected = expected or cf["expected_tests"]
        unverified = unverified or cf["unverified_surfaces"]
        command = command or cf["command"]
    if not claim:
        p.error("--claim or --claim-file with a claim is required")

    repo = Path(a.repo).resolve()
    before = after = None
    try:
        base_sha = resolve_ref(repo, a.base)
        cand_sha = resolve_ref(repo, a.candidate)
        bcmd, acmd = a.before_command or command, a.after_command or command
        before_path = a.before_junit or (
            run_in_worktree(repo, base_sha, bcmd, a.timeout) if bcmd else None)
        after_path = a.after_junit or (
            run_in_worktree(repo, cand_sha, acmd, a.timeout) if acmd else None)
        if before_path:
            before = parse_junit(before_path)
            if a.out_before_junit:
                Path(a.out_before_junit).parent.mkdir(parents=True,
                                                      exist_ok=True)
                shutil.copyfile(before_path, a.out_before_junit)
        if after_path:
            after = parse_junit(after_path)
            if a.out_after_junit:
                Path(a.out_after_junit).parent.mkdir(parents=True,
                                                     exist_ok=True)
                shutil.copyfile(after_path, a.out_after_junit)
        receipt_command = command or (
            f"before: {bcmd} | after: {acmd}" if bcmd or acmd else None)
        receipt = build_receipt(repo, a.base, a.candidate, claim, scope,
                                before, after, expected_tests=expected,
                                unverified_surfaces=unverified,
                                command=receipt_command)
    except (RuntimeError, FileNotFoundError) as e:
        print(f"wasitred: {e}", file=sys.stderr)
        return 4

    outputs = {"md": render_markdown(receipt), "json": render_json(receipt),
               "html": render_html(receipt)}
    for path, fmt in ((a.out_md, "md"), (a.out_json, "json"),
                      (a.out_html, "html")):
        if path:
            Path(path).write_text(outputs[fmt])
    print(outputs[a.format])
    return 0 if a.no_fail else EXIT[receipt.verdict]


if __name__ == "__main__":
    raise SystemExit(main())
