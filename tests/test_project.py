"""Offline project entry points and candidate-bound release evidence."""

import io
import tempfile
import unittest
from contextlib import chdir
from contextlib import redirect_stderr
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import project

HEAD = "a" * 40
PLAN = """
mode = "project"
[delivery]
version = "1.0.0"
issue = "#42"
milestone = "首次录入"
[[acceptance]]
id = "AC-1"
requirement = "REQ-1"
scenario = "校验收货人"
component = "apps/order"
case = "test_recipient"
[[acceptance]]
id = "AC-2"
requirement = "REQ-1"
scenario = "保留输入"
component = "apps/order"
manual = "比较表单字段"
"""
RECORD = f"""
commit = "{HEAD}"
version = "1.0.0"
approval = "AUTH-1"
rollback = "恢复前一制品并核验录入"
"""
SIGNED = """
[[manual]]
id = "AC-2"
confirmed_by = "QA-17"
evidence = "QA-120"
passed = true
"""


class ProjectTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        repo = root / "project"
        repo.mkdir()
        self.enterContext(chdir(repo))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))
        self.plan = Path("unifyx.toml")
        self.plan.write_text(PLAN)
        self.record = root / "release.toml"
        self.record.write_text(RECORD + SIGNED)

    @patch("tools.standards.git", side_effect=AssertionError)
    def test_status_works_before_setup_without_git_or_submodules(self, git):
        self.plan.write_text('mode = "template"')
        project.main(["status"])
        self.assertIn("口述", self.output.getvalue())
        self.plan.write_text(PLAN)
        project.main(["status"])
        for label in (
            "首次录入",
            "1.0.0",
            "#42",
            "自动",
            "校验收货人",
            "人工",
            "保留输入",
            "交接",
            "未验证",
        ):
            self.assertIn(label, self.output.getvalue())

    def test_malformed_scenarios_cannot_look_automatic(self):
        for invalid in (
            "acceptance = 5\n" + PLAN.split("[[acceptance]]")[0],
            PLAN.replace('case = "test_recipient"', ""),
            PLAN.replace("AC-2", "AC-1"),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(SystemExit):
                self.plan.write_text(invalid)
                project.main(["status"])

    @patch("tools.standards.verify_pins")
    @patch("tools.layout.check_entries")
    @patch("tools.standards.index_pin", return_value=HEAD)
    @patch("tools.standards.git")
    def test_doctor_requires_both_actual_pins(self, git, pin, entries, verify):
        git.side_effect = ["README.md\0", HEAD, "b" * 40]
        with self.assertRaisesRegex(ValueError, "plugins/unifyx-plugins"):
            project.doctor({"mode": "template"})
        verify.assert_called_once()
        entries.assert_called_once_with({"README.md"})
        self.assertEqual(pin.call_count, 2)

    def release(self):
        project.main(["release-check", "--record", str(self.record)])

    @patch("tools.standards.git")
    def test_candidate_and_manual_coverage(self, git):
        git.side_effect = lambda *args: "" if "status" in args else HEAD
        self.release()
        self.assertNotIn("QA-120", self.output.getvalue())
        for invalid in (
            RECORD,
            RECORD + SIGNED * 2,
            RECORD + SIGNED.replace("AC-2", "AC-1"),
            RECORD + SIGNED.replace("QA-17", "  "),
            RECORD + SIGNED.replace("QA-17", "待确认"),
            RECORD + SIGNED.replace("QA-120", "TBD"),
            RECORD + SIGNED.replace("QA-120", ""),
            RECORD + SIGNED.replace("true", "1"),
            RECORD + SIGNED.replace("true", "false"),
            RECORD.replace("AUTH-1", "") + SIGNED,
            RECORD.replace("恢复前一制品并核验录入", "") + SIGNED,
            RECORD.replace(HEAD, HEAD[:7]) + SIGNED,
            RECORD.replace(HEAD, "c" * 40) + SIGNED,
            RECORD.replace("1.0.0", "1.0.1") + SIGNED,
        ):
            with self.subTest(record=invalid), self.assertRaises(SystemExit):
                self.record.write_text(invalid)
                self.release()
        self.plan.write_text(PLAN.rsplit("[[acceptance]]", 1)[0])
        self.record.write_text(RECORD)
        self.release()

    @patch("tools.standards.git")
    def test_dirty_tree_template_or_local_record_refused(self, git):
        git.side_effect = (
            lambda *args: "?? note.md" if "status" in args else HEAD
        )
        with self.assertRaises(SystemExit):
            self.release()
        git.side_effect = lambda *args: "" if "status" in args else HEAD
        self.plan.write_text('mode = "template"')
        with self.assertRaises(SystemExit):
            self.release()
        self.plan.write_text(PLAN)
        self.record = Path("internal.toml")
        self.record.write_text(RECORD + SIGNED)
        with self.assertRaises(SystemExit):
            self.release()
        self.record = Path("../alias.toml")
        self.record.symlink_to(Path("internal.toml").resolve())
        with self.assertRaises(SystemExit):
            self.release()
