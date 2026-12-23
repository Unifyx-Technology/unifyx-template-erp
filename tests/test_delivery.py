"""Trace a spoken request to an actual component report."""

import copy
import io
import os
import sys
import tempfile
import unittest
from contextlib import chdir
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import delivery
from tools import scope

ORDER = "services/orders"
CONFIG = {
    "mode": "project",
    "profile": "base",
    "owner": "@team",
    "register": "PJ-1",
    "delivery": {
        "version": "1.0.0",
        "milestone": "下单",
        "issue": "#4",
        "prd": "PRD v1",
        "tdd": "TDD v2",
        "requirements": ["REQ-1 提交订单"],
    },
    "component": [{"path": ORDER, "report": "build/result.xml"}],
    "acceptance": [
        {
            "id": "AC-1",
            "requirement": "REQ-1",
            "scenario": "有效订单可提交",
            "component": ORDER,
            "case": "Order.valid",
        },
        {
            "id": "AC-2",
            "requirement": "REQ-1",
            "scenario": "拒绝空白收货人",
            "component": ORDER,
            "case": "Order.blank",
        },
        {
            "id": "AC-3",
            "requirement": "REQ-1",
            "scenario": "保留其他输入",
            "component": ORDER,
            "manual": "手机上更正并核对字段",
        },
    ],
}
GOOD = '<testcase classname="Order" name="valid"/>'
BLANK = '<testcase classname="Order" name="blank"/>'


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GITHUB_HEAD_REF="1.0.0"))
        self.plan = copy.deepcopy(CONFIG)

    def test_version_plan_and_task(self):
        delivery.check_plan(self.plan)
        delivery.check_plan({"mode": "template"})
        task = dict(
            self.plan["delivery"],
            acceptance=[
                "AC-1 有效订单可提交",
                "AC-2 拒绝空白收货人",
                "AC-3 保留其他输入",
            ],
        )
        scope.match_plan(self.plan, task)
        for key, bad in (
            ("prd", "待确认"),
            ("issue", "#5"),
            ("requirements", ["REQ-1 其他内容"]),
            ("acceptance", task["acceptance"][:1]),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                scope.match_plan(self.plan, dict(task, **{key: bad}))

    def test_invalid_registration(self):
        for key, value in (
            ("version", "1.2.0"),
            ("prd", "待确认"),
            ("tdd", "TBD"),
            ("issue", "n/a"),
            ("milestone", ""),
            ("requirements", ["REQ-2 另一个需求"]),
            ("requirements", ["REQ-1 a", "REQ-2 b"]),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                delivery.check_plan(
                    dict(
                        self.plan,
                        delivery=dict(self.plan["delivery"], **{key: value}),
                    )
                )
        for field, bad in (
            ("id", "AC-1"),
            ("requirement", "REQ-9"),
            ("case", "Order.valid"),
            ("component", "apps/missing"),
            ("manual", "观察"),
            ("scenario", ""),
        ):
            with self.subTest(key=field), self.assertRaises(ValueError):
                p = copy.deepcopy(self.plan)
                p["acceptance"][1][field] = bad
                delivery.check_plan(p)
        for report in (
            "../out.xml",
            "/tmp/off.xml",
            "build/bad.txt",
            ".git/a.xml",
        ):
            with self.subTest(report=report), self.assertRaises(ValueError):
                p = copy.deepcopy(self.plan)
                p["component"][0]["report"] = report
                delivery.check_plan(p)

    def test_manual_alone_cannot_replace_component_testing(self):
        self.plan["acceptance"] = self.plan["acceptance"][-1:]
        with self.assertRaises(ValueError):
            delivery.check_plan(self.plan)

    def test_business_state_is_not_a_placeholder(self):
        self.plan["acceptance"][0]["scenario"] = "订单进入待确认状态"
        delivery.check_plan(self.plan)

    def test_nested_junit_counts_and_skips(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "r.xml"
        body = (
            '<testsuites tests="4" skipped="2"><testsuite tests="3">'
            f'<testsuite tests="1">{GOOD}</testsuite>'
            '<testsuite tests="2" skipped="2">'
            '<testcase name="a"><skipped/></testcase>'
            '<testcase name="b" result="skipped"/></testsuite></testsuite>'
            f'<testsuite tests="1">{BLANK}</testsuite></testsuites>'
        )
        path.write_text(body)
        self.assertEqual(delivery.results(path), {"Order.valid", "Order.blank"})
        path.write_text(
            f'<testsuite tests="2" disabled="1" skipped="0">{GOOD}'
            '<testcase name="b" status="notrun" result="suppressed"/></testsuite>'
        )
        self.assertEqual(delivery.results(path), {"Order.valid"})
        for bad in (
            body.replace('tests="4"', 'tests="5"'),
            body.replace('tests="3"', 'tests="0"'),
            body.replace('skipped="2"', 'skipped="1"'),
            f'<testsuite tests="1" skipped="1">{GOOD}</testsuite>',
            f'<testsuite disabled="1">{GOOD}</testsuite>',
            f'<testsuite disabled="1" skipped="-1">{GOOD}</testsuite>',
            f'<testsuite tests="zero">{GOOD}</testsuite>',
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                path.write_text(bad)
                delivery.results(path)

    def test_failure_status_outside_acceptance_blocks_the_suite(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "r.xml"
        for flag in ('status="Failed"', 'result="error"'):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                path.write_text(
                    f'<testsuite>{GOOD}<testcase name="other" {flag}/></testsuite>'
                )
                delivery.results(path)

    def test_real_invocation_requires_a_fresh_complete_report(self):
        self.enterContext(
            chdir(self.enterContext(tempfile.TemporaryDirectory()))
        )
        root = Path(ORDER)
        (root / "build").mkdir(parents=True)

        def check(cases):
            script = (
                "print('no report')"
                if cases is None
                else (
                    "from pathlib import Path; Path('build/result.xml').write_text("
                    + repr(
                        "<testsuites><testsuite>"
                        + cases
                        + "</testsuite></testsuites>"
                    )
                    + ")"
                )
            )
            part = dict(
                self.plan["component"][0], test=[sys.executable, "-c", script]
            )
            delivery.run_tests(part, self.plan["acceptance"])

        output = self.enterContext(redirect_stdout(io.StringIO()))
        check(GOOD + BLANK)
        self.assertIn("PASS AC-2", output.getvalue())
        self.assertIn("MANUAL AC-3", output.getvalue())
        for cases in (
            None,
            "",
            GOOD,
            GOOD + BLANK * 2,
            GOOD + '<testcase name="Order.blank"><skipped/></testcase>',
            GOOD + BLANK + '<testcase name="third"><failure/></testcase>',
            GOOD + BLANK.replace("/>", ' status="notrun"/>'),
            "<invalid>",
        ):
            with self.subTest(cases=cases), self.assertRaises(ValueError):
                check(cases)
        target = Path("real")
        target.write_text("do not touch")
        root.joinpath("build/result.xml").rename("old")
        root.joinpath("build/result.xml").symlink_to(target.resolve())
        with self.assertRaises(ValueError):
            check(GOOD + BLANK)
        self.assertEqual(target.read_text(), "do not touch")
