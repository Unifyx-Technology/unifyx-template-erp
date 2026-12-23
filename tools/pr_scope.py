"""从 GitHub PR 事件读取任务单并检查合并结果。"""

import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from tools.scope import git


def task_block(body: str) -> str:
    if not isinstance(body, str):
        raise ValueError
    blocks = []
    fence = None
    for line in body.splitlines():
        marker = line.strip()
        if not marker.startswith("```"):
            if fence == "```toml":
                blocks[-1].append(line)
        elif fence is None:
            fence = marker
            if marker == "```toml":
                blocks.append([])
        elif marker == "```":
            fence = None
        else:
            raise ValueError
    if fence or len(blocks) != 1 or not blocks[0]:
        raise ValueError
    return "\n".join(blocks[0]) + "\n"


def main() -> int:
    try:
        event = Path(os.environ["GITHUB_EVENT_PATH"]).read_text(
            encoding="utf-8"
        )
        pr = json.loads(event)["pull_request"]
        base = pr["base"]["sha"]
        if not re.fullmatch(r"[a-fA-F0-9]{40}", base):
            raise ValueError
        if pr["user"]["login"] == "dependabot[bot]":
            diff = git(
                "diff",
                "--raw",
                "--no-abbrev",
                "--no-renames",
                "--no-ext-diff",
                "--ignore-submodules=none",
                "-z",
                base,
                "HEAD",
                "--",
            )
            if re.fullmatch(
                rb":160000 160000 [0-9a-f]{40} [0-9a-f]{40} M\0"
                rb"(?:docs/unifyx-docs|plugins/unifyx-plugins)\0",
                diff,
            ):
                print(
                    "Dependabot 仅更新一个已有的公司子模块指针，跳过任务单检查"
                )
                return 0
        task = task_block(pr["body"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.toml"
            if path.resolve().is_relative_to(Path.cwd()):
                raise ValueError
            path.write_text(task, encoding="utf-8")
            script = Path(__file__).resolve().with_name("scope.py")
            cmd = [sys.executable, "-I", str(script), "--task", path]
            result = subprocess.run([*cmd, "--base", base]).returncode
            output = os.environ.get("UNIFYX_SCOPE_OUTPUT")
            if result == 0 and output:
                issue = tomllib.loads(task)["issue"]
                if not re.fullmatch(r"#[1-9][0-9]*", issue):
                    raise ValueError
                with Path(output).open("a", encoding="utf-8") as stream:
                    print(f"issue={issue[1:]}", file=stream)
            return result
    except (
        KeyError,
        TypeError,
        ValueError,
        OSError,
        subprocess.CalledProcessError,
    ):
        print("请检查 PR 基线和正文中唯一的 toml 任务代码块", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
