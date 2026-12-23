"""按任务单检查 Git 变更路径，不执行任务单中的命令。"""

import argparse
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path


def sensitive(path: str) -> bool:
    suffixes = (".pem", ".key", ".p12", ".pfx", ".db")
    for part in path.casefold().split("/"):
        if part in {
            ".git",
            ".ssh",
            ".aws",
            ".gnupg",
            ".env",
            "id_rsa",
            "id_ed25519",
            "id_ecdsa",
            "id_dsa",
            "credentials.json",
            "secrets",
            "backups",
        }:
            return True
        if part.startswith(".env.") and part != ".env.example":
            return True
        if ".sqlite" in part or part.endswith(suffixes):
            return True
    return False


def confirmed(value) -> bool:
    return (
        isinstance(value, str)
        and value.isprintable()
        and value.strip().lower()
        not in {
            "",
            "-",
            "?",
            "tbd",
            "todo",
            "pending",
            "n/a",
            "未确认",
            "待确认",
            "待定",
            "待填写",
        }
    )


def match_plan(config: dict, task: dict, *, partial=False) -> None:
    """Compare the redacted PR snapshot, never execute its checks."""
    if config.get("mode") != "project":
        return
    plan = config.get("delivery")
    rows = config.get("acceptance")
    if (
        not isinstance(plan, dict)
        or not isinstance(rows, list)
        or not rows
        or not all(isinstance(row, dict) for row in rows)
    ):
        raise ValueError("请先登记版本与验收条件")
    for key in ("issue", "prd", "tdd"):
        if task.get(key) != plan.get(key):
            raise ValueError(f"任务单 {key} 与本次交付不一致")
    items = plan.get("requirements")
    if not isinstance(items, list) or not all(
        isinstance(x, str) for x in items
    ):
        raise ValueError("请先登记版本需求")
    expected = {
        f"{row.get('id')} {row.get('scenario')}": row.get("requirement")
        for row in rows
    }
    for key, values in (("requirements", items), ("acceptance", expected)):
        selected = set(task[key])
        if (
            len(selected) != len(task[key])
            or not selected <= set(values)
            or (not partial and selected != set(values))
        ):
            raise ValueError(f"任务单 {key} 与本次交付不一致")
    if {expected[x] for x in task["acceptance"]} != {
        x.split()[0] for x in task["requirements"]
    }:
        raise ValueError("请核对任务单 REQ 与 AC 的对应关系")


def load_paths(file: Path, *, partial=False) -> list[str]:
    with file.open("rb") as stream:
        task = tomllib.load(stream)
    for key in ("issue", "goal", "prd", "tdd"):
        value = task.get(key)
        if not confirmed(value):
            raise ValueError(f"{key} 须为明确的非空文本")
    if not re.fullmatch(r"#[1-9]\d*", task["issue"]):
        raise ValueError("issue 须填写 GitHub Issue 编号，如 #318")
    for key in (
        "requirements",
        "acceptance",
        "checks",
        "stop_when",
        "allowed_paths",
    ):
        items = task.get(key)
        if not isinstance(items, list) or not items:
            raise ValueError(f"{key} 须为非空列表")
        for item in items:
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"{key} 各项须为非空文本")
    for key, prefix in (("requirements", "REQ"), ("acceptance", "AC")):
        if not all(re.match(rf"{prefix}-[a-zA-Z0-9]", s) for s in task[key]):
            raise ValueError(f"{key} 各项须以 {prefix}- 编号开头")
    for index, path in enumerate(task["allowed_paths"], 1):
        if (
            path != path.strip()
            or re.search(r"[\\:*?{}\[\]\x00-\x1f]", path)
            or {"", ".", ".."}.intersection(path.removesuffix("/").split("/"))
            or sensitive(path)
        ):
            raise ValueError(f"allowed_paths 第 {index} 项须为非敏感相对路径")
    config = Path("unifyx.toml")
    if config.is_file():
        with config.open("rb") as stream:
            match_plan(tomllib.load(stream), task, partial=partial)
    return task["allowed_paths"]


def git(*args: str) -> bytes:
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        stderr=subprocess.DEVNULL,
        env={**os.environ, "GIT_ALLOW_PROTOCOL": ""},
    )


def changed_paths(base: str) -> set[str]:
    if not re.fullmatch(r"[0-9a-fA-F]{40}", base):
        raise ValueError("--base 需要任务开始时记录的完整提交 SHA")
    if git("rev-parse", "--show-prefix") != b"\n":
        raise ValueError("请在 Git 仓库根目录运行")
    commit = git(
        "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}"
    )
    sha = commit.strip().decode("ascii")
    git("merge-base", "--is-ancestor", sha, "HEAD")
    # 分层取并集，防止暂存与工作区互相抵消。关闭重命名检测以取得新旧两个路径。
    diff = (
        "diff",
        "--name-only",
        "-z",
        "--no-renames",
        "--no-ext-diff",
        "--ignore-submodules=none",
    )
    outputs = (
        git(*diff, sha, "HEAD", "--"),
        git(*diff, "--cached", "HEAD", "--"),
        git(*diff, "--"),
        git("ls-files", "--others", "--exclude-standard", "-z"),
    )
    return {os.fsdecode(p) for data in outputs for p in data.split(b"\0") if p}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--partial", action="store_true", help="本地核对同一版本的子任务"
    )
    parser.add_argument("--task", required=True, type=Path, help="任务单 TOML")
    parser.add_argument("--base", required=True, help="开始工作前的基线提交")
    args = parser.parse_args()
    try:
        if args.task.resolve().is_relative_to(Path.cwd()):
            raise ValueError("请把任务单放在仓库之外")
        allowed = load_paths(args.task, partial=args.partial)
        changed = changed_paths(args.base)
        if "unifyx.toml" in changed and Path("unifyx.toml").is_file():
            old = git("ls-tree", args.base, "--", "unifyx.toml")
            if old:
                before = tomllib.loads(
                    git("show", args.base + ":unifyx.toml").decode()
                )
                now = tomllib.loads(
                    Path("unifyx.toml").read_text(encoding="utf-8")
                )
                if (
                    before.get("mode") == "project"
                    and now.get("mode") != "project"
                ):
                    raise ValueError("业务项目不得退回模板模式")
    except (UnicodeError, tomllib.TOMLDecodeError):
        parser.error("任务单须为有效的 UTF-8 TOML")
    except OSError as exc:
        parser.error(f"无法读取任务单或启动 Git，{exc.strerror}")
    except subprocess.CalledProcessError:
        parser.error("请检查 Git 仓库，确认 --base 可解析且为 HEAD 的祖先")
    except ValueError as exc:
        parser.error(str(exc))

    dirs = tuple(p for p in allowed if p.endswith("/"))
    failed = False
    for path in sorted(changed):
        if sensitive(path):
            print(f"敏感路径 {path!r}", file=sys.stderr)
        elif path not in allowed and not path.startswith(dirs):
            print(f"超出范围 {path!r}", file=sys.stderr)
        else:
            continue
        failed = True
    if not failed:
        print(f"范围检查通过，共 {len(changed)} 个变更路径")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
