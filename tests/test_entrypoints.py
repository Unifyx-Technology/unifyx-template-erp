"""Check the offline command overview and the template's starting points."""

import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from contextlib import chdir
from pathlib import Path

from tools.quality import validate

TEMPLATE = {"mode": "template", "profile": "base"}
MAKEFILE = Path("Makefile").read_text(encoding="utf-8")
TARGETS = {
    name
    for rule in re.findall(r"^([a-z][a-z0-9 -]*):", MAKEFILE, re.MULTILINE)
    for name in rule.split()
}


def links(source: Path) -> set[str]:
    text = source.read_text(encoding="utf-8")
    return {
        os.path.normpath(source.parent / url)
        for url in re.findall(r"\]\(([^():#]+)(?:#[^)]*)?\)", text)
    }


class EntrypointTest(unittest.TestCase):
    def test_help_and_default_are_offline_with_only_makefile_and_awk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Makefile").write_text(MAKEFILE, encoding="utf-8")
            (root / "awk").symlink_to(shutil.which("awk"))
            output = []
            for args in (["help"], []):
                result = subprocess.run(
                    [shutil.which("make"), *args],
                    env={"PATH": tmp, "LC_ALL": "C"},
                    cwd=tmp,
                    encoding="utf-8",
                    capture_output=True,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    set(root.iterdir()), {root / "Makefile", root / "awk"}
                )
                self.assertEqual((root / "Makefile").read_text(), MAKEFILE)
                output.append(result.stdout)
        self.assertEqual(output[0], output[1])
        commands = re.findall(r"^ *make ([a-z][\w-]*)", output[0], re.MULTILINE)
        self.assertCountEqual(commands, TARGETS)
        for hint in ("TASK=", "BASE=", "FILE=", "EXAMPLE=1", "联网", "写入"):
            self.assertIn(hint, output[0])

    def test_prompts_only_accept_markdown_outside_sensitive_paths(self):
        valid = {"prompts/README.md", "prompts/复核/提交前检查.md"}
        self.assertEqual(validate(TEMPLATE, valid), [])
        for path in (
            "prompts",
            "prompts/task.py",
            "prompts/app/config.toml",
            "prompts/agent.yaml",
            "prompts/tool.sh.md",
            "prompts/.hidden.md",
            "prompts/secrets/task.md",
            "prompts/.env/key.md",
            "prompts/../README.md",
            "prompts-extra/task.md",
            "prompts/id_rsa.md",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate(TEMPLATE, {path})

    def test_plugin_commands_keep_fetch_out_of_offline_checks(self):
        def commands(*goals):
            return subprocess.check_output(
                ["make", "-n", *goals], cwd=root, text=True, timeout=10
            )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Makefile").write_text(MAKEFILE, encoding="utf-8")
            setup = commands("setup")
            fetch = "tools/catalog.py fetch --project ."
            self.assertIn(fetch, setup)
            self.assertLess(
                setup.index("standards.py init"), setup.index(fetch)
            )
            self.assertLess(setup.index(fetch), setup.index("-m venv"))
            lint = commands("lint")
            self.assertIn("tools/catalog.py check --project .", lint)
            self.assertNotIn(fetch, lint + commands("modules-init"))
            for action in (
                "list",
                "plan",
                "check",
                "restore",
                "select",
                "fetch",
            ):
                name = "plugins" if action == "select" else f"plugins-{action}"
                with self.subTest(target=name):
                    plan = commands(name)
                    self.assertIn(
                        f"tools/catalog.py {action} --project .", plan
                    )
                    if action != "fetch":
                        self.assertNotIn(fetch, plan)

    def test_prompt_markdown_cannot_be_an_executable_or_symlink(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            Path("prompts").mkdir()
            executable = Path("prompts/run.md")
            executable.touch(mode=0o755)
            link = Path("prompts/link.md")
            link.symlink_to("../other")
            for path in (link, executable):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    validate(TEMPLATE, {str(path)})

    def test_prompt_directory_cannot_host_a_component(self):
        config = {
            "mode": "project",
            "profile": "base",
            "owner": "@example",
            "register": "demo",
            "component": [
                {
                    "path": "prompts/app",
                    "lint": ["make", "lint"],
                    "build": ["make", "build"],
                    "test": ["make", "test"],
                }
            ],
        }
        with self.assertRaisesRegex(ValueError, "component path"):
            validate(config, set())

    def test_template_readme_commands_and_navigation(self):
        with Path("unifyx.toml").open("rb") as stream:
            if tomllib.load(stream)["mode"] != "template":
                self.skipTest("Adopted projects maintain their own README")
        readme = Path("README.md")
        text = readme.read_text(encoding="utf-8")
        examples = re.findall(r"(?:^|`)make +([^`\n]+)", text, re.MULTILINE)
        self.assertTrue(examples)
        for example in examples:
            for word in example.split():
                if not re.fullmatch(r"[\w-]+", word):
                    break
                self.assertIn(word, TARGETS, example)
        targets = links(readme)
        if "docs/README.md" in targets:
            targets.update(links(Path("docs/README.md")))
        for name in ("docs/spec.md", "docs/delivery.md", "prompts/README.md"):
            with self.subTest(name=name):
                self.assertIn(name, targets)
                self.assertTrue(Path(name).is_file(), name)
