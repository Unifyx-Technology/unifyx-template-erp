"""Inspect protection of the GitHub origin's default branch, using GET only."""

import json
import re
import subprocess
from urllib.parse import quote

CHECKS = {"PR / lint", "PR / build", "PR / test"}
REQUIRED = CHECKS | {
    "PR",
    "讨论解决",
    "严格同步",
    "限制更新",
    "禁止强推",
    "禁止删除",
}


def _read(*args):
    return subprocess.check_output(
        args, text=True, stderr=subprocess.DEVNULL, timeout=30
    ).removesuffix("\n")


def _origin(*options):
    url = _read("git", "remote", "get-url", *options, "--all", "origin")
    match = re.fullmatch(
        r"(?:git@github\.com:|ssh://git@github\.com/|https://github\.com/)"
        r"([A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+)/?",
        url,
    )
    if not match:
        raise ValueError
    repo = match[1].removesuffix(".git")
    if repo.split("/")[1] in ("", ".", ".."):
        raise ValueError
    return repo


def _get(endpoint):
    return json.loads(
        _read(
            "gh", "api", "--hostname", "github.com", "--method", "GET", endpoint
        )
    )


def _effective(rules):
    if not isinstance(rules, list):
        raise ValueError
    found = set()
    for rule in rules:
        kind = rule["type"]
        params = rule.get("parameters", {})
        if kind == "pull_request":
            found.add("PR")
            if params.get("required_review_thread_resolution") is True:
                found.add("讨论解决")
        elif kind == "required_status_checks":
            if params.get("strict_required_status_checks_policy") is True:
                found.add("严格同步")
            checks = params.get("required_status_checks", [])
            found.update(CHECKS.intersection(c["context"] for c in checks))
        elif kind == "update":
            found.add("限制更新")
        elif kind == "deletion":
            found.add("禁止删除")
        elif kind == "non_fast_forward":
            found.add("禁止强推")
    return found


def _classic(data):
    found = set()
    if isinstance(data.get("required_pull_request_reviews"), dict):
        found.add("PR")
    if isinstance(data.get("restrictions"), dict):
        found.add("限制更新")
    if (data.get("required_conversation_resolution") or {}).get(
        "enabled"
    ) is True:
        found.add("讨论解决")
    if (data.get("allow_force_pushes") or {}).get("enabled") is False:
        found.add("禁止强推")
    if (data.get("allow_deletions") or {}).get("enabled") is False:
        found.add("禁止删除")
    checks = data.get("required_status_checks") or {}
    if checks.get("strict") is True:
        found.add("严格同步")
    found.update(CHECKS.intersection(checks.get("contexts", [])))
    found.update(
        CHECKS.intersection(c["context"] for c in checks.get("checks", []))
    )
    return found


def main() -> int:
    stage = "github.com 的唯一 origin 读写地址"
    try:
        repo = _origin()
        if repo.casefold() != _origin("--push").casefold():
            raise ValueError
        stage = f"{repo} 默认分支"
        root = f"repos/{repo}"
        branch = _get(root)["default_branch"]
        if not branch or not branch.isprintable() or branch in (".", ".."):
            raise ValueError
        name = quote(branch, safe="")
        stage = f"{repo} {branch} 生效规则"
        missing = REQUIRED - _effective(_get(f"{root}/rules/branches/{name}"))
        if missing:
            stage = f"经典分支保护，待核对 {', '.join(sorted(missing))}"
            missing -= _classic(_get(f"{root}/branches/{name}/protection"))
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ):
        print(f"无法核实 {stage}，请检查 origin、gh 身份及规则读取权限。")
        return 2
    if missing:
        print(f"{repo} {branch} 缺少保护项 {', '.join(sorted(missing))}")
        return 1
    print(
        f"{repo} {branch} 保护项齐全。管理员、允许更新及绕过规则的人员需另行核对。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
