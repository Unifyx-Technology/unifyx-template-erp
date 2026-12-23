"""Verify the selected profile and dispatch each registered component check."""

import argparse
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from pathlib import PurePosixPath

from tools.agent_files import CLAUDE_GUIDE
from tools.agent_files import CLAUDE_REVIEWER
from tools.agent_files import check_agent_file
from tools.delivery import check_plan
from tools.delivery import run_tests
from tools.erp_build import ROOT_FILES
from tools.erp_build import check_builds
from tools.erp_risks import check_risks
from tools.layout import GUIDES
from tools.layout import ROOTS
from tools.layout import TEMPLATE_ENTRIES
from tools.layout import check_entries
from tools.layout import check_entry
from tools.layout import check_reserved
from tools.scope import sensitive
from tools.standards import DOCS
from tools.standards import PLUGINS

STEPS = ("lint", "build", "test")
AGENT_DIRS = {".codex", ".agent", ".agents", ".claude"}
SCAFFOLD = {
    ".github",
    ".githooks",
    ".agents",
    ".codex",
    ".claude",
    "tools",
    "tests",
    "examples",
    "prompts",
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    ".gitmodules",
    "LICENSE",
    "NOTICE",
    "Makefile",
    "unifyx.toml",
    str(DOCS.parent),
    str(PLUGINS.parent),
}


def registry(config: dict) -> list[dict]:
    """Validate the registry without accessing the worktree or running checks."""
    profile = config.get("profile")
    if (
        not isinstance(profile, str)
        or not re.fullmatch("[a-z][a-z0-9-]*", profile)
        or profile in SCAFFOLD | ROOTS
    ):
        raise ValueError("Invalid profile directory")
    components = config.get("component", [])
    if config.get("mode") == "project":
        if not components or not isinstance(components, list):
            raise ValueError("Register at least one [[component]]")
        for key in ("owner", "register"):
            if not isinstance(config.get(key), str) or not config[key].strip():
                raise ValueError(f"Set {key} in unifyx.toml")
    elif config.get("mode") != "template" or "component" in config:
        raise ValueError("Set mode to project before adding components")
    roots = set()
    for item in components:
        if not isinstance(item, dict):
            raise ValueError("Expected a component table")
        root = item.get("path")
        if not isinstance(root, str) or not root.strip():
            raise ValueError("Missing component path")
        name = PurePosixPath(root)
        if (
            len(name.parts) != 2
            or name.parts[0] not in ROOTS
            or name.name in GUIDES
            or name.name.casefold() in AGENT_DIRS
            or not name.name.strip()
            or str(name) != root
            or ".." in name.parts
            or "\\" in root
            or not root.isprintable()
            or sensitive(root)
            or name in roots
        ):
            raise ValueError(f"Invalid or overlapping component path: {root}")
        roots.add(name)
        for step in STEPS:
            args = item.get(step)
            if (
                not isinstance(args, list)
                or not args
                or not all(isinstance(x, str) and x.strip() for x in args)
                or args[0] in {"true", "echo", ":"}
            ):
                raise ValueError(f"{root}: specify real {step} argv")
    names = {item["path"] for item in components}
    for item in components:
        deps = item.get("depends_on", [])
        if (
            not isinstance(deps, list)
            or not all(isinstance(d, str) and d in names for d in deps)
            or item["path"] in deps
            or len(deps) != len(set(deps))
        ):
            raise ValueError(f"{item['path']}: invalid depends_on")
    return components


def validate(config: dict, paths: set[str]) -> list[dict]:
    """A template check alone must never turn an unregistered app green."""
    components = registry(config)
    roots = {item["path"] for item in components}
    populated = set()
    reserved = {"docs", "examples", "prompts", ".claude"}
    profile = config["profile"]
    if profile != "base":
        required = {
            f"{profile}/{p}" for p in ("AGENTS.md", "README.md", "CHECKLIST.md")
        }
        if missing := required - paths:
            raise ValueError(f"Profile contract missing: {sorted(missing)}")
        tests = {
            p
            for p in paths
            if re.fullmatch(rf"{profile}/tests/test_[^/]+\.py", p)
        }
        if not tests:
            raise ValueError(f"Missing contract tests for {profile}")
        for name in sorted(required | tests):
            check_entry(name, paths)
        reserved.add(profile)
    if profile == "erp":
        check_builds(components, paths)
    for path in sorted(paths):
        if sensitive(path):
            raise ValueError(f"Restricted path: {path!r}")
        first = path.split("/", 1)[0]
        if first == str(PLUGINS.parent):
            if path != str(PLUGINS):
                raise ValueError(f"Only {PLUGINS} is allowed under plugins")
            continue
        if path == str(DOCS.parent) or path.startswith(f"{DOCS}/"):
            raise ValueError(f"Expected a single submodule at {DOCS}: {path!r}")
        if path == str(DOCS) or (profile == "erp" and path in ROOT_FILES):
            continue
        file = Path(path)
        if any(p.casefold() in AGENT_DIRS for p in file.parts[1:]):
            raise ValueError(f"Nested agent configuration: {path!r}")
        if first in {".codex", ".agents"} or path in {
            CLAUDE_GUIDE,
            CLAUDE_REVIEWER,
        }:
            check_agent_file(file, paths)
            continue
        if first == "prompts" and (
            not re.fullmatch(r"prompts/(?:[\w-]+/)*[\w-][\w -]*\.md", path)
            or sensitive(path.removesuffix(".md"))
        ):
            raise ValueError(f"Expected plain Markdown in prompts: {path!r}")
        if first == ".claude" and not re.fullmatch(
            r"\.claude/skills/[a-z0-9-]+/SKILL\.md"
            r"|\.claude/(?:rules|agents)/[a-z0-9-]+\.md",
            path,
        ):
            raise ValueError(f"Unexpected agent configuration: {path!r}")
        if first in reserved or (first in ROOTS and file.name in GUIDES):
            check_reserved(file, profile)
            continue
        if first in SCAFFOLD or ("/" not in path and path.endswith(".md")):
            continue
        root = "/".join(file.parts[:2])
        if root not in roots or len(file.parts) < 3:
            raise ValueError(f"{path!r} has no component in unifyx.toml")
        if profile == "erp" and path in {
            f"{root}/Dockerfile",
            f"{root}/.dockerignore",
        }:
            continue
        if file.is_file() and not file.is_symlink():
            populated.add(root)
    if missing := roots - populated:
        raise ValueError(f"No implementation files in {sorted(missing)}")
    return components


def run(step: str) -> None:
    data = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    )
    paths = {os.fsdecode(p) for p in data.split(b"\0") if p}
    check_entries(paths)
    with Path("unifyx.toml").open("rb") as stream:
        config = tomllib.load(stream)
    if config.get("mode") == "template":
        for name in TEMPLATE_ENTRIES:
            check_entry(name, paths)
    components = validate(config, paths)
    check_plan(config)
    if components and config["profile"] == "erp":
        check_risks(components, config["acceptance"])
    if step == "doctor":
        return
    if step == "lint":
        subprocess.run([sys.executable, "tools/forms.py"], check=True)
        license_path = DOCS / "LICENSE"
        if Path("LICENSE").read_bytes() != license_path.read_bytes():
            raise ValueError(
                f"Review the license change against {license_path}"
            )
    profile = config["profile"]
    if profile != "base":
        if step == "build":
            subprocess.run(
                [sys.executable, "-m", "compileall", "-q", "-f", profile],
                check=True,
            )
        if step == "test":
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    f"{profile}/tests",
                    "-v",
                ],
                check=True,
            )
    for component in components:
        root = Path(component["path"])
        if root.resolve() != root.absolute() or not root.is_dir():
            raise ValueError(f"Invalid component directory: {root}")
        print(f"{step}: {root}", flush=True)
        if step == "test":
            run_tests(component, config["acceptance"])
        else:
            subprocess.run(component[step], cwd=root, check=True, timeout=600)
    if not components:
        print(
            f"{step}: {config['profile']} scaffold only; no application registered."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=(*STEPS, "doctor"))
    try:
        run(parser.parse_args().step)
    except (
        ValueError,
        RuntimeError,
        OSError,
        subprocess.SubprocessError,
    ) as error:
        raise SystemExit(str(error)) from error
