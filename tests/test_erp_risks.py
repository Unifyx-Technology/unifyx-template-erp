"""Verify coverage declarations independently of the product test runner."""

import unittest

from tools.erp_risks import check_risks

STOCK = "services/stock"
WRITE = ["success", "authorization", "idempotency", "atomicity"]


def mapped(*checks, component=STOCK):
    return {
        "component": component,
        "case": f"stock.test_{checks[0]}",
        "checks": list(checks),
    }


class ErpRiskTest(unittest.TestCase):
    def test_non_business_component_explicitly_opts_out(self):
        check_risks(
            [{"path": STOCK, "risks": []}],
            [{"component": STOCK, "case": "format.test_date"}],
        )
        with self.assertRaisesRegex(ValueError, "risks"):
            check_risks([{"path": STOCK}], [])

    def test_combine_automated_cases_for_a_component(self):
        check_risks(
            [{"path": STOCK, "risks": ["inventory", "posting", "scoped"]}],
            [
                mapped(*WRITE),
                mapped("concurrency", "isolation"),
                mapped("reversal", "reconciliation"),
                {"component": STOCK, "manual": "核对单据页面"},
            ],
        )

    def test_every_required_check_is_enforced(self):
        for risk, checks in {
            "write": WRITE,
            "inventory": [*WRITE, "concurrency"],
            "posting": [*WRITE, "reversal", "reconciliation"],
            "scoped": ["isolation"],
        }.items():
            for missing in checks:
                with self.subTest(risk=risk, missing=missing):
                    other = [mapped(c) for c in checks if c != missing]
                    with self.assertRaisesRegex(ValueError, missing):
                        check_risks([{"path": STOCK, "risks": [risk]}], other)

    def test_no_cross_component_credit(self):
        components = [
            {"path": path, "risks": ["scoped"]}
            for path in (STOCK, "services/orders")
        ]
        with self.assertRaisesRegex(ValueError, STOCK):
            check_risks(
                components, [mapped("isolation", component="services/orders")]
            )

    def test_checks_require_an_automated_case(self):
        for fields in (
            {},
            {"manual": "核对隔离"},
            {"case": " "},
            {"manual": "核对隔离", "case": "test_access"},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                check_risks(
                    [{"path": STOCK, "risks": ["scoped"]}],
                    [{"component": STOCK, "checks": ["isolation"], **fields}],
                )

    def test_reject_malformed_or_inconsistent_declarations(self):
        for risks in ("write", None, [{}], ["unknown"], ["write", "write"]):
            with self.subTest(risks=risks), self.assertRaises(ValueError):
                check_risks([{"path": STOCK, "risks": risks}], [mapped(*WRITE)])
        for checks in (
            "isolation",
            None,
            [[]],
            ["other"],
            ["isolation"] * 2,
            ["concurrency"],
        ):
            with self.subTest(checks=checks), self.assertRaises(ValueError):
                check_risks(
                    [{"path": STOCK, "risks": ["scoped"]}],
                    [
                        mapped("isolation"),
                        {**mapped("isolation"), "checks": checks},
                    ],
                )
        with self.assertRaises(ValueError):
            check_risks([], [mapped("isolation")])
