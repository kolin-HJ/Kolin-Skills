import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

CLI = pathlib.Path(__file__).resolve().parents[1] / "bin/kolin-skills"


sys.path.insert(0, str(CLI.parent))
from kolin_skills.verify import observed


class VerifyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        self.git("init", "-q")
        self.map = self.root / ".kolin-verify.json"
        self.target = {"paths": ["feature.py"], "checks": [{"argv": ["python3", "feature.py"], "expect": "accepted"}]}
        self.map.write_text(json.dumps({"demo": self.target}))
        self.feature = self.root / "feature.py"
        self.feature.write_text("print('accepted')\n")
        self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=fixture", "-c", "user.email=test@example.org", *args],
                                       cwd=self.root, text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def verify(self, *args, status=0):
        proc = subprocess.run([CLI, "verify", *args], cwd=self.root, capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, status, proc.stderr)
        return proc.stdout

    def test_replay_rejects_stale_and_missing_evidence_and_preserves_unowned_files(self):
        self.assertIn("feature.py", self.verify("discover"))
        self.verify("doctor")
        self.verify("evidence", "demo", status=1)
        self.assertIn(self.git("rev-parse", "HEAD"), self.verify("run", "demo"))
        self.verify("evidence", "demo")
        self.feature.write_text("print('adjacent')\n")
        self.verify("evidence", "demo", status=1)
        self.commit()
        self.verify("evidence", "demo", status=1)
        self.verify("run", "demo", status=1)
        self.verify("evidence", "demo", status=1)
        self.verify("cleanup", "demo")
        self.assertTrue(self.feature.exists())

    def test_discovery_never_runs_a_command_and_doctor_finds_missing_dependencies(self):
        self.target["checks"][0]["argv"] = ["missing-test-binary"]
        self.map.write_text(json.dumps({"demo": self.target}))
        self.verify("discover")
        self.verify("doctor", status=1)

    def test_acceptance_uses_a_frozen_outcome_even_if_current_checks_agree_with_a_bug(self):
        self.target["accept"] = [{"argv": ["python3", "feature.py"], "exit": 0, "output": "accepted\n"}]
        self.map.write_text(json.dumps({"demo": self.target}))
        self.commit()
        base = self.git("rev-parse", "HEAD")
        self.verify("accept", "demo", "--baseline", base)
        self.feature.write_text("print('accepted'); print()\n")
        self.commit()
        self.verify("accept", "demo", "--baseline", base, status=1)
        self.feature.write_text("print('wrong')\n")
        self.map.write_text(self.map.read_text().replace("accepted", "wrong"))
        self.commit()
        self.verify("run", "demo")
        self.assertIn("Counterexample 1", self.verify("accept", "demo", "--baseline", base, status=1))

    def test_outcomes_count_retries_and_reported_interventions_without_retaining_output(self):
        self.feature.write_text("import os, sys\nprint('accepted private-output')\nsys.exit(int(os.getenv('DEMO_FAIL', '0')))\n")
        self.commit()
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, DEMO_FAIL="1"):
            self.verify("run", "demo", status=1)
        self.verify("run", "demo", "--intervention")
        summary = json.loads(self.verify("outcomes", "demo"))
        self.assertEqual([attempt["exit"] for attempt in summary["attempts"]], [1, 0])
        self.assertEqual(summary["reported_interventions"], 1)
        self.assertNotIn("private-output", json.dumps(summary))
        with patch.dict(os.environ, DEMO_FAIL="1"):
            self.verify("run", "demo", status=1)
        self.verify("evidence", "demo", status=1)

    def test_observe_requires_installed_entry_point_and_correct_revision(self):
        import os
        from unittest.mock import patch
        program = self.root / "tool"
        program.write_text("#!/bin/sh\necho healthy\n")
        program.chmod(0o755)
        self.target["observe"] = {"argv": ["demo-tool"], "source": "tool", "expect": "healthy"}
        self.map.write_text(json.dumps({"demo": self.target}))
        self.commit()
        revision = self.git("rev-parse", "HEAD")
        with tempfile.TemporaryDirectory() as installed, patch.dict(os.environ, PATH=installed + os.pathsep + os.environ["PATH"]):
            entry = pathlib.Path(installed) / "demo-tool"
            entry.symlink_to(program)
            self.verify("observe", "demo", "--revision", "a" * 40, status=1)
            self.verify("observe", "demo", "--revision", revision)
            self.assertEqual(json.loads(self.verify("outcomes", "demo"))["observations"][-1]["exit"], 0)
            self.verify("evidence", "demo", status=1)
            entry.unlink()
            entry.symlink_to("/bin/echo")
            self.verify("observe", "demo", "--revision", revision, status=1)

    def test_pr_body_picks_only_current_mapped_receipts(self):
        self.feature.write_text("print('accepted twice')\n")
        self.commit()
        command = [CLI.with_name("pr-body"), "HEAD~1", "--feature", "Demo=feature.py"]
        missing = subprocess.check_output(command, cwd=self.root, text=True)
        self.assertIn("kolin-skills verify run demo", missing)
        self.assertNotIn("exit 0 @", missing)
        self.verify("run", "demo")
        body = subprocess.check_output(command, cwd=self.root, text=True)
        self.assertIn(f"- Ran: `kolin-skills verify run demo` exit 0 @ {self.git('rev-parse', 'HEAD')}", body)

    def test_named_results_reject_passing_neighbors_of_skipped_tests(self):
        for argv, skipped, passed, duration in [
            (["node", "--test"], "ok 1 - save item # SKIP", "ok 2 - ", ""),
            (["node", "--test"], "﹣ save item", "✔ ", " (2.4ms)"),
            (["vitest"], "↓ save item", "✓ suite > ", " 2ms"),
        ]:
            check = {"argv": argv, "expect": "save item"}
            with self.subTest(passed=passed):
                self.assertFalse(observed(check, f"{skipped}\n{passed}save item draft{duration}"))
                self.assertTrue(observed(check, f"{passed}save item{duration}"))

    def test_skipped_unittest_does_not_count_as_observed(self):
        self.feature.write_text("import unittest\nclass Test(unittest.TestCase):\n    @unittest.skip('missing')\n    def test_required(self):\n        pass\n")
        self.target["checks"] = [{"argv": ["python3", "-m", "unittest", "-v", "feature.py"], "expect": "test_required"}]
        self.map.write_text(json.dumps({"demo": self.target}))
        self.commit()
        self.verify("run", "demo", status=1)

    def test_nested_inspection_reads_the_root_map(self):
        nested = self.root / "nested"
        nested.mkdir()
        validator = CLI.parents[1] / "skills/repo-standard/assets/check-pr-proof.mjs"
        request = {"head": self.git("rev-parse", "HEAD"), "changedFiles": ["feature.py"],
                   "body": "## Verification\n- Ran: `true` passed"}
        result = subprocess.check_output(["node", validator, "--inspect"], input=json.dumps(request), text=True, cwd=nested)
        self.assertEqual(json.loads(result)["required"], ["demo"])

    def test_direct_checkout_command_is_not_installed_evidence(self):
        tool = self.root / "dev"
        tool.write_text("#!/bin/sh\necho healthy\n")
        tool.chmod(0o755)
        self.target["observe"] = {"argv": ["./dev"], "source": "dev", "expect": "healthy"}
        self.map.write_text(json.dumps({"demo": self.target}))
        self.commit()
        self.verify("observe", "demo", "--revision", self.git("rev-parse", "HEAD"), status=1)

    def test_active_run_prevents_cleanup_or_an_overlapping_writer(self):
        import fcntl
        with (self.root / ".git/kolin-verify-demo.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.verify("cleanup", "demo", status=1)
            self.verify("run", "demo", status=1)
