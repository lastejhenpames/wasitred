import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "examples" / "misleading"))

import make_fixtures  # noqa: E402
from wasitred.core import (_matches, build_receipt, is_test_path,  # noqa: E402
                           load_claim_file, parse_junit,
                           render_html, render_markdown)


class FixtureCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="wasitred-test-")
        make_fixtures.build(Path(cls.tmp))

    def receipt(self, name, use_claim_file=True):
        d = Path(self.tmp) / name
        if use_claim_file:
            cf = load_claim_file(d / "claim.yaml")
            return build_receipt(
                d, "HEAD~1", "HEAD", cf["claim"], cf["scope"],
                parse_junit(d / "before.xml"), parse_junit(d / "after.xml"),
                expected_tests=cf["expected_tests"],
                unverified_surfaces=cf["unverified_surfaces"])
        return build_receipt(
            d, "HEAD~1", "HEAD",
            (d / "claim.txt").read_text().strip(),
            (d / "scope.txt").read_text().split(),
            parse_junit(d / "before.xml"), parse_junit(d / "after.xml"))

    def codes(self, r):
        return {f["code"] for f in r.findings}


class TestCorpus(FixtureCase):
    def test_all_ten_fixtures_match_corpus(self):
        corpus = json.loads(
            (ROOT / "examples/misleading/corpus.json").read_text())
        self.assertEqual(len(corpus["cases"]), 10)
        for case in corpus["cases"]:
            with self.subTest(case=case["id"]):
                r = self.receipt(case["id"])
                self.assertEqual(r.verdict, case["expected_verdict"])
                for code in case["expected_codes"]:
                    self.assertIn(code, self.codes(r))

    def test_no_verified_verdict_anywhere(self):
        for name in make_fixtures.SCENARIOS:
            r = self.receipt(name)
            self.assertNotIn("VERIFIED", r.verdict)
            self.assertNotIn("VERIFIED", render_markdown(r))
            self.assertIn("not a correctness", " ".join(r.limitations))

    def test_real_fix_fingerprint_preserved(self):
        r = self.receipt("real-fix")
        self.assertEqual(r.verdict, "RED_TO_GREEN")
        fp = r.test_fingerprints[0]
        self.assertTrue(fp["identity_preserved"])
        self.assertEqual(fp["base_sha256"], fp["candidate_sha256"])
        self.assertEqual(len(fp["base_sha256"]), 64)

    def test_weakened_fingerprint_changed(self):
        r = self.receipt("test-weakened")
        fp = r.test_fingerprints[0]
        self.assertFalse(fp["identity_preserved"])
        self.assertEqual(fp["change"], "changed")
        self.assertEqual(r.verdict, "NOT_ESTABLISHED")

    def test_added_test_fingerprint(self):
        r = self.receipt("test-added-after")
        self.assertEqual(r.test_fingerprints[0]["change"], "added")
        self.assertIsNone(r.test_fingerprints[0]["base_sha256"])


class TestJUnit(unittest.TestCase):
    def test_parse_skip_vs_xfail(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "x.xml"
            p.write_text(make_fixtures.junit(
                [("a", "passed"), ("b", "failed"), ("c", "skipped"),
                 ("d", "xfailed")]))
            j = parse_junit(p)
            self.assertEqual((j.tests, j.failures, j.skipped, j.xfailed),
                             (4, 1, 1, 1))
            self.assertEqual(j.cases["tests.test_calc::d"], "xfailed")


class TestExactMatching(unittest.TestCase):
    def test_expected_name_does_not_match_module_substring(self):
        # Real-execution gate bug: filtered claim test was masked because
        # "test_claim" is a substring of "tests.test_claim::test_other".
        self.assertFalse(_matches("tests.test_claim::test_other",
                                  ["test_claim"]))
        self.assertTrue(_matches("tests.test_claim::test_claim",
                                 ["test_claim"]))
        self.assertTrue(_matches("test::claim adds numbers",
                                 ["claim adds numbers"]))

    def test_claim_path_matches_junit_classname(self):
        # Real Action bug: claim files naturally use pytest node ids,
        # while JUnit reports dotted classnames.
        self.assertTrue(_matches(
            "tests.test_calc::test_add",
            ["tests/test_calc.py::test_add"]))
        self.assertTrue(_matches(
            "tests.test_calc::test_add",
            [r".\tests\test_calc.py::test_add"]))
        self.assertTrue(_matches(
            "tests.test_calc::test_add",
            ["tests.test_calc.test_add"]))
        self.assertTrue(_matches(
            "tests/test_calc.py::test_add",
            ["tests.test_calc::test_add"]))

    def test_classname_forms_match(self):
        cases = [
            # Class present in JUnit classname, omitted from claim.
            ("tests.test_calc.TestCalc::test_add",
             "tests/test_calc.py::test_add"),
            # Class present in claim node id, omitted from JUnit.
            ("tests.test_calc::test_add",
             "tests/test_calc.py::TestCalc::test_add"),
            # Class in both, spelled as node id vs dotted classname.
            ("tests.test_calc.TestCalc::test_add",
             "tests/test_calc.py::TestCalc::test_add"),
            # Class folded into the JUnit name / claim test segment.
            ("tests.test_calc::TestCalc.test_add",
             "tests/test_calc.py::test_add"),
            ("tests.test_calc.TestCalc::test_add",
             "tests/test_calc.py::TestCalc.test_add"),
            # Package omitted by the runner's classname.
            ("test_calc::test_add", "tests/test_calc.py::test_add"),
            ("test_calc.TestCalc::test_add",
             "tests/test_calc.py::test_add"),
        ]
        for junit_name, expected in cases:
            with self.subTest(junit_name=junit_name, expected=expected):
                self.assertTrue(_matches(junit_name, [expected]))

    def test_normalized_matching_stays_exact(self):
        cases = [
            ("tests.test_calc::test_other",
             "tests/test_calc.py::test_add"),
            ("tests.test_other::test_add",
             "tests/test_calc.py::test_add"),
            ("other.test_calc::test_add",
             "tests/test_calc.py::test_add"),
            ("tests.test_calc.OtherCalc::test_add",
             "tests/test_calc.py::TestCalc::test_add"),
            ("tests.test_claim::test_other", "test_claim"),
        ]
        for junit_name, expected in cases:
            with self.subTest(junit_name=junit_name, expected=expected):
                self.assertFalse(_matches(junit_name, [expected]))

    def test_non_python_test_paths(self):
        for p in ("calc.test.mjs", "calc.test.cjs", "calc.spec.ts",
                  "calc_test.go", "pkg/calc_test.go"):
            self.assertTrue(is_test_path(p), p)
        self.assertFalse(is_test_path("calc.mjs"))

    def test_synthetic_jest_junit_parses(self):
        d = ROOT / "examples/non-python-junit"
        before = parse_junit(d / "jest-synthetic-before.xml")
        after = parse_junit(d / "jest-synthetic-after.xml")
        self.assertEqual((before.tests, before.failures), (2, 1))
        self.assertEqual((after.tests, after.failures), (2, 0))
        self.assertEqual(after.cases["calc::claim adds numbers"], "passed")


class TestClaimFile(unittest.TestCase):
    def test_yaml_and_json(self):
        with tempfile.TemporaryDirectory() as t:
            y = Path(t) / "claim.yaml"
            y.write_text("claim: empty cart returns zero\nscope:\n"
                         "  - src/**\nexpected_tests: [test_empty]\n"
                         "unverified_surfaces:\n  - payment API\n")
            cf = load_claim_file(y)
            self.assertEqual(cf["claim"], "empty cart returns zero")
            self.assertEqual(cf["scope"], ["src/**"])
            self.assertEqual(cf["expected_tests"], ["test_empty"])
            j = Path(t) / "claim.json"
            j.write_text(json.dumps({"claim": "x", "scope": ["a/**"]}))
            self.assertEqual(load_claim_file(j)["scope"], ["a/**"])

    def test_example_claim_file(self):
        cf = load_claim_file(ROOT / "examples/claim.yaml")
        self.assertIn("test_empty_cart", cf["expected_tests"])


class TestHTML(FixtureCase):
    def test_html_receipt_escapes_and_states_limits(self):
        r = self.receipt("test-weakened")
        r.claim = "<script>alert(1)</script>"
        page = render_html(r)
        self.assertIn("WasItRed: NOT_ESTABLISHED", page)
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("not a correctness", page)
        self.assertIn("TEST_FINGERPRINT_CHANGED", page)


class TestCLI(FixtureCase):
    def run_cli(self, name, *extra, module="wasitred"):
        d = Path(self.tmp) / name
        return subprocess.run(
            [sys.executable, "-m", module, "--repo", str(d),
             "--base", "HEAD~1", "--claim-file", str(d / "claim.yaml"),
             "--before-junit", str(d / "before.xml"),
             "--after-junit", str(d / "after.xml"), *extra],
            capture_output=True, text=True,
            env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT / "src"),
                 "HOME": self.tmp})

    def test_cli_json_exit_and_html_out(self):
        with tempfile.TemporaryDirectory() as t:
            html_out = str(Path(t) / "receipt.html")
            r = self.run_cli("real-fix", "--format", "json",
                             "--out-html", html_out)
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["tool"], "WasItRed")
            self.assertEqual(data["verdict"], "RED_TO_GREEN")
            self.assertIn("RED_TO_GREEN", Path(html_out).read_text())

    def test_cli_weakened_exit_2(self):
        r = self.run_cli("test-weakened")
        self.assertIn("NOT_ESTABLISHED", r.stdout)
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_cli_command_worktrees_fake_junit(self):
        # Fake command writes JUnit by bug state (worktree path check).
        d = Path(self.tmp) / "real-fix"
        script = ("python3 -c \"import pathlib;"
                  "bug='a - b' in pathlib.Path('src/calc.py').read_text();"
                  "inner='<failure/>' if bug else '';"
                  "pathlib.Path('{junit}').write_text("
                  "'<testsuites><testsuite><testcase "
                  "classname=\\\"tests.test_calc\\\" "
                  "name=\\\"test_add\\\">'+inner+'</testcase></testsuite>"
                  "</testsuites>')\"")
        r = subprocess.run(
            [sys.executable, "-m", "wasitred", "--repo", str(d),
             "--base", "HEAD~1", "--claim-file", str(d / "claim.yaml"),
             "--command", script, "--format", "json"],
            capture_output=True, text=True,
            env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT / "src"),
                 "HOME": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["verdict"], "RED_TO_GREEN")
        self.assertEqual(data["before"]["failures"], 1)
        self.assertEqual(data["after"]["failures"], 0)

    def test_cli_copies_raw_junit_artifacts(self):
        with tempfile.TemporaryDirectory() as t:
            before = Path(t) / "raw" / "before.xml"
            after = Path(t) / "raw" / "after.xml"
            r = self.run_cli("real-fix",
                             "--out-before-junit", str(before),
                             "--out-after-junit", str(after))
            self.assertEqual(r.returncode, 0, r.stderr)
            d = Path(self.tmp) / "real-fix"
            self.assertEqual(before.read_bytes(),
                             (d / "before.xml").read_bytes())
            self.assertEqual(after.read_bytes(),
                             (d / "after.xml").read_bytes())

    def test_check_alias_still_runs(self):
        d = Path(self.tmp) / "real-fix"
        r = subprocess.run(
            [sys.executable, "-m", "wasitred", "check", "--repo", str(d),
             "--base", "HEAD~1", "--claim-file", str(d / "claim.yaml"),
             "--before-junit", str(d / "before.xml"),
             "--after-junit", str(d / "after.xml")],
            capture_output=True, text=True,
            env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT / "src"),
                 "HOME": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("RED_TO_GREEN", r.stdout)


class TestActionExample(unittest.TestCase):
    def test_action_files_present_and_honest(self):
        action = (ROOT / "action.yml").read_text()
        workflow = (ROOT / "examples/github-action.yml").read_text()
        self.assertIn("WasItRed", action)
        self.assertIn("claim-file", action)
        self.assertIn("fetch-depth: 0", workflow)
        self.assertNotIn("VERIFIED", action + workflow)
        self.assertIn("lastejhenpames/wasitred@v0.2.0a2", workflow)
        # A colon-space inside a plain YAML scalar echo breaks parsing
        # when the example is copied without the block scalar.
        self.assertIn('echo "WasItRed verdict=$VERDICT"', workflow)
        self.assertNotIn('echo "WasItRed verdict: $VERDICT"', workflow)

    def test_action_report_only_outputs_and_no_script_injection(self):
        action = (ROOT / "action.yml").read_text()
        workflow = (ROOT / "examples/github-action.yml").read_text()
        # Report-only default, outputs declared.
        self.assertIn('default: "false"', action)
        for out in ("verdict:", "exit-code:", "receipt-md:",
                    "receipt-json:", "receipt-html:"):
            self.assertIn(out, action)
        self.assertIn("GITHUB_OUTPUT", action)
        self.assertIn("permissions:", workflow)
        self.assertIn("contents: read", workflow)
        # Inputs reach shell only via env: no ${{ }} inside run blocks.
        in_run = False
        for line in action.splitlines():
            stripped = line.strip()
            if stripped.startswith("run:"):
                in_run = True
                self.assertNotIn("${{", line)
                continue
            if in_run:
                if stripped and not line.startswith((" ", "\t")):
                    in_run = False
                elif stripped.startswith("- ") or stripped.endswith(":") \
                        and not line.startswith("          "):
                    in_run = False
                if in_run:
                    self.assertNotIn("${{", line, line)
        self.assertIn("WASITRED_COMMAND: ${{ inputs.command }}", action)


class TestDemoExplainVersion(unittest.TestCase):
    def run_plain(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "wasitred", *args],
            capture_output=True, text=True,
            env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT / "src"),
                 "HOME": tempfile.gettempdir()})

    def test_version(self):
        r = self.run_plain("--version")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("wasitred 0.2.0a2", r.stdout)

    def test_demo_shows_both_verdicts(self):
        r = self.run_plain("demo")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("NOT_ESTABLISHED", r.stdout)
        self.assertIn("RED_TO_GREEN", r.stdout)
        self.assertIn("ONLY_TESTS_CHANGED", r.stdout)
        self.assertIn("synthetic JUnit", r.stdout)
        self.assertIn("not a correctness", r.stdout)

    def test_explain_topic_and_index_and_unknown(self):
        r = self.run_plain("explain", "NOT_ESTABLISHED")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("never", r.stdout)
        r = self.run_plain("explain")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FILTERED_OUT", r.stdout)
        r = self.run_plain("explain", "nope")
        self.assertEqual(r.returncode, 4)

    def test_help_mentions_demo_and_boundary(self):
        r = self.run_plain("--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("demo", r.stdout)
        self.assertIn("not proof", r.stdout)


if __name__ == "__main__":
    unittest.main()
