"""Shared layout rules for templates and the projects created from them."""

import os
from pathlib import Path

from tools.standards import DOCS
from tools.standards import PLUGINS
from tools.standards import index_pin

ROOTS = {"apps", "services", "packages", "infra"}
GUIDES = {"README.md", "AGENTS.md"}
DOC_TYPES = {".md", ".mmd", ".drawio", ".png", ".jpg", ".jpeg", ".webp", ".pdf"}
SAMPLE_TYPES = {".md", ".toml", ".json", ".yaml", ".yml"}
TEMPLATE_ENTRIES = (
    ".codex/config.toml",
    ".codex/agents/unifyx-reviewer.toml",
    ".codex/environments/environment.toml",
    ".agents/skills/unifyx-brief/agents/openai.yaml",
)
ENTRIES = (
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "LICENSE",
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".agents/skills/unifyx-brief/SKILL.md",
    ".claude/skills/unifyx-start/SKILL.md",
    ".claude/agents/unifyx-reviewer.md",
    ".claude/rules/quality.md",
    ".github/copilot-instructions.md",
    ".github/workflows/ci.yml",
    ".gitmodules",
    "tools/.python-version",
    "tools/requirements-dev.txt",
    "tools/pyproject.toml",
    "Makefile",
    "unifyx.toml",
    "tools/quality.py",
    "tools/delivery.py",
    "tools/project.py",
    "tools/protection.py",
    "tools/standards.py",
    "tests/test_layout.py",
    "examples/task.toml",
    "examples/delivery.toml",
    "examples/impact.toml",
    "prompts/README.md",
    "docs/README.md",
    "docs/agents.md",
    "docs/spec.md",
    "docs/architecture.md",
    "docs/delivery.md",
    *(f"{root}/README.md" for root in sorted(ROOTS)),
)


def check_entry(name: str, paths: set[str] | None = None) -> None:
    path = Path(name)
    if (
        (paths is not None and name not in paths)
        or path.resolve() != path.absolute()
        or not path.is_file()
        or not path.read_text(encoding="utf-8").strip()
    ):
        raise ValueError(f"Expected a non-empty, regular file: {name}")


def check_entries(paths: set[str]) -> None:
    for name in ENTRIES:
        check_entry(name, paths)
    for root in (DOCS, PLUGINS):
        if (
            str(root) not in paths
            or root.resolve() != root.absolute()
            or not root.is_dir()
            or not index_pin(root)
        ):
            raise ValueError(f"Run make setup to initialize {root}")
        check_entry(str(root / ".git"))
    # CI can validate the registry without fetching third-party sources.
    for name in (
        ".gitmodules",
        "README.md",
        "registry.toml",
        "plugins/README.md",
        "tools/catalog.py",
        "tools/source.py",
        "plugins/unifyx_plugins/unifyx-delivery/intake.md",
        "plugins/unifyx_plugins/unifyx-delivery/planning.md",
        "plugins/unifyx_plugins/unifyx-delivery/delivery.md",
    ):
        check_entry(str(PLUGINS / name))


def check_reserved(path: Path, profile: str) -> None:
    """Keep guides, sample data and profile tests out of application code."""
    first = path.parts[0]
    if first == "docs":
        allowed = DOC_TYPES
    elif first == "examples":
        allowed = SAMPLE_TYPES
    elif first == profile and profile != "base":
        allowed = {".md"}
        if path.parts[1:2] == ("tests",):
            allowed = allowed | {".py"}
    else:
        allowed = {".md"}
    if (
        path.suffix not in allowed
        or path.resolve() != path.absolute()
        or os.access(path, os.X_OK)
    ):
        raise ValueError(f"Invalid file in reserved directory: {path}")
