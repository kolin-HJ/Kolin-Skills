import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

QUEUE = pathlib.Path(__file__).resolve().parent.parent / "bin/staging-queue"
FAKE_GH = """#!/bin/sh
case "$*" in
  *"--base staging --state open"*) cat "$GH_DATA/open.json";;
  *"--base staging --state merged"*) cat "$GH_DATA/merged.json";;
  *"--base main --state merged"*) cat "$GH_DATA/releases.json";;
  *) echo "unexpected gh $*" >&2; exit 1;;
esac
"""


class StagingQueueTests(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        (self.root / "bin").mkdir()
        gh = self.root / "bin/gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.env = {
            **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
            "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}", "GH_DATA": str(self.root),
            "GIT_CONFIG_GLOBAL": "/dev/null",
        }
        self.repo = self.root / "repo"
        self.git(self.root, "init", "-q", "--bare", "origin.git")
        self.git(self.root, "init", "-q", "-b", "main", "repo")
        self.git(self.repo, "remote", "add", "origin", "../origin.git")
        self.commit("start")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.write("open", [])
        self.write("releases", [])

    def git(self, cwd, *args):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *identity, *args], cwd=cwd, env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message):
        self.git(self.repo, "commit", "-q", "--allow-empty", "-m", message)
        return self.git(self.repo, "rev-parse", "HEAD")

    def write(self, name, rows):
        (self.root / f"{name}.json").write_text(json.dumps(rows))

    def merge_to_staging(self, count):
        rows = [
            {"number": number, "title": f"Change {number}", "mergeCommit": {"oid": self.commit(f"pr {number}")},
             "mergedAt": "2026-12-20T00:00:00Z", "additions": 1, "deletions": 0}
            for number in range(1, count + 1)
        ]
        self.git(self.repo, "push", "-q", "origin", "HEAD:staging")
        self.write("merged", rows[::-1])

    def queue(self):
        return subprocess.run([str(QUEUE)], cwd=self.repo, env=self.env, capture_output=True, text=True)

    def test_a_pr_waits_until_its_merge_reaches_main(self):
        self.merge_to_staging(2)
        self.assertIn("release to main: 2 (cap 3, room for 1)", self.queue().stdout)
        self.git(self.repo, "push", "-q", "origin", "HEAD:main")
        self.assertIn("release to main: 0 (cap 3, room for 3)", self.queue().stdout)

    def test_a_backlog_over_the_cap_leaves_no_room(self):
        self.merge_to_staging(5)
        self.assertIn("release to main: 5 (cap 3, room for 0)", self.queue().stdout)

    def test_a_release_branch_ships_only_the_prs_its_title_names(self):
        self.merge_to_staging(3)
        self.write("releases", [
            {"title": "Release: #1", "body": "Not included: #2", "headRefName": "release/one"},
            {"title": "Follow-up to #3", "headRefName": "staging"},
        ])
        out = self.queue().stdout
        self.assertIn("release to main: 2 (cap 3, room for 1)", out)
        self.assertNotIn("#1 ", out)

    def test_an_open_pr_shows_failed_and_pending_checks_and_conflicts(self):
        self.merge_to_staging(0)
        row = {"title": "T", "body": "", "author": {"login": "a"}, "isDraft": False, "additions": 4, "deletions": 2,
               "changedFiles": 1, "mergeable": "CONFLICTING", "url": "u"}
        self.write("open", [
            {**row, "number": 7, "statusCheckRollup": [{"conclusion": "FAILURE"}, {"conclusion": ""}]},
            {**row, "number": 8, "statusCheckRollup": [{"conclusion": ""}, {"state": "SUCCESS"}]},
            {**row, "number": 9, "statusCheckRollup": []},
        ])
        out = self.queue().stdout
        for expected in ("1 checks failed, conflicting", "1 checks pending, conflicting", "no checks, conflicting"):
            self.assertIn(expected, out)

    def test_a_repo_without_staging_says_so(self):
        result = self.queue()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no staging branch", result.stderr)


if __name__ == "__main__":
    unittest.main()
