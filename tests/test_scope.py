import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = (ROOT / "examples/task.toml").read_text(encoding="utf-8")
PATHS = '["services/orders/src/", "services/orders/tests/"]'


class ScopeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        self.repo.mkdir()
        self.task = Path(tmp.name) / "task.toml"
        self.env = {
            k: v for k, v in os.environ.items() if not k.startswith("GIT_")
        }
        self.env.update(
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_ALLOW_PROTOCOL="",
        )
        self.git("init", "-q")
        self.git("config", "user.name", "Scope Test")
        self.git("config", "user.email", "1+test@users.noreply.github.com")
        (self.repo / "services/orders/src").mkdir(parents=True)
        (self.repo / ".gitignore").write_text("ignored\n")
        for name in ("outside", "services/orders/src/a", "tracked"):
            (self.repo / name).write_text("base")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, env=self.env, text=True
        )

    def check(self, task=EXAMPLE, *, passes=False):
        self.task.write_text(task, encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / "tools/scope.py",
                "--task",
                self.task,
                "--base",
                self.base,
            ],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, passes, output)
        return output

    def test_allowed_and_ignored_without_running_checks(self):
        for name in (
            "services/orders/src/a",
            "services/orders/src/b",
            "ignored",
        ):
            (self.repo / name).write_text("new")
        task = EXAMPLE.replace(
            "make -C services/orders lint", "touch unexpected"
        )
        self.check(task, passes=True)
        self.assertFalse((self.repo / "unexpected").exists())

    def test_both_rename_ends_and_each_layer(self):
        self.git("mv", "outside", "services/orders/src/b")
        self.git("commit", "-qm", "rename")
        self.git("mv", "services/orders/src/a", "staged")
        (self.repo / "tracked").write_text("private sample")
        (self.repo / "services/orders/src-extra").write_text("private sample")
        output = self.check()
        for name in (
            "outside",
            "staged",
            "tracked",
            "services/orders/src-extra",
        ):
            self.assertIn(name, output)
        self.assertNotIn("private sample", output)

    def test_sensitive_even_in_allowed_directory(self):
        (self.repo / "services/orders/src/.env.local").touch()
        self.assertIn(".env.local", self.check())

    def test_exact_file_and_cancelled_staged_change(self):
        task = EXAMPLE.replace(PATHS, '["tracked"]')
        (self.repo / "tracked").write_text("staged")
        self.git("add", "tracked")
        (self.repo / "tracked").write_text("base")
        self.check(task, passes=True)
        self.assertIn("tracked", self.check())
        (self.repo / "tracked-extra").touch()
        self.assertIn("tracked-extra", self.check(task))

    def test_project_task_and_return_to_template(self):
        import tomllib

        plan = tomllib.loads(EXAMPLE)
        for key in ("prd", "tdd"):
            self.assertIn(key, self.check(EXAMPLE.replace(plan[key], "待确认")))
        file = self.repo / "unifyx.toml"
        file.write_text('mode="project"\n[delivery]\nissue="#318"\n')
        self.assertIn("验收", self.check())
        self.git("add", "unifyx.toml")
        self.git("commit", "-qm", "adopt")
        self.base = self.git("rev-parse", "HEAD").strip()
        file.write_text('mode="template"\n')
        self.assertIn(
            "模板模式", self.check(EXAMPLE.replace(PATHS, '["unifyx.toml"]'))
        )

    def test_local_subset_preserves_the_requirement_link(self):
        from tools.scope import match_plan

        ac = [
            {
                "id": "AC-1",
                "requirement": "REQ-1",
                "scenario": "订单进入待确认状态",
            },
            {"id": "AC-2", "requirement": "REQ-2", "scenario": "用户取消"},
        ]
        plan = dict(
            issue="#8",
            prd="PRD 1",
            tdd="TDD 1",
            requirements=["REQ-1 下单", "REQ-2 取消"],
        )
        config = dict(mode="project", delivery=plan, acceptance=ac)
        task = dict(
            plan,
            requirements=plan["requirements"][:1],
            acceptance=["AC-1 订单进入待确认状态"],
        )
        match_plan(config, task, partial=True)
        with self.assertRaises(ValueError):
            match_plan(config, task)
        with self.assertRaises(ValueError):
            match_plan(
                config, dict(task, acceptance=["AC-2 用户取消"]), partial=True
            )

    def test_bad_task_and_base(self):
        for paths in ("[]", '["../"]', '["/"]', '["./"]', '["**"]', '[""]'):
            with self.subTest(paths=paths):
                task = EXAMPLE.replace(PATHS, paths)
                self.assertIn("allowed_paths", self.check(task))
        self.assertIn("acceptance", self.check(EXAMPLE.replace("AC-", "")))
        self.assertNotIn("private sample", self.check("oops = private sample"))
        self.base = "unknown-commit"
        self.assertIn("base", self.check())

    def test_requires_external_task_and_fixed_baseline(self):
        saved = self.base
        self.base = "HEAD"
        self.assertIn("--base", self.check())
        self.base = saved
        self.task = self.repo / "services/orders/src/spec.toml"
        self.assertIn("仓库之外", self.check())
