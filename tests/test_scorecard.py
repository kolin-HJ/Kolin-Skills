import pathlib
import subprocess
import tempfile
import unittest

CLI = pathlib.Path(__file__).resolve().parents[1] / "bin/context-audit"
HEADER = "kind,case,revision,profile,outcome,evidence,seconds,usd,attempts,interventions,repeats,reviews,useful,delegated,rewrites,defects,correction"
BASE = "fix,a,abc1234,standard,accepted,proof/a,80,2,1,1,0,1,1,2,1,0,stale-claim"
FAST = "fix,a,abc1234,fast,accepted,proof/b,40,1,1,0,0,0,0,0,0,0,"


class ScorecardTests(unittest.TestCase):
    def score(self, *rows, flags=()):
        with tempfile.TemporaryDirectory() as home:
            path = pathlib.Path(home) / "runs.csv"
            path.write_text("\n".join((HEADER, *rows)) + "\n")
            return subprocess.run([str(CLI), "--scorecard", str(path), *flags], text=True, capture_output=True, timeout=10)

    def test_matched_profiles_include_failure_spend_and_repeat_feedback(self):
        failed = BASE.replace(",a,", ",b,").replace("accepted", "failed").replace(",80,2,", ",20,4,")
        result = self.score(BASE, failed, FAST, FAST.replace(",a,", ",b,"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("standard  1/2 accepted", result.stdout)
        self.assertIn("$6.00/accepted", result.stdout)
        self.assertIn("2/2 useful reviews", result.stdout)
        self.assertIn("2/4 rewrites", result.stdout)
        self.assertIn("stale-claim", result.stdout)
        self.assertIn("hold fast", result.stdout)
        self.assertNotIn("proof/a", result.stdout)

    def test_feedback_identifies_independent_evidence_without_printing_private_paths(self):
        same = BASE.replace("abc1234", "changed")
        self.assertNotIn("Propose", self.score(BASE, same).stdout)
        report = self.score(BASE, same, BASE.replace(",a,", ",b,"))
        self.assertIn("evidence rows 2, 4", report.stdout)
        self.assertNotIn("proof/a", report.stdout)

    def test_ablation_holds_more_interventions_and_unmatched_controls(self):
        rows = [row.replace(",a,", f",{case},") for case in "abcde" for row in (BASE, FAST)]
        args = ("--ablate", "review-size")
        good = self.score(*rows, flags=args)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertIn("review-size", good.stdout)
        self.assertIn("fast met time and cost targets", good.stdout)
        self.assertIn("unmatched", self.score(*rows[:-1], flags=args).stdout)
        rows[1] = FAST.replace(",1,0,0,0,0,", ",1,9,0,0,0,")
        held = self.score(*rows, flags=args)
        self.assertIn("more interventions", held.stdout)
        self.assertNotIn("fast met time and cost targets", held.stdout)

    def paired(self, last):
        paired = [row.replace(",a,", f",{case},") for case in "bcde" for row in (BASE, FAST)]
        return self.score(BASE, last, *paired)

    def test_matched_improvements_report_results_without_requesting_trials(self):
        result = self.paired(FAST)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("fast met time and cost targets", result.stdout)
        self.assertNotIn("trial", result.stdout)
        self.assertIn("5/5 first try", result.stdout)

    def test_no_recommendation_for_missing_cost_or_followup_or_regression(self):
        for row in (FAST.replace(",40,1,", ",40,,"), FAST[:-2] + ",",
                    FAST.replace("accepted", "critical"), FAST[:-2] + "1,"):
            result = self.paired(row)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("hold", result.stdout)
            self.assertNotIn("fast met time and cost targets", result.stdout)

    def test_invalid_data_never_looks_like_a_success(self):
        for row in (BASE, FAST.replace(",40,", ",NaN,"), FAST.replace(",40,", ",-1,"),
                    FAST.replace("proof/b", ""), FAST.replace("accepted", "maybe"),
                    FAST.replace(",1,0,0,0,0,", ",1,0,0,0,1,")):
            result = self.score(BASE, row)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("row 3", result.stderr)
            self.assertNotIn("proof/b", result.stderr)

    def test_mismatched_tasks_do_not_compete(self):
        result = self.score(BASE, FAST.replace("abc1234", "def5678"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("unmatched", result.stdout)
        self.assertNotIn("trial", result.stdout)

    def test_readiness_requires_distinct_observed_revisions_without_hidden_retries(self):
        import json
        with tempfile.TemporaryDirectory() as home:
            def assess():
                return subprocess.run([CLI, "--readiness", home], capture_output=True, text=True, check=True).stdout

            sample = {"repository": "a" * 64, "target": "smoke", "contract": "b" * 64, "reported_interventions": 0,
                      "attempts": [{"exit": 0, "started": 1, "seconds": 2}],
                      "observations": [{"exit": 0, "started": 4, "seconds": 1}]}
            for i in range(5):
                sample["head"] = f"{i:040x}"
                path = pathlib.Path(home) / f"{i}.json"
                path.write_text(json.dumps(sample))
            self.assertIn("eligible for human review", assess())
            for key, value in (("head", "0" * 40), ("repository", "c" * 64), ("observations", []), ("reported_interventions", 1),
                               ("attempts", [{"exit": 1}, *sample["attempts"]]), ("observations", [{"exit": 0, "started": 1}])):
                path.write_text(json.dumps({**sample, key: value}))
                self.assertIn("hold", assess())
                self.assertNotIn("eligible", assess())
