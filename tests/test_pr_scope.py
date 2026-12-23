import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import pr_scope

SHA = "a" * 40
TASK = Path("examples/task.toml").read_text(encoding="utf-8")
BLOCK = "```toml\n" + TASK + "```"


class PRScopeTest(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.event = Path(root) / "event.json"
        self.enterContext(
            patch.dict(os.environ, GITHUB_EVENT_PATH=str(self.event))
        )
        self.run_scope = self.enterContext(
            patch("tools.pr_scope.subprocess.run")
        )
        self.git = self.enterContext(patch("tools.pr_scope.git"))
        self.enterContext(patch("sys.stderr"))

    def check(self, body, user="human", base=SHA):
        pr = {"body": body, "user": {"login": user}, "base": {"sha": base}}
        self.event.write_text(json.dumps({"pull_request": pr}))
        return pr_scope.main()

    def test_passes_task_and_trusted_sha_and_preserves_failure(self):
        def verify(args):
            python, isolated, script, flag, file, base, sha = args
            self.assertEqual(isolated, "-I")
            self.assertEqual(
                (python, script),
                (sys.executable, str(Path("tools/scope.py").resolve())),
            )
            self.assertEqual((flag, base, sha), ("--task", "--base", SHA))
            self.assertEqual(file.read_text(encoding="utf-8"), TASK)
            self.assertFalse(file.is_relative_to(Path.cwd()))
            return subprocess.CompletedProcess(args, 1)

        self.run_scope.side_effect = verify
        self.assertEqual(
            self.check("说明\r\n" + BLOCK.replace("\n", "\r\n")), 1
        )
        self.run_scope.assert_called_once()

    def test_success_exports_only_issue_number(self):
        output = self.event.with_name("step.out")
        self.run_scope.return_value = subprocess.CompletedProcess([], 0)
        with patch.dict(os.environ, UNIFYX_SCOPE_OUTPUT=str(output)):
            self.assertEqual(self.check(BLOCK), 0)
        self.assertEqual(output.read_text(), "issue=318\n")

    def test_invalid_fences_or_sha(self):
        for body in (None, BLOCK + "\n" + BLOCK, BLOCK[:-3], "```txt\nx\n```"):
            self.assertEqual(self.check(body), 2)
        self.assertEqual(self.check(BLOCK, base="HEAD"), 2)
        self.run_scope.assert_not_called()

    def test_only_dependabot_and_one_existing_company_gitlink(self):
        prefix = f":160000 160000 {SHA} {'b' * 40} M".encode()
        update = prefix + b"\0docs/unifyx-docs\0"
        self.git.return_value = update
        self.assertEqual(self.check(None), 2)
        self.assertEqual(self.check(None, "dependabot[bot]"), 0)
        self.git.assert_called_once_with(
            "diff",
            "--raw",
            "--no-abbrev",
            "--no-renames",
            "--no-ext-diff",
            "--ignore-submodules=none",
            "-z",
            SHA,
            "HEAD",
            "--",
        )
        plugins = prefix + b"\0plugins/unifyx-plugins\0"
        self.git.return_value = plugins
        self.assertEqual(self.check(None), 2)
        self.assertEqual(self.check(None, "dependabot[bot]"), 0)
        for diff in (
            b"",
            prefix + b"\0docs\0",
            prefix + b"\0docs/README.md\0",
            prefix + b"\0docs/unifyx-docs/file\0",
            update + prefix + b"\0docs/extra\0",
            update.replace(b"160000", b"100644"),
            update.replace(b"160000", b"120000", 1),
            update.replace(b" M", b" D"),
            plugins + update,
            plugins + prefix + b"\0.gitmodules\0",
            plugins.replace(b"160000", b"100644", 1),
            plugins.replace(b" M", b" A"),
            prefix + b"\0plugins/unifyx-plugins/SKILL.md\0",
            prefix + b"\0plugins/other\0",
        ):
            with self.subTest(diff=diff):
                self.git.return_value = diff
                self.assertEqual(self.check(None, "dependabot[bot]"), 2)
        self.run_scope.assert_not_called()
