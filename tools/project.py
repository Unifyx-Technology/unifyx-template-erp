"""离线查看项目、核对本地入口或检查候选提交的外部发布记录。"""

import argparse
import os
import subprocess
import tomllib
from pathlib import Path

from tools import layout
from tools import standards
from tools.scope import confirmed


def text(row: object, key: str) -> str:
    value = row.get(key) if isinstance(row, dict) else None
    if not confirmed(value):
        raise ValueError(f"请填写有效的 {key}")
    return value


def scenarios(config: dict) -> list[dict]:
    rows = config.get("acceptance")
    if not isinstance(rows, list) or not rows:
        raise ValueError("请在 unifyx.toml 登记 [[acceptance]]")
    seen = set()
    for row in rows:
        key = text(row, "id")
        if key in seen:
            raise ValueError(f"验收编号重复 {key}")
        seen.add(key)
        if not isinstance(row, dict) or ("manual" in row) == ("case" in row):
            raise ValueError("每项验收须指定自动化用例 case 或人工方法 manual")
        text(row, "manual" if "manual" in row else "case")
    return rows


def status(config: dict) -> None:
    if config["mode"] == "template":
        print("模板模式 · 尚未登记业务交付")
        print("口述立项 · 谁遇到了什么问题？首期要改变什么？怎样验收？")
        print("先核对已有材料，只澄清影响范围、验收、成本、工期或授权的缺口。")
        print(
            "下一步 · 确认 docs/spec.md 的首个场景，在 unifyx.toml 登记项目。"
        )
        return
    plan = config.get("delivery")
    print(
        f"里程碑 {text(plan, 'milestone')} · 版本 {text(plan, 'version')} "
        f"· Issue {text(plan, 'issue')}"
    )
    print("已登记场景 · 本次未验证")
    for ac in scenarios(config):
        method = "人工" if "manual" in ac else "自动"
        print(
            f"{text(ac, 'requirement')} → {text(ac, 'id')} "
            f"· {method} · {text(ac, 'scenario')}"
        )
    print("下一步 · make doctor 检查准备情况，获准后用 make check 验证。")
    print("交接 · 按 docs/delivery.md 核对候选提交、证据和未验收项。")


def doctor(config: dict) -> None:
    standards.verify_pins()
    paths = standards.git("ls-files", "--cached", "-z")
    layout.check_entries(set(paths.split("\0")) - {""})
    for path in standards.SOURCES:
        head = standards.git("rev-parse", "--verify", "HEAD", cwd=path)
        if head != standards.index_pin(path):
            raise ValueError(f"{path} 的 HEAD 与项目锁定提交不符")
    if config["mode"] == "project":
        title = Path("README.md").read_text(encoding="utf-8").splitlines()[0]
        if "模板" in title:
            print("提醒 · README.md 仍使用模板标题，请核对项目说明。")
    print("本地入口和子模块指针一致。远端保护规则需另行核对。")


def release_check(config: dict, record: Path) -> None:
    if config["mode"] != "project":
        raise ValueError("仅适用于已登记验收场景的 project 项目")
    if (
        record.is_symlink()
        or not record.is_file()
        or record.resolve().is_relative_to(Path.cwd())
    ):
        raise ValueError("请提供仓库外的发布记录")
    if standards.git(
        "--no-optional-locks",
        "-c",
        "core.fsmonitor=false",
        "status",
        "--porcelain",
        "--untracked-files=all",
        "--ignore-submodules=none",
    ):
        raise ValueError("发布核对要求工作树干净，包括子模块和未跟踪文件")
    head = standards.git("rev-parse", "--verify", "HEAD^{commit}")
    with record.open("rb") as stream:
        data = tomllib.load(stream)
    if data.get("commit") != head or data.get("version") != text(
        config.get("delivery"), "version"
    ):
        raise ValueError("发布记录须匹配本次版本及 HEAD 完整提交 SHA")
    text(data, "approval")
    text(data, "rollback")
    pending = {text(ac, "id") for ac in scenarios(config) if "manual" in ac}
    manual = data.get("manual", [])
    if not isinstance(manual, list):
        raise ValueError("人工核验记录请使用 [[manual]]")
    for row in manual:
        key = text(row, "id")
        if key not in pending or row.get("passed") is not True:
            raise ValueError("人工核验项与计划不符、重复或未通过")
        text(row, "confirmed_by")
        text(row, "evidence")
        pending.remove(key)
    if pending:
        raise ValueError(f"缺少人工核验记录 {sorted(pending)}")
    print(f"{head} 发布记录格式与覆盖范围匹配。证据及授权须由负责人核实。")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("status")
    commands.add_parser("doctor")
    commands.add_parser("release-check").add_argument(
        "--record", type=Path, required=True
    )
    args = parser.parse_args(argv)
    try:
        layout.check_entry("unifyx.toml")
        with Path("unifyx.toml").open("rb") as stream:
            config = tomllib.load(stream)
        if config.get("mode") not in ("project", "template"):
            raise ValueError("请在 unifyx.toml 设置 mode")
        if args.action == "status":
            status(config)
        elif args.action == "doctor":
            doctor(config)
        else:
            release_check(config, args.record)
    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    main()
