"""Exercise remote checks with local fixtures only."""

import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tools.protection import main

ORIGIN = "git@github.com:example/test.git"
REPO = {"default_branch": "release/stable"}
CHECKS = ["PR / lint", "PR / build", "PR / test"]
RULES = [
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {"type": "update"},
    {
        "type": "pull_request",
        "parameters": {"required_review_thread_resolution": True},
    },
    {
        "type": "required_status_checks",
        "parameters": {
            "strict_required_status_checks_policy": True,
            "required_status_checks": [
                {"context": c, "integration_id": 15368} for c in CHECKS
            ],
        },
    },
]
CLASSIC = {
    "required_pull_request_reviews": {},
    "required_conversation_resolution": {"enabled": True},
    "restrictions": {"teams": [{"slug": "maintainers"}]},
    "allow_force_pushes": {"enabled": False},
    "allow_deletions": {"enabled": False},
    "required_status_checks": {"strict": True, "contexts": CHECKS},
}


class ProtectionTest(unittest.TestCase):
    def inspect(self, *responses, origin=ORIGIN, push=ORIGIN):
        args = [origin, push] + [
            r if isinstance(r, Exception) else json.dumps(r) for r in responses
        ]
        out = io.StringIO()
        with (
            patch("subprocess.check_output", side_effect=args) as run,
            redirect_stdout(out),
        ):
            code = main()
        self.calls = [list(call.args[0]) for call in run.call_args_list]
        return code, out.getvalue()

    def test_only_get_effective_rules_when_complete(self):
        code, message = self.inspect(
            REPO, RULES, push="https://github.com/example/test"
        )
        self.assertEqual(code, 0)
        self.assertIn("release/stable", message)
        self.assertEqual(
            self.calls[0], ["git", "remote", "get-url", "--all", "origin"]
        )
        self.assertEqual(
            self.calls[1],
            ["git", "remote", "get-url", "--push", "--all", "origin"],
        )
        gh = ["gh", "api", "--hostname", "github.com", "--method", "GET"]
        self.assertEqual(
            self.calls[2:],
            [
                [*gh, "repos/example/test"],
                [*gh, "repos/example/test/rules/branches/release%2Fstable"],
            ],
        )

    def test_reject_untrusted_or_ambiguous_targets_before_api(self):
        for url in (
            "git@github.com.evil:a/t",
            "https://github.com/a/..",
            "file:///a/t",
            f"{ORIGIN}\n{ORIGIN}",
            "https://token@github.com/a/t",
            "https://github.com/a/t?x",
        ):
            with self.subTest(url=url):
                code, message = self.inspect(origin=url)
                self.assertEqual(code, 2)
                self.assertNotIn(url, message)
                self.assertTrue(all(call[0] == "git" for call in self.calls))
        self.assertEqual(
            self.inspect(push="git@github.com:other/repo.git")[0], 2
        )

    def test_classic_and_combined_protection(self):
        self.assertEqual(self.inspect(REPO, [], CLASSIC)[0], 0)
        self.assertEqual(
            self.calls[-1][-1],
            "repos/example/test/branches/release%2Fstable/protection",
        )
        self.assertEqual(
            self.inspect(
                REPO, RULES[1:], {"allow_deletions": {"enabled": False}}
            )[0],
            0,
        )

    def test_missing_or_relaxed_classic_rules_fail(self):
        for key in CLASSIC:
            with self.subTest(key=key):
                self.assertEqual(
                    self.inspect(REPO, [], {**CLASSIC, key: None})[0], 1
                )
        for setting in (
            {"strict": False, "contexts": CHECKS},
            {"strict": True, "contexts": CHECKS[1:]},
        ):
            code, message = self.inspect(
                REPO, [], {**CLASSIC, "required_status_checks": setting}
            )
            self.assertEqual(code, 1)
            self.assertIn("PR / lint" if setting["strict"] else "同步", message)

    def test_effective_rules_require_all_checks_and_discussions(self):
        for index in range(len(RULES)):
            self.assertEqual(
                self.inspect(REPO, RULES[:index] + RULES[index + 1 :], {})[0], 1
            )
        rules = [*RULES[:3], {"type": "pull_request"}, RULES[-1]]
        self.assertEqual(self.inspect(REPO, rules, {})[0], 1)

    def test_no_success_when_lookup_is_inconclusive(self):
        failure = subprocess.CalledProcessError(1, "gh")
        for responses in (
            [failure],
            [{}, RULES],
            [REPO, {}],
            [REPO, failure],
            [REPO, [], failure],
        ):
            self.assertEqual(self.inspect(*responses)[0], 2)

    def test_check_name_cannot_supply_a_branch_rule(self):
        statuses = {"strict": True, "contexts": [*CHECKS, "PR"]}
        classic = {
            **CLASSIC,
            "required_pull_request_reviews": None,
            "required_status_checks": statuses,
        }
        self.assertEqual(self.inspect(REPO, [], classic)[0], 1)
