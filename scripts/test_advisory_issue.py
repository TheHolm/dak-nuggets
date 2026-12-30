#!/usr/bin/env python3
"""Tests for advisory-issue.py and the weekly advisories workflow.

Run directly (`python3 scripts/test_advisory_issue.py`) or via
`python3 -m unittest scripts/test_advisory_issue.py`. Not wired into the
top-level Makefile, for the same reason as test_fetch_freebsd_deps.py:
`scripts/` is shared CI tooling, not one of the per-program `PROGRAMS`.

`advisory-issue.py` has a hyphen in its name, so it is loaded by file path.
The fixtures in `scripts/fixtures/` are real `cargo deny --format json check
advisories` reports (stderr of that command): `cargo-deny-findings.json` from
opencode-podman-status's lockfile as it was before the 0.4.1 security update
(three serde_json advisories and three yanked serde crates, exit status 1),
`cargo-deny-clean.json` from the fixed one (exit status 0). Neither contains
local paths or other machine details.
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _load_module():
    """Load advisory-issue.py as a module despite its hyphenated name."""
    path = os.path.join(HERE, "advisory-issue.py")
    spec = importlib.util.spec_from_file_location("advisory_issue", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = _load_module()


def fixture(name):
    """The text of a fixture report."""
    with open(os.path.join(HERE, "fixtures", name), encoding="utf-8") as f:
        return f.read()


FINDINGS = fixture("cargo-deny-findings.json")
CLEAN = fixture("cargo-deny-clean.json")


def diagnostic(**fields):
    """One cargo-deny error diagnostic line with the given `fields`."""
    return json.dumps({"type": "diagnostic", "fields": {"severity": "error", **fields}})


def summary(errors):
    """A cargo-deny summary line claiming `errors` advisory errors."""
    return json.dumps({"type": "summary", "fields": {"advisories": {"errors": errors}}})


def vulnerability(title="T", crate="serde_json", version="1.0.1", advisory_id="RUSTSEC-2026-0001"):
    """A vulnerability diagnostic line for a crate."""
    return diagnostic(
        code="vulnerability",
        advisory={"id": advisory_id, "title": title},
        graphs=[{"Krate": {"name": crate, "version": version}}],
        notes=["Solution: Upgrade to >=2.0.0 (try `cargo update -p x`)"],
    )


class ParseReportTests(unittest.TestCase):
    """parse_report turns a real report into findings, or refuses it."""

    def test_real_report_with_findings(self):
        found = m.combine(m.parse_report(FINDINGS, 1, "prog"))
        self.assertEqual(len(found), 6)
        self.assertEqual({f["program"] for f in found}, {"prog"})
        by_kind = {}
        for f in found:
            by_kind.setdefault(f["kind"], []).append(f)
        self.assertEqual(
            sorted(f["id"] for f in by_kind["vulnerability"]),
            ["RUSTSEC-2026-0649", "RUSTSEC-2026-0650", "RUSTSEC-2026-0659"],
        )
        self.assertEqual(
            sorted(f["crate"] for f in by_kind["yanked"]),
            ["serde", "serde_core", "serde_derive"],
        )
        for f in by_kind["yanked"]:
            self.assertEqual(f["fix"], "update to a version that is not yanked")
            self.assertEqual(f["version"], "1.0.229")
        fixes = {f["id"]: f["fix"] for f in by_kind["vulnerability"]}
        self.assertEqual(fixes["RUSTSEC-2026-0650"], "Upgrade to >=1.0.157")

    def test_real_clean_report(self):
        self.assertEqual(m.parse_report(CLEAN, 0, "prog"), [])

    def test_missing_summary_is_refused(self):
        with self.assertRaises(SystemExit) as ctx:
            m.parse_report("", 0, "prog")
        self.assertIn("no summary", str(ctx.exception))

    def test_failing_without_findings_is_refused(self):
        # E.g. the advisory database could not be fetched.
        with self.assertRaises(SystemExit) as ctx:
            m.parse_report(CLEAN, 1, "prog")
        self.assertIn("without findings", str(ctx.exception))

    def test_passing_with_findings_is_refused(self):
        with self.assertRaises(SystemExit):
            m.parse_report(FINDINGS, 0, "prog")

    def test_summary_count_mismatch_is_refused(self):
        text = "\n".join([vulnerability(), summary(2)])
        with self.assertRaises(SystemExit) as ctx:
            m.parse_report(text, 1, "prog")
        self.assertIn("counts 2 errors but 1", str(ctx.exception))

    def test_non_json_lines_and_warnings_are_ignored(self):
        text = "\n".join(
            [
                "not json",
                "[1, 2]",
                diagnostic(code="x") .replace('"error"', '"warning"'),
                vulnerability(),
                summary(1),
            ]
        )
        self.assertEqual(len(m.parse_report(text, 1, "prog")), 1)


class UnmaintainedTests(unittest.TestCase):
    """An unmaintained advisory is a finding like any other error.

    SYNTHETIC: the saved fixtures contain no unmaintained crate (the real
    tree was clean when `unmaintained = "all"` was set), so this report line
    is built by hand in the shape of the vulnerability ones, minus the
    `Solution:` note that unmaintained advisories do not carry.
    """

    def test_unmaintained_finding_is_kept_and_rendered(self):
        text = "\n".join(
            [
                diagnostic(
                    code="unmaintained",
                    advisory={"id": "RUSTSEC-2026-9999", "title": "foo is unmaintained"},
                    graphs=[{"Krate": {"name": "foo", "version": "0.3.1"}}],
                    notes=["ID: RUSTSEC-2026-9999"],
                ),
                summary(1),
            ]
        )
        (f,) = m.parse_report(text, 1, "prog")
        self.assertEqual((f["kind"], f["crate"], f["fix"]), ("unmaintained", "foo", "none known"))
        body = m.issue_body([f])
        self.assertIn("| `prog` | unmaintained |", body)
        self.assertIn("RUSTSEC-2026-9999", body)


class SanitisingTests(unittest.TestCase):
    """Nothing hostile from a report reaches the (public) issue text."""

    def test_title_is_escaped(self):
        text = "\n".join(
            [vulnerability(title="[click](http://x.example) @user <b>hi</b>\n| a |"), summary(1)]
        )
        body = m.issue_body(m.combine(m.parse_report(text, 1, "prog")))
        row = [l for l in body.splitlines() if "RUSTSEC-2026-0001" in l][0]
        self.assertNotIn("](http://x.example)", row.replace("(https://rustsec.org", ""))
        self.assertNotIn("<b>", row)
        self.assertIn("\\[click\\]", row)
        self.assertIn("\\@user", row)
        # The title cannot add table cells: 7 columns, 8 unescaped pipes.
        self.assertEqual(len(re.findall(r"(?<!\\)\|", row)), 8)

    def test_odd_fields_fall_back(self):
        text = "\n".join(
            [
                vulnerability(
                    crate="bad name\n", version="1 2", advisory_id="not-an-id"
                ),
                summary(1),
            ]
        )
        (f,) = m.parse_report(text, 1, "prog")
        self.assertEqual((f["crate"], f["version"], f["id"]), ("?", "?", ""))

    def test_non_ascii_title_is_reduced(self):
        self.assertEqual(m.escape_text("a\u202eb\x00c"), "abc")
        self.assertEqual(m.escape_text(None), "?")
        self.assertEqual(len(m.escape_text("x" * 500)), 150)

    def test_program_name_must_be_a_plain_directory_name(self):
        self.assertEqual(m.program_name("opencode-podman-status"), "opencode-podman-status")
        for bad in ["", "..", ".", "a/b", "a b", "a|b", "-x", "x\n"]:
            with self.assertRaises(Exception, msg=bad):
                m.program_name(bad)


class DecideTests(unittest.TestCase):
    """decide maps findings and the open issue to one action."""

    def setUp(self):
        self.found = m.combine(m.parse_report(FINDINGS, 1, "prog"))

    def test_findings_and_no_issue_opens_one(self):
        action = m.decide(self.found, None)
        self.assertEqual(action[0], "open")
        self.assertIn("| Program |", action[1])
        self.assertIn("`prog`", action[1])

    def test_same_findings_do_nothing(self):
        body = m.issue_body(self.found)
        self.assertEqual(m.decide(self.found, {"number": 3, "body": body}), ("none",))

    def test_changed_findings_update(self):
        old = m.issue_body(self.found[:2])
        action = m.decide(self.found, {"number": 3, "body": old})
        self.assertEqual(action[:2], ("update", 3))
        self.assertIn("The findings changed", action[3])
        self.assertEqual(m.stored_fingerprint(action[2]), m.fingerprint(self.found))

    def test_no_findings_close_an_open_issue(self):
        action = m.decide([], {"number": 9, "body": "x"})
        self.assertEqual(action[:2], ("close", 9))

    def test_no_findings_no_issue_does_nothing(self):
        self.assertEqual(m.decide([], None), ("none",))

    def test_fingerprint_is_stable_and_order_independent(self):
        again = m.combine(list(reversed(m.parse_report(FINDINGS, 1, "prog"))))
        self.assertEqual(m.fingerprint(self.found), m.fingerprint(again))

    def test_fingerprint_depends_on_program(self):
        other = m.combine(m.parse_report(FINDINGS, 1, "other"))
        self.assertNotEqual(m.fingerprint(self.found), m.fingerprint(other))

    def test_sort_compares_numbers_as_numbers(self):
        self.assertLess(m.sort_key("1.6.0"), m.sort_key("1.13.0"))


class MainTests(unittest.TestCase):
    """main wires several programs' reports to gh, which is faked here."""

    def run_main(self, reports, issue=None, extra=()):
        """Runs main with `reports` [(name, text, status)]; returns (rc, gh calls, out)."""
        calls = []

        def fake_gh(args, stdin=None):
            calls.append((args, stdin))
            if args[:2] == ["issue", "list"]:
                return json.dumps([issue] if issue else [])
            return ""

        argv = list(extra)
        with tempfile.TemporaryDirectory() as tmp:
            for name, text, status in reports:
                path = os.path.join(tmp, name + ".json")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                argv += ["--report", name, path, str(status)]
            out = io.StringIO()
            with mock.patch.object(m, "gh", fake_gh), contextlib.redirect_stdout(out):
                rc = m.main(argv)
        return rc, calls, out.getvalue()

    def test_findings_in_one_of_two_programs_open_one_issue(self):
        rc, calls, out = self.run_main([("good", CLEAN, 0), ("bad", FINDINGS, 1)])
        self.assertEqual(rc, 0)
        create = [c for c in calls if c[0][:2] == ["issue", "create"]]
        self.assertEqual(len(create), 1)
        self.assertIn("`bad`", create[0][1])
        self.assertNotIn("`good`", create[0][1])
        self.assertIn("open (6 findings)", out)

    def test_clean_program_does_not_close_another_programs_issue(self):
        # The issue lists "bad"'s findings; "bad" still fails, "good" passes.
        body = m.issue_body(m.combine(m.parse_report(FINDINGS, 1, "bad")))
        rc, calls, _ = self.run_main(
            [("good", CLEAN, 0), ("bad", FINDINGS, 1)], issue={"number": 5, "body": body}
        )
        self.assertEqual(rc, 0)
        self.assertEqual([c[0][0] for c in calls], ["issue"])  # only the list
        self.assertEqual(calls[0][0][:2], ["issue", "list"])

    def test_all_clean_closes_the_issue(self):
        rc, calls, out = self.run_main(
            [("a", CLEAN, 0), ("b", CLEAN, 0)], issue={"number": 5, "body": "x"}
        )
        self.assertEqual(rc, 0)
        self.assertIn(["issue", "close", "5"], [c[0] for c in calls])

    def test_one_untrustworthy_report_leaves_the_issue_alone(self):
        with self.assertRaises(SystemExit):
            self.run_main([("good", FINDINGS, 1), ("broken", "", 1)], issue={"number": 5, "body": "x"})

    def test_untrustworthy_report_never_calls_gh(self):
        calls = []
        with mock.patch.object(m, "gh", lambda *a, **k: calls.append(a)):
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "r.json")
                open(path, "w").close()
                with self.assertRaises(SystemExit):
                    m.main(["--report", "p", path, "1"])
        self.assertEqual(calls, [])

    def test_duplicate_program_and_bad_status_are_refused(self):
        with self.assertRaises(SystemExit):
            self.run_main([("a", CLEAN, 0), ("a", CLEAN, 0)])
        with self.assertRaises(SystemExit):
            self.run_main([("a", CLEAN, "x")])

    def test_dry_run_calls_no_gh(self):
        rc, calls, out = self.run_main([("p", FINDINGS, 1)], extra=["--dry-run"])
        self.assertEqual(calls, [])
        self.assertIn("RUSTSEC-2026-0650", out)
        rc, calls, out = self.run_main([("p", CLEAN, 0)], extra=["--dry-run"])
        self.assertEqual(out.strip(), "no findings")

    def test_at_least_one_report_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            m.main([])


class WorkflowTests(unittest.TestCase):
    """The workflow keeps the properties its header comment promises."""

    @classmethod
    def setUpClass(cls):
        path = os.path.join(ROOT, ".github", "workflows", "advisories.yml")
        with open(path, encoding="utf-8") as f:
            cls.text = f.read()
        cls.code = "\n".join(
            l for l in cls.text.splitlines() if not l.lstrip().startswith("#")
        )

    def test_uses_no_actions(self):
        self.assertIsNone(re.search(r"^\s*-?\s*uses:", self.code, re.M))

    def test_only_runs_on_the_real_repository(self):
        self.assertIn("github.repository == 'TheHolm/dak-nuggets'", self.code)

    def test_permissions_are_minimal(self):
        self.assertIn("permissions:\n  contents: read\n  issues: write\n", self.code)
        self.assertEqual(self.code.count("issues: write"), 1)

    def test_is_scheduled_weekly(self):
        self.assertRegex(self.code, r'cron: "\d+ \d+ \* \* \d"')
        self.assertIn("workflow_dispatch:", self.code)

    def test_tools_are_pinned(self):
        self.assertRegex(self.code, r"container: rust:\d+\.\d+-trixie")
        self.assertRegex(
            self.code, r"cargo install cargo-deny --version \d+\.\d+\.\d+ --locked"
        )

    def test_never_pushes(self):
        for word in ("git push", "gh pr", "git commit"):
            self.assertNotIn(word, self.code)

    def test_checks_every_program_not_a_fixed_list(self):
        self.assertIn("*/Cargo.lock", self.code)
        self.assertNotIn("opencode-podman-status", self.code)

    def test_every_rust_program_has_a_deny_toml(self):
        for entry in sorted(os.listdir(ROOT)):
            if os.path.isfile(os.path.join(ROOT, entry, "Cargo.lock")):
                deny = os.path.join(ROOT, entry, "deny.toml")
                self.assertTrue(os.path.isfile(deny), f"{entry} has no deny.toml")
                with open(deny, encoding="utf-8") as f:
                    text = f.read()
                self.assertRegex(text, r'(?m)^yanked = "deny"')
                self.assertRegex(text, r'(?m)^unmaintained = "all"')
                self.assertRegex(text, r'(?m)^unsound = "all"')
                self.assertRegex(text, r'(?m)^unknown-git = "deny"')


if __name__ == "__main__":
    unittest.main()
