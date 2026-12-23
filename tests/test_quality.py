"""Check both the empty scaffold and an adopted project."""

import re
import unittest

from tools.quality import registry
from tools.quality import validate

CONFIG = {"mode": "template", "profile": "base"}
PART = {
    "path": "services/orders",
    "lint": ["make", "lint"],
    "build": ["make", "build"],
    "test": ["make", "test"],
}
PROJECT = dict(
    CONFIG, mode="project", owner="@team", register="Lark #1", component=[PART]
)


class QualityTest(unittest.TestCase):
    def test_plugins_are_one_read_only_gitlink(self):
        links = {"docs/unifyx-docs", "plugins/unifyx-plugins"}
        self.assertEqual([], validate(CONFIG, links))
        for path in (
            "plugins",
            "plugins/README.md",
            "plugins/unifyx-plugins/registry.toml",
            "plugins/unifyx-plugins/sources/cursor-plugins",
            "plugins/other",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate(CONFIG, links | {path})
        with self.assertRaisesRegex(ValueError, "Invalid profile"):
            registry(dict(CONFIG, profile="plugins"))

    def test_template_rejects_business_files_and_secrets(self):
        self.assertEqual(
            [],
            validate(
                CONFIG, {"docs/unifyx-docs", "docs/README.md", "AGENTS.md"}
            ),
        )
        for path in (
            "services/orders/api.ts",
            "tests/.env",
            "erp/model.py",
            "docs/.env",
            "docs/unifyx-docs/README.md",
            "docs",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate(CONFIG, {path})

    def test_project_requires_real_commands_for_all_stages(self):
        self.assertEqual([PART], registry(PROJECT))
        for broken in (
            dict(PROJECT, component=[]),
            dict(PROJECT, owner=""),
            dict(PROJECT, component=[dict(PART, test=["true"])]),
            dict(PROJECT, component=[PART, PART]),
            dict(PROJECT, component=[dict(PART, path="../app")]),
        ):
            with self.subTest(config=broken), self.assertRaises(ValueError):
                registry(broken)
        with self.assertRaises(ValueError):
            validate(PROJECT, {"services/orders2/file.py"})

    def test_extensions_must_include_incremental_contracts(self):
        with self.assertRaisesRegex(ValueError, "Profile contract"):
            validate(dict(CONFIG, profile="erp"), {"docs/README.md"})
        config = dict(CONFIG, profile="sample")
        files = {"sample/README.md", "sample/AGENTS.md", "sample/CHECKLIST.md"}
        with self.assertRaisesRegex(ValueError, "Missing contract tests"):
            validate(config, files)
        with self.assertRaisesRegex(ValueError, "Invalid profile"):
            validate(dict(CONFIG, profile="../sample"), files)

    def test_agent_directories_require_scoped_entry_points(self):
        valid = {
            ".agents/skills/unifyx-brief/SKILL.md",
            ".claude/skills/start/SKILL.md",
            ".claude/agents/reviewer.md",
            ".claude/rules/quality.md",
        }
        self.assertEqual([], validate(CONFIG, valid))
        for other in (
            ".claude/settings.local.json",
            ".claude/agents/run.py",
            ".agents/skills/brief/command.sh",
            ".agents/skills/brief/.env",
        ):
            with self.subTest(other=other), self.assertRaises(ValueError):
                validate(CONFIG, {other})

    def test_client_guides_share_one_tool_policy(self):
        from pathlib import Path

        guide = Path("docs/agent-tools.md").resolve()
        self.assertTrue(guide.is_file() and guide.read_text().strip())
        for entry in (
            "AGENTS.md",
            "docs/agents.md",
            ".agents/skills/unifyx-brief/SKILL.md",
            ".claude/skills/unifyx-start/SKILL.md",
        ):
            with self.subTest(entry=entry):
                path = Path(entry)
                links = [
                    (path.parent / link.split("#")[0]).resolve()
                    for link in re.findall(r"\]\(([^)]+)\)", path.read_text())
                ]
                self.assertIn(guide, links)

    def test_agent_entry_points_and_review_permissions(self):
        from pathlib import Path

        for client in ("GEMINI.md", "CLAUDE.md"):
            self.assertIn(
                Path(client).read_text().splitlines()[0],
                ("@AGENTS.md", "@./AGENTS.md"),
            )
        for root, name in (
            (".claude", "unifyx-start"),
            (".agents", "unifyx-brief"),
        ):
            path = Path(root, "skills", name, "SKILL.md")
            meta, body = path.read_text().split("\n---\n", 1)
            self.assertIn(f"name: {name}", meta.splitlines())
            self.assertIn("docs/agents.md", body)
            self.assertIn("AGENTS.md", body)
        reviewer = Path(".claude/agents/unifyx-reviewer.md").read_text()
        self.assertIn(
            "tools: Read, Grep, Glob", reviewer.split("\n---\n")[0].splitlines()
        )
