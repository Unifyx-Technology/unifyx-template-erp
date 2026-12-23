"""Verify the same repository boundaries before and after project adoption."""

import io
import sys
import tempfile
import unittest
from contextlib import chdir
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools.layout import ENTRIES
from tools.layout import check_entries
from tools.quality import registry
from tools.quality import run
from tools.quality import validate

BASE = {"mode": "template", "profile": "base"}
PLUGIN_ROOT = "plugins/unifyx-plugins"
PLUGIN_FILES = (
    ".gitmodules",
    "README.md",
    "registry.toml",
    "plugins/README.md",
    "tools/catalog.py",
    "tools/source.py",
    "plugins/unifyx_plugins/unifyx-delivery/intake.md",
    "plugins/unifyx_plugins/unifyx-delivery/planning.md",
    "plugins/unifyx_plugins/unifyx-delivery/delivery.md",
)


def project(*paths):
    return dict(
        BASE,
        mode="project",
        owner="@team",
        register="demo",
        component=[
            dict(path=p, lint=["check"], build=["build"], test=["test"])
            for p in paths
        ],
    )


def write_files(names):
    for name in names:
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("sample")


class LayoutTest(unittest.TestCase):
    def test_component_boundary_is_one_level_below_a_standard_root(self):
        for path in (
            "other/app",
            "apps",
            "apps/README.md",
            "packages/AGENTS.md",
            "services/orders/src",
            "infra/../orders",
        ):
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(ValueError, "component path"),
            ):
                registry(project(path))
        for root in ("apps", "services", "packages", "infra"):
            with (
                self.subTest(root=root),
                self.assertRaisesRegex(ValueError, "profile"),
            ):
                registry(dict(BASE, profile=root))

    def test_template_can_map_directories_without_registering_an_app(self):
        guides = {
            "apps/README.md",
            "infra/AGENTS.md",
            "packages/api/README.md",
            "services/erp/src/modules/README.md",
            "services/erp/src/modules/AGENTS.md",
        }
        self.assertEqual([], validate(BASE, guides))
        for name in ("app.py", "readme.md", "README.md.js", "design.md"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate(BASE, guides | {"services/erp/" + name})

    def test_each_component_must_own_more_than_directory_guides(self):
        self.enterContext(
            chdir(self.enterContext(tempfile.TemporaryDirectory()))
        )
        config = project(
            "apps/web", "services/orders", "packages/api", "infra/db"
        )
        files = {
            "apps/web/index.html",
            "services/orders/src/nested/app.go",
            "services/orders/AGENTS.md",
            "services/orders/tests/README.md",
            "packages/api/types.ts",
            "infra/db/schema.sql",
        }
        write_files(files)
        self.assertEqual(config["component"], validate(config, files))
        with self.assertRaisesRegex(ValueError, "services/orders"):
            validate(config, files - {"services/orders/src/nested/app.go"})
        with self.assertRaisesRegex(ValueError, "apps/web2"):
            validate(config, files | {"apps/web2/app.ts"})
        Path("apps/web/index.html").rename("index.html")
        with self.assertRaisesRegex(ValueError, "apps/web"):
            validate(config, files)

    def test_reserved_paths_allow_docs_examples_and_contracts_only(self):
        self.enterContext(
            chdir(self.enterContext(tempfile.TemporaryDirectory()))
        )
        config = dict(BASE, profile="sample")
        files = {
            "docs/diagrams/order.png",
            "examples/order.toml",
            "examples/fixture.json",
            "sample/README.md",
            "sample/AGENTS.md",
            "sample/CHECKLIST.md",
            "sample/tests/test_orders.py",
            "sample/tests/reference.py",
        }
        write_files(files)
        self.assertEqual([], validate(config, files))
        for path in (
            "docs/app.py",
            "examples/main.ts",
            "sample/worker.py",
            "sample/tests/worker.js",
            "sample/src/tests/test_api.py",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate(config, files | {path})

    def test_reserved_documents_cannot_be_executable_or_symlinked(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            for name in (
                "services/app/README.md",
                "examples/test.json",
                "docs/a.md",
            ):
                path = Path(name)
                path.parent.mkdir(parents=True)
                path.touch(mode=0o755)
                with self.subTest(path=name), self.assertRaises(ValueError):
                    validate(BASE, {name})
                path.rename(path.with_suffix(".target"))
                path.symlink_to(path.with_suffix(".target").name)
                with self.subTest(link=name), self.assertRaises(ValueError):
                    validate(BASE, {name})


class RepositoryTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(chdir(tmp))
        self.paths = {*ENTRIES, "docs/unifyx-docs", PLUGIN_ROOT}
        write_files(["docs/unifyx-docs/.git", f"{PLUGIN_ROOT}/.git"])
        write_files(Path(PLUGIN_ROOT, name) for name in PLUGIN_FILES)
        write_files(ENTRIES)
        Path(".claude/agents/unifyx-reviewer.md").write_text(
            "---\nname: unifyx-reviewer\ndescription: Review\n"
            "tools: Read, Grep, Glob\n---\nRead."
        )
        Path(".claude/skills/unifyx-start/SKILL.md").write_text(
            "---\nname: unifyx-start\ndescription: Brief\n"
            "argument-hint: topic\ndisable-model-invocation: true\n---\nRead."
        )
        Path(".agents/skills/unifyx-brief/SKILL.md").write_text(
            "---\nname: unifyx-brief\ndescription: Summarise\n---\nRead."
        )
        Path("unifyx.toml").write_text('mode="template"\nprofile="base"\n')

    def build(self, missing_pin=None, step="build"):
        # Simulate only Git's index, including stale entries after a deletion.
        data = "\0".join(self.paths).encode()
        with (
            patch("tools.quality.subprocess.check_output", return_value=data),
            patch(
                "tools.layout.index_pin",
                side_effect=lambda p: "" if str(p) == missing_pin else "a" * 40,
            ),
        ):
            run(step)

    def add_template_entries(self):
        clients = (
            ".codex/config.toml",
            ".codex/agents/unifyx-reviewer.toml",
            ".codex/environments/environment.toml",
            ".agents/skills/unifyx-brief/agents/openai.yaml",
        )
        self.paths.update(clients)
        write_files(clients)
        return clients

    def test_template_checks_the_four_roots_and_shared_entrances(self):
        for name in (
            *self.add_template_entries(),
            "apps/README.md",
            "services/README.md",
            "packages/README.md",
            "infra/README.md",
            "AGENTS.md",
            ".github/workflows/ci.yml",
            "tools/quality.py",
            "docs/unifyx-docs",
            PLUGIN_ROOT,
        ):
            self.paths.discard(name)
            with (
                self.subTest(path=name),
                self.assertRaisesRegex(ValueError, name),
            ):
                self.build()
            self.paths.add(name)

    def test_both_submodules_require_real_gitlinks_and_checkouts(self):
        self.add_template_entries()
        with patch("tools.layout.index_pin", return_value="a" * 40):
            check_entries(self.paths)
        for name in ("docs/unifyx-docs", PLUGIN_ROOT):
            with (
                self.subTest(missing_pin=name),
                self.assertRaisesRegex(ValueError, name),
            ):
                self.build(missing_pin=name)
            gitfile = Path(name, ".git")
            moved = gitfile.rename(gitfile.with_name("moved"))
            with (
                self.subTest(uninitialized=name),
                self.assertRaisesRegex(ValueError, name),
            ):
                self.build()
            moved.rename(gitfile)

    def test_registry_requires_local_entries_but_not_upstream_checkout(self):
        self.add_template_entries()
        with patch("tools.layout.index_pin", return_value="a" * 40):
            check_entries(self.paths)
        for name in PLUGIN_FILES:
            path = Path(PLUGIN_ROOT, name)
            moved = path.rename(path.with_suffix(".original"))
            with (
                self.subTest(missing=path),
                self.assertRaisesRegex(ValueError, str(path)),
            ):
                self.build()
            moved.rename(path)
        script = Path(PLUGIN_ROOT, "tools/catalog.py")
        target = script.rename(script.with_suffix(".original"))
        script.symlink_to(target.name)
        with self.assertRaisesRegex(ValueError, str(script)):
            self.build()
        Path(PLUGIN_ROOT).rename("other-plugins")
        Path(PLUGIN_ROOT).symlink_to("../other-plugins")
        with self.assertRaisesRegex(ValueError, PLUGIN_ROOT):
            self.build()

    def test_project_checks_entries_before_dispatch_in_the_component(self):
        Path("unifyx.toml").write_text(
            'mode="project"\nprofile="base"\nowner="team"\nregister="demo"\n'
            '[[component]]\npath="apps/web"\nlint=["lint"]\ntest=["test"]\n'
            f'build=["{sys.executable}", "build.py", "one argument"]\n'
        )
        self.paths.add("apps/web/build.py")
        root = Path("apps/web")
        root.mkdir()
        (root / "build.py").write_text(
            "import sys\nfrom pathlib import Path\n"
            "Path('marker').write_text(sys.argv[1])\n"
        )
        marker = root / "marker"
        spec = Path("docs/spec.md")
        spec.write_text("   \n")
        with self.assertRaisesRegex(ValueError, "docs/spec.md"):
            self.build()
        self.assertFalse(marker.exists())
        spec.write_text("spec")
        settings = Path(".codex/config.toml")
        settings.parent.mkdir()
        settings.write_text("[agents]\nmax_concurrent_threads_per_session = 0")
        self.paths.add(str(settings))
        with self.assertRaisesRegex(ValueError, "config.toml"):
            self.build()
        self.assertFalse(marker.exists())
        settings.write_text("[agents]\nmax_concurrent_threads_per_session = 2")
        with self.assertRaisesRegex(ValueError, "delivery"):
            self.build()
        self.assertFalse(marker.exists())
        with Path("unifyx.toml").open("a") as stream:
            stream.write(
                'report="build/junit.xml"\n'
                '[delivery]\nversion="1.0.0"\nmilestone="first"\nissue="#1"\n'
                'prd="PRD 1"\ntdd="TDD 1"\nrequirements=["REQ-1 buy"]\n'
                '[[acceptance]]\nid="AC-1"\nrequirement="REQ-1"\n'
                'component="apps/web"\nscenario="buy"\ncase="order.valid"\n'
            )
        with patch.dict("os.environ", GITHUB_HEAD_REF="1.0.0"):
            self.build()
        self.assertEqual(marker.read_text(), "one argument")
        root.rename("apps/alias")
        root.symlink_to("alias")
        with (
            patch.dict("os.environ", GITHUB_HEAD_REF="1.0.0"),
            self.assertRaisesRegex(ValueError, "apps/web"),
        ):
            self.build()

    @patch.dict("os.environ", GITHUB_HEAD_REF="1.0.0")
    def test_first_delivery_rejects_an_unrelated_green_report(self):
        from tools.scope import load_paths

        samples = Path(__file__).resolve().parents[1] / "examples"
        root = Path("services/orders")
        root.mkdir()
        self.paths.add(str(root / "check.py"))
        project = Path("unifyx.toml")
        project.write_text(
            'mode="project"\nprofile="base"\nowner="team"\nregister="PJ-1"\n'
            '[[component]]\npath="services/orders"\nlint=["lint"]\nbuild=["build"]\n'
            'report="build/junit.xml"\n'
            f'test=["{sys.executable}", "check.py"]\n'
            + (samples / "delivery.toml").read_text()
        )
        load_paths(samples / "task.toml")

        def emit(name):
            xml = f'<testsuite tests="1"><testcase classname="Order" name="{name}" /></testsuite>'
            (root / "check.py").write_text(
                "from pathlib import Path\nPath('build').mkdir(exist_ok=True)\n"
                f"Path('build/junit.xml').write_text({xml!r})\n"
            )

        output = self.enterContext(redirect_stdout(io.StringIO()))
        emit("valid")
        with self.assertRaisesRegex(ValueError, "AC-01"):
            self.build(step="test")
        self.assertNotIn("PASS AC-", output.getvalue())
        emit("reject_blank")
        self.build(step="test")
        self.assertIn("PASS AC-01", output.getvalue())
        self.assertIn("MANUAL AC-02", output.getvalue())

    def test_profile_must_supply_nonempty_contracts(self):
        self.add_template_entries()
        Path("unifyx.toml").write_text('mode="template"\nprofile="sample"\n')
        for name in (
            "AGENTS.md",
            "README.md",
            "CHECKLIST.md",
            "tests/test_x.py",
        ):
            path = Path("sample", name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("  \n")
            self.paths.add(str(path))
        with self.assertRaisesRegex(ValueError, "sample/"):
            self.build()

    def test_symlinks_cannot_supply_parent_directories(self):
        Path("docs").rename("other")
        Path("docs").symlink_to("other")
        with self.assertRaisesRegex(ValueError, "docs/"):
            self.build()

    def test_symlinks_cannot_supply_entry_files(self):
        Path("AGENTS.md").rename("agent")
        Path("AGENTS.md").symlink_to("agent")
        with self.assertRaisesRegex(ValueError, "AGENTS.md"):
            self.build()
