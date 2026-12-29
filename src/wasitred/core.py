"""WasItRed core: claim-scoped regression evidence receipts.

Stdlib only. Local only. Records whether a declared regression was red on
base and green after the patch, and what remains unchecked. Never proves
correctness or security.
"""
from __future__ import annotations
import fnmatch, hashlib, html, json, platform, subprocess, sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, asdict
from pathlib import Path

TEST_PATTERNS = ["tests/*", "test/*", "*/tests/*", "*/test/*", "test_*.py",
                 "*/test_*.py", "*_test.py", "*/conftest.py", "conftest.py",
                 "*.spec.ts", "*.spec.js", "*.spec.mjs", "*.spec.cjs",
                 "*.test.ts", "*.test.js", "*.test.mjs", "*.test.cjs",
                 "*_test.go", "*/*_test.go"]
VERDICTS = ("RED_TO_GREEN", "RED_TO_GREEN_WITH_LIMITATIONS",
            "NOT_ESTABLISHED", "REGRESSION_REMAINS")
MANDATORY = ("This verdict concerns only the declared claim and executed "
             "evidence. It is not a correctness or security certification.")


def _git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args],
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def _git_bytes(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args],
                       capture_output=True, timeout=60)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed")
    return r.stdout


def resolve_ref(repo, ref):
    return _git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}").strip()


def is_test_path(path):
    return any(fnmatch.fnmatch(path, p) for p in TEST_PATTERNS)


@dataclass
class ChangedFile:
    status: str
    path: str
    is_test: bool
    in_scope: bool | None


def changed_files(repo, base, candidate, scope):
    files = []
    for line in _git(repo, "diff", "--name-status", base, candidate).splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status, path = parts[0], parts[-1]
        in_scope = None
        if scope:
            in_scope = any(fnmatch.fnmatch(path, p)
                           or path == p.rstrip("/")
                           or path.startswith(p.rstrip("/") + "/")
                           for p in scope)
        files.append(ChangedFile(status, path, is_test_path(path), in_scope))
    return files


def test_fingerprints(repo, base, candidate):
    """SHA-256 of every test file at base/candidate (transplant check)."""
    def hashes(ref):
        return {n: hashlib.sha256(_git_bytes(repo, "show", f"{ref}:{n}")).hexdigest()
                for n in _git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()
                if is_test_path(n)}
    b, c = hashes(base), hashes(candidate)
    return [{"path": p, "base_sha256": b.get(p),
             "candidate_sha256": c.get(p),
             "identity_preserved": b.get(p) is not None and b.get(p) == c.get(p),
             "change": ("unchanged" if b.get(p) == c.get(p) else
                        "added" if p not in b else
                        "removed" if p not in c else "changed")}
            for p in sorted(set(b) | set(c))]


@dataclass
class JUnitResult:
    tests: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0
    xfailed: int = 0
    cases: dict = field(default_factory=dict)
    details: dict = field(default_factory=dict)

    @property
    def bad(self):
        return self.failures + self.errors


def parse_junit(path):
    """JUnit XML; pytest xfail = <skipped type="pytest.xfail">.

    Filtered/deselected tests are absent from JUnit; detected by comparing
    case names before/after and against claim expected_tests.
    """
    res = JUnitResult()
    for case in ET.parse(path).getroot().iter("testcase"):
        name = f"{case.get('classname','')}::{case.get('name','')}".strip(":")
        status, kind, message = "passed", "", ""
        for child in case:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag in ("failure", "error", "skipped"):
                kind, message = child.get("type", "") or "", child.get("message", "") or ""
                low = (kind + " " + message).lower()
                if tag == "skipped" and "xfail" in low:
                    status = "xfailed"
                elif tag == "skipped":
                    status = "skipped"
                elif tag == "failure":
                    status = "failed"
                    if "xpass" in low:
                        kind = kind or "xpass"
                else:
                    status = "error"
        res.cases[name] = status
        res.details[name] = {"status": status, "kind": kind,
                             "message": message, "time": case.get("time", "")}
        res.tests += 1
        if status == "failed":
            res.failures += 1
        elif status == "error":
            res.errors += 1
        elif status == "skipped":
            res.skipped += 1
        elif status == "xfailed":
            res.xfailed += 1
    return res


@dataclass
class Finding:
    severity: str
    code: str
    message: str


@dataclass
class Receipt:
    tool: str
    claim: str
    base: str
    candidate: str
    scope: list
    expected_tests: list
    changed: list
    test_fingerprints: list
    before: dict | None
    after: dict | None
    transitions: dict
    findings: list
    verdict: str
    limitations: list
    unverified_surfaces: list
    environment: dict

    def to_dict(self):
        return asdict(self)


def _summary(j):
    if j is None:
        return None
    return {"tests": j.tests, "failures": j.failures, "errors": j.errors,
            "skipped": j.skipped, "xfailed": j.xfailed,
            "cases": dict(sorted(j.cases.items()))}


def _class_like(component):
    return bool(component) and component[0].isupper()


def _split_test_id(value):
    """Return (head components, test name) for claim/JUnit identities.

    Claims commonly use pytest node ids such as
    ``tests/test_calc.py::test_add`` or
    ``tests/test_calc.py::TestCalc::test_add``. JUnit instead reports a
    dotted classname, for example ``tests.test_calc::test_add`` or
    ``tests.test_calc.TestCalc::test_add``. Normalize separators and the
    ``.py`` suffix so those spellings identify the same test. A bare
    ``test_add`` remains a bare test name.
    """
    text = str(value).strip().strip("'\"").replace("\\", "/")
    parts = [p.strip() for p in text.split("::") if p.strip()]
    if not parts:
        return (), ""
    if len(parts) == 1:
        # Dotted form without ::, e.g. tests.test_calc.test_add. Only
        # split when the final component is plainly a test function;
        # otherwise this is a bare test name (which may contain dots in
        # non-Python runners).
        head, dot, test = parts[0].rpartition(".")
        if dot and head and (test.startswith("test_")
                             or test.startswith("test")):
            parts = [head, test]
        else:
            return (), parts[0]

    test = parts[-1]
    head_parts = parts[:-1]
    # Some runners put ClassName.test_name in the JUnit name attribute,
    # and users sometimes write the same form in a claim.
    class_name, dot, method = test.rpartition(".")
    if dot and _class_like(class_name.rsplit(".", 1)[-1]) \
            and (method.startswith("test_") or method.startswith("test")):
        head_parts.append(class_name)
        test = method

    components = []
    for part in head_parts:
        part = part.strip().strip("/")
        if part.startswith("./"):
            part = part[2:]
        if part.endswith(".py"):
            part = part[:-3]
        components.extend(c for c in part.replace("/", ".").split(".")
                          if c and c != ".")
    if components and components[-1] == "__init__":
        components.pop()
    return tuple(components), test


def _heads_match(actual, expected):
    """Component-boundary head match, allowing omitted package/class.

    JUnit classnames vary with rootdir/package layout: the same file can
    appear as ``test_calc``, ``tests.test_calc``, or
    ``tests.test_calc.TestCalc``. Allow one head to be a suffix of the
    other, and allow a trailing class component to be present on only
    one side. Differing explicit classes never match.
    """
    if not actual or not expected:
        return True

    def suffix(short, long):
        return len(short) <= len(long) and long[-len(short):] == short

    if suffix(actual, expected) or suffix(expected, actual):
        return True

    def split_classes(head):
        core = list(head)
        classes = []
        while core and _class_like(core[-1]):
            classes.append(core.pop())
        return tuple(core), tuple(reversed(classes))

    actual_core, actual_classes = split_classes(actual)
    expected_core, expected_classes = split_classes(expected)
    if actual_classes and expected_classes \
            and actual_classes != expected_classes:
        return False
    return bool(actual_core and expected_core
                and (suffix(actual_core, expected_core)
                     or suffix(expected_core, actual_core)))


def _matches(name, expected):
    # Exact test name plus normalized head only. Substring matching is
    # unsafe: expected "test_claim" must not match the different test
    # "tests.test_claim::test_other" via its module name.
    actual_head, actual_test = _split_test_id(name)
    for item in expected:
        expected_head, expected_test = _split_test_id(item)
        if actual_test == expected_test \
                and _heads_match(actual_head, expected_head):
            return True
    return False


def build_receipt(repo, base_ref, candidate_ref, claim, scope, before, after,
                  expected_tests=None, unverified_surfaces=None, command=None):
    expected_tests = expected_tests or []
    unverified_surfaces = unverified_surfaces or []
    base, cand = resolve_ref(repo, base_ref), resolve_ref(repo, candidate_ref)
    files = changed_files(repo, base, cand, scope)
    fps = test_fingerprints(repo, base, cand)
    findings = []

    def add(sev, code, msg):
        findings.append(Finding(sev, code, msg))

    oos = [f.path for f in files if f.in_scope is False]
    if oos:
        add("warning", "OUT_OF_SCOPE",
            f"{len(oos)} changed file(s) outside declared scope: " + ", ".join(oos))
    for change, code, msg in (
            ("changed", "TEST_FINGERPRINT_CHANGED",
             "Test file hash changed base->candidate; green may reflect a "
             "weakened or refactored test: "),
            ("added", "TEST_ADDED_IN_PATCH",
             "Test file(s) added only in candidate; cannot alone show red "
             "on base: "),
            ("removed", "TEST_REMOVED_IN_PATCH",
             "Test file(s) removed in candidate: ")):
        paths = [r["path"] for r in fps if r["change"] == change]
        if paths:
            add("warning", code, msg + ", ".join(paths))
    if not files:
        add("failure", "EMPTY_PATCH", "No files changed base->candidate.")

    tr = {k: [] for k in ("fixed", "regressed", "still_failing",
                          "newly_skipped", "skipped_after", "xfailed_after",
                          "filtered_out", "new_after",
                          "expected_missing_after", "expected_missing_before")}
    if before is not None and after is not None:
        for name, st in sorted(after.cases.items()):
            prev = before.cases.get(name)
            if prev in ("failed", "error") and st == "passed":
                tr["fixed"].append(name)
            elif prev == "passed" and st in ("failed", "error"):
                tr["regressed"].append(name)
            elif prev in ("failed", "error") and st in ("failed", "error"):
                tr["still_failing"].append(name)
            if st == "skipped":
                tr["skipped_after"].append(name)
                if prev in ("failed", "error", "passed"):
                    tr["newly_skipped"].append(name)
            if st == "xfailed":
                tr["xfailed_after"].append(name)
            if prev is None:
                tr["new_after"].append(name)
        tr["filtered_out"] = sorted(n for n in before.cases
                                    if n not in after.cases)
        for e in expected_tests:
            if not any(_matches(n, [e]) for n in after.cases):
                tr["expected_missing_after"].append(e)
            if not any(_matches(n, [e]) for n in before.cases):
                tr["expected_missing_before"].append(e)

    reproduced = bool(before and before.bad > 0)
    claim_fixed = [n for n in tr["fixed"]
                   if not expected_tests or _matches(n, expected_tests)]
    if before is None or after is None:
        add("warning", "NO_TEST_EVIDENCE",
            "No before/after test evidence; claim not established.")
    else:
        if not reproduced:
            add("warning", "NOT_REPRODUCED",
                "No failing test on base; bug never shown red, so green "
                "after establishes little.")
        if tr["regressed"]:
            add("failure", "REGRESSION", "Previously passing tests now "
                "fail: " + ", ".join(tr["regressed"]))
        if tr["still_failing"]:
            add("failure", "STILL_FAILING", "Tests failing on base still "
                "fail: " + ", ".join(tr["still_failing"]))
        if tr["newly_skipped"]:
            add("warning", "NEWLY_SKIPPED", "Skipped after, ran before: "
                + ", ".join(tr["newly_skipped"]))
        if tr["xfailed_after"]:
            add("warning", "XFAILED_AFTER", "Xfail after patch is not "
                "green evidence: " + ", ".join(tr["xfailed_after"]))
        if tr["filtered_out"]:
            add("warning", "FILTERED_OUT", "Present before, absent after "
                "(filtered/deselected/renamed/not collected): "
                + ", ".join(tr["filtered_out"]))
        if tr["expected_missing_after"]:
            add("warning", "EXPECTED_TEST_MISSING_AFTER",
                "Claim expected test(s) absent after: "
                + ", ".join(tr["expected_missing_after"]))
        if tr["expected_missing_before"]:
            add("warning", "EXPECTED_TEST_MISSING_BEFORE",
                "Claim expected test(s) absent before; red not shown: "
                + ", ".join(tr["expected_missing_before"]))
        if after.skipped:
            add("info", "SKIPPED_AFTER", f"{after.skipped} skipped after.")
        if claim_fixed:
            add("info", "RED_TO_GREEN_EVIDENCE",
                f"{len(claim_fixed)} claim test(s) red on base, green "
                "after: " + ", ".join(claim_fixed))

    only_tests = bool(files) and all(f.is_test for f in files)
    weak_names = tr["newly_skipped"] + tr["xfailed_after"] + tr["filtered_out"]
    weak = bool(tr["expected_missing_after"] or tr["expected_missing_before"]
                or (expected_tests and not claim_fixed)
                or any(_matches(n, expected_tests) for n in weak_names)
                or (not expected_tests and reproduced
                    and not tr["fixed"] and weak_names))
    if tr["regressed"] or tr["still_failing"]:
        verdict = "REGRESSION_REMAINS"
    elif (not files or before is None or after is None or not reproduced
          or not claim_fixed or weak or only_tests):
        verdict = "NOT_ESTABLISHED"
        if only_tests and claim_fixed:
            add("warning", "ONLY_TESTS_CHANGED",
                "Only test files changed; flipping the referee does not "
                "establish the claimed fix.")
    elif any(f.severity in ("warning", "failure") for f in findings):
        verdict = "RED_TO_GREEN_WITH_LIMITATIONS"
    else:
        verdict = "RED_TO_GREEN"

    limitations = [MANDATORY,
                   "Surfaces without executed tests (UI, performance, "
                   "security, other platforms) remain unchecked.",
                   (f"Scope judged against declared patterns: "
                    f"{', '.join(scope)}" if scope else
                    "No scope declared; out-of-scope cannot be flagged.")]
    if not expected_tests:
        limitations.append("No expected_tests declared; any red-to-green "
                           "test treated as claim evidence.")
    limitations += [f"Declared unverified surface: {s}"
                    for s in unverified_surfaces]
    return Receipt(
        tool="WasItRed", claim=claim, base=base, candidate=cand, scope=scope,
        expected_tests=expected_tests, changed=[asdict(f) for f in files],
        test_fingerprints=fps, before=_summary(before),
        after=_summary(after), transitions=tr,
        findings=[asdict(f) for f in findings], verdict=verdict,
        limitations=limitations, unverified_surfaces=unverified_surfaces,
        environment={"python": sys.version.split()[0],
                     "platform": platform.platform(), "command": command,
                     "evidence_format": "JUnit XML"})


def load_claim_file(path):
    """Claim file: JSON or small YAML subset (no dependencies).

    YAML supported: key: value, key: + indented '- item', inline [a, b].
    Keys: claim/text, scope, expected_tests, unverified_surfaces, command.
    """
    text = Path(path).read_text()
    if Path(path).suffix == ".json" or text.lstrip().startswith("{"):
        data = json.loads(text)
    else:
        data, current = {}, None
        for raw in text.splitlines():
            if not raw.strip() or raw.strip().startswith("#"):
                continue
            if raw[:1] in " \t" and raw.strip().startswith("- "):
                if current:
                    data.setdefault(current, []).append(
                        raw.strip()[2:].strip().strip("'\""))
                continue
            if ":" in raw:
                key, _, val = raw.partition(":")
                current, val = key.strip(), val.strip()
                if val.startswith("[") and val.endswith("]"):
                    data[current] = [v.strip().strip("'\"") for v in
                                     val[1:-1].split(",") if v.strip()]
                elif val:
                    data[current] = val.strip("'\"")
                else:
                    data[current] = []
    def as_list(v):
        return v if isinstance(v, list) else [v] if v else []
    return {"claim": data.get("claim") or data.get("text") or "",
            "scope": as_list(data.get("scope")),
            "expected_tests": as_list(data.get("expected_tests")),
            "unverified_surfaces": as_list(data.get("unverified_surfaces")),
            "command": data.get("command")}


_ICON = {"RED_TO_GREEN": "🟢", "RED_TO_GREEN_WITH_LIMITATIONS": "🟡",
         "NOT_ESTABLISHED": "❓", "REGRESSION_REMAINS": "🔴"}


def render_markdown(r):
    lines = [f"# WasItRed: {_ICON[r.verdict]} {r.verdict}", "",
             "> Was it red before it was green?", "",
             f"**Claim:** {r.claim}", "",
             f"- Base: `{r.base[:12]}`  Candidate: `{r.candidate[:12]}`",
             f"- Declared scope: {', '.join(r.scope) or '(none)'}",
             f"- Expected tests: {', '.join(r.expected_tests) or '(none declared)'}",
             "", "## Changed files", ""]
    lines += [f"- `{f['status']}` {f['path']}" + (
        " (" + ", ".join((["test"] if f["is_test"] else [])
                         + (["OUT OF SCOPE"] if f["in_scope"] is False
                            else [])) + ")"
        if f["is_test"] or f["in_scope"] is False else "")
        for f in r.changed] or ["- (none)"]
    lines += ["", "## Test fingerprints (SHA-256)", ""]
    lines += [f"- {fp['path']}: {fp['change']}, identity preserved: "
              f"{'YES' if fp['identity_preserved'] else 'NO'} "
              f"(base `{(fp['base_sha256'] or '-')[:12]}`, candidate "
              f"`{(fp['candidate_sha256'] or '-')[:12]}`)"
              for fp in r.test_fingerprints] or ["- (no test files found)"]
    lines += ["", "## Test evidence (JUnit)", ""]
    for label, s in (("Before (base)", r.before),
                     ("After (candidate)", r.after)):
        lines.append(f"- {label}: not supplied" if s is None else
                     f"- {label}: {s['tests']} tests, {s['failures']} "
                     f"failures, {s['errors']} errors, {s['skipped']} "
                     f"skipped, {s['xfailed']} xfailed")
    for key, label in (("fixed", "Red before, green after"),
                       ("regressed", "Regressed"),
                       ("still_failing", "Still failing"),
                       ("newly_skipped", "Newly skipped"),
                       ("xfailed_after", "Xfailed after"),
                       ("filtered_out", "Filtered out / absent after"),
                       ("expected_missing_after", "Expected missing after")):
        if r.transitions.get(key):
            lines.append(f"- {label}: " + ", ".join(
                f"`{n}`" for n in r.transitions[key]))
    sev = {"info": "ℹ️", "warning": "⚠️", "failure": "❌"}
    lines += ["", "## Findings", ""]
    lines += [f"- {sev[f['severity']]} **{f['code']}**: {f['message']}"
              for f in r.findings] or ["- (none)"]
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in r.limitations]
    lines.append("")
    return "\n".join(lines)


def render_html(r):
    e = html.escape
    color = {"RED_TO_GREEN": "#137333",
             "RED_TO_GREEN_WITH_LIMITATIONS": "#b06000",
             "NOT_ESTABLISHED": "#5f6368",
             "REGRESSION_REMAINS": "#a50e0e"}[r.verdict]
    def rows(items, cells):
        return "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>"
                                        for c in cells(i)) + "</tr>"
                       for i in items) or '<tr><td colspan="4">(none)</td></tr>'
    def ev(label, s):
        return (f"<li>{e(label)}: not supplied</li>" if s is None else
                f"<li>{e(label)}: {s['tests']} tests, {s['failures']} "
                f"failures, {s['errors']} errors, {s['skipped']} skipped, "
                f"{s['xfailed']} xfailed</li>")
    trans = "".join(f"<li>{e(k)}: {e(', '.join(v))}</li>"
                    for k, v in r.transitions.items() if v) or "<li>(none)</li>"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>WasItRed receipt: {e(r.verdict)}</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:56rem;padding:0 1rem}}
.banner{{background:{color};color:#fff;padding:1rem;border-radius:.5rem}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;padding:.35rem;text-align:left}}
code{{background:#f1f3f4;padding:.1rem .3rem}}</style></head><body>
<div class="banner"><h1>WasItRed: {e(r.verdict)}</h1>
<p>Was it red before it was green?</p></div>
<p><strong>Claim:</strong> {e(r.claim)}</p>
<p>Base <code>{e(r.base[:12])}</code> &rarr; candidate <code>{e(r.candidate[:12])}</code><br>
Declared scope: {e(', '.join(r.scope) or '(none)')}<br>
Expected tests: {e(', '.join(r.expected_tests) or '(none declared)')}</p>
<h2>Test evidence</h2><ul>{ev('Before (base)', r.before)}{ev('After (candidate)', r.after)}</ul>
<h2>Transitions</h2><ul>{trans}</ul>
<h2>Findings</h2><table><tr><th>Severity</th><th>Code</th><th>Message</th></tr>
{rows(r.findings, lambda f: (f['severity'], f['code'], f['message']))}</table>
<h2>Changed files</h2><table><tr><th>Status</th><th>Path</th><th>Kind</th><th>Scope</th></tr>
{rows(r.changed, lambda f: (f['status'], f['path'], 'test' if f['is_test'] else '', 'OUT OF SCOPE' if f['in_scope'] is False else ''))}</table>
<h2>Test fingerprints (SHA-256)</h2><table><tr><th>Path</th><th>Change</th><th>Identity preserved</th><th>Base -&gt; candidate</th></tr>
{rows(r.test_fingerprints, lambda fp: (fp['path'], fp['change'], 'YES' if fp['identity_preserved'] else 'NO', f"{(fp['base_sha256'] or '-')[:12]} -> {(fp['candidate_sha256'] or '-')[:12]}"))}</table>
<h2>Limitations</h2><ul>{''.join(f'<li>{e(x)}</li>' for x in r.limitations)}</ul>
</body></html>
"""


def render_json(r):
    return json.dumps(r.to_dict(), indent=2) + "\n"
