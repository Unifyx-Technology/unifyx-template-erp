"""Resolve the current release and check fresh JUnit results by component."""

import os
import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from tools.scope import confirmed
from tools.scope import sensitive


def report_path(part):
    name = part.get("report")
    if not confirmed(name):
        raise ValueError(f"{part['path']}: missing report")
    path = Path(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or path.as_posix() != name
        or path.suffix != ".xml"
        or sensitive(name)
    ):
        raise ValueError("Use a relative JUnit .xml path inside the component")
    return Path(part["path"]) / path


def check_plan(config):
    if config.get("mode") != "project":
        return
    plan = config.get("delivery")
    ac = config.get("acceptance")
    if not isinstance(plan, dict) or not isinstance(ac, list) or not ac:
        raise ValueError(
            "Register [delivery] and [[acceptance]] in unifyx.toml"
        )
    for obj, fields in (
        (config, ("owner", "register")),
        (plan, ("version", "milestone", "issue", "prd", "tdd")),
    ):
        for field in fields:
            if not confirmed(obj.get(field)):
                raise ValueError(f"Confirm {field} for this release")
    version = plan["version"]
    branch = os.getenv("GITHUB_HEAD_REF") or os.getenv("GITHUB_REF_NAME", "")
    if (
        not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", version)
        or not re.fullmatch(r"#[1-9]\d*", plan["issue"])
        or (
            re.fullmatch(r"v?\d+\.\d+\.\d+(?:-.*)?", branch)
            and branch.removeprefix("v").split("-")[0] != version
        )
    ):
        raise ValueError(
            "Check delivery.version against the branch/tag and delivery.issue"
        )
    items = plan.get("requirements")
    if (
        not isinstance(items, list)
        or not items
        or not all(
            confirmed(x) and re.fullmatch(r"REQ-[a-zA-Z0-9_-]+ \S.*", x)
            for x in items
        )
    ):
        raise ValueError("Use requirements = ['REQ-01 description', ...]")
    required = {x.split()[0] for x in items}
    if len(required) != len(items):
        raise ValueError("Duplicate REQ")
    components = config["component"]
    paths = {part["path"] for part in components}
    for part in components:
        report_path(part)
    seen, covered, tests = set(), set(), set()
    for row in ac:
        if (
            not isinstance(row, dict)
            or not all(
                confirmed(row.get(key))
                for key in ("id", "requirement", "component", "scenario")
            )
            or not re.fullmatch(r"AC-[a-zA-Z0-9_-]+", row["id"])
            or row["id"] in seen
            or row["requirement"] not in required
            or row["component"] not in paths
            or ("manual" in row) == ("case" in row)
            or not confirmed(row.get("case", row.get("manual")))
        ):
            raise ValueError(
                "Check AC id, requirement, scenario, component and case or manual"
            )
        seen.add(row["id"])
        covered.add(row["requirement"])
        if "case" in row:
            key = (row["component"], row["case"])
            if key in tests:
                raise ValueError(
                    "Use distinct test cases for separate acceptance criteria"
                )
            tests.add(key)
    if covered != required or {part for part, _ in tests} != paths:
        raise ValueError(
            "Every REQ needs an AC and every component needs an automated AC"
        )


def snapshot(path):
    if path.resolve() != path.absolute():
        raise ValueError("Invalid report link")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError("Expected a regular JUnit report")
    info = path.stat()
    return info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size


def results(path):
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Split JUnit reports above 16 MiB")
    body = path.read_text(encoding="utf-8-sig")
    if "<!DOCTYPE" in body or "\0" in body:
        raise ValueError("Invalid JUnit XML")
    try:
        xml = ET.fromstring(body)
    except ET.ParseError as error:
        raise ValueError("Unreadable JUnit XML") from error
    if xml.tag not in {"testsuites", "testsuite"}:
        raise ValueError("Expected JUnit XML")
    if any(node.tag in {"failure", "error"} for node in xml.iter()):
        raise ValueError("JUnit reports failures")
    counts, passed = Counter(), set()
    success = {"", "pass", "passed", "success", "run", "completed"}

    def visit(node, skipped=False):
        states = {node.get(k, "").strip().lower() for k in ("status", "result")}
        if states & {"fail", "failed", "failure", "error", "broken"}:
            raise ValueError("JUnit reports failures")
        skipped |= node.find("skipped") is not None or bool(
            states & {"skip", "skipped", "ignored", "disabled", "notrun"}
        )
        if node.tag == "testcase":
            name = node.get("name", "")
            label = node.get("classname")
            case = f"{label}.{name}" if label else name
            counts[case] += 1
            if not skipped and name.strip() and states <= success:
                passed.add(case)
            return 1, int(skipped)

        total = omitted = 0
        for child in node:
            if child.tag in {"testsuite", "testsuites", "testcase"}:
                tests, skips = visit(child, skipped)
                total += tests
                omitted += skips
        if any(int(node.get(k, "0")) for k in ("failures", "errors")):
            raise ValueError("JUnit reports failures")
        # GoogleTest reports disabled tests separately from skipped tests.
        disabled = int(node.get("disabled", "0"))
        reported = int(node.get("skipped", omitted - disabled))
        if (
            int(node.get("tests", total)) != total
            or not 0 <= disabled <= omitted
            or reported + disabled != omitted
        ):
            raise ValueError("Inconsistent JUnit totals")
        return total, omitted

    try:
        visit(xml)
    except RecursionError as error:
        raise ValueError("Excessive JUnit nesting") from error
    return {case for case in passed if counts[case] == 1}


def run_tests(part, acceptance):
    path = report_path(part)
    before = snapshot(path)
    root = part["path"]
    subprocess.run(part["test"], cwd=root, check=True, timeout=600)
    if before == snapshot(path) or not path.exists():
        raise ValueError(f"{root}: missing or stale JUnit report")
    passed = results(path)
    for row in acceptance:
        if row["component"] != root:
            continue
        if "manual" in row:
            print(f"MANUAL {row['id']} {root} · release review required")
        elif row["case"] not in passed:
            raise ValueError(
                f"{root}: {row['id']} requires one executed, passing test: {row['case']}"
            )
        else:
            print(f"PASS {row['id']} {root} {row['case']}")
