import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bin"))

from kolin_skills.audit import audit_repo, format_report
from kolin_skills.check import skill_reference_problems, template_path_problems


def git(cwd, *args, env=None):
    merged = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        **(env or {}),
    }
    return subprocess.run(["git", "-C", str(cwd), *args], text=True, capture_output=True, check=True, env=merged)


class AuditTests(unittest.TestCase):
    def make_dir(self):
        root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        return root

    def make_repo(self):
        root = self.make_dir()
        git(root, "init", "-q")
        return root

    def write(self, root, relative, content):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def test_python_cli_counts_scripts_and_subprocess_evidence(self):
        root = self.make_dir()
        self.write(root, "bin/tool", "#!/usr/bin/env -S python3 -I\nprint(1)\n")
        self.write(root, "bin/data", "python3 is mentioned here")
        self.write(root, "tests/test_cli.py", "import subprocess\nsubprocess.run(['bin/tool'], check=True)\n")
        report = audit_repo(root)
        self.assertEqual(report["pillars"]["1_codebase_shape"]["metrics"]["source_files"], 2)
        testing = report["pillars"]["3_testing"]
        self.assertTrue(testing["metrics"]["e2e_or_integration"])
        self.assertNotIn("feature-flag", format_report(report))
        self.assertIn("tests/test_cli.py", format_report(report))

    def test_setup_script_and_git_fixture_do_not_hide_service_gaps(self):
        root = self.make_dir()
        self.write(root, "bin/setup", "#!/bin/sh\nexit 0\n")
        self.write(root, "requirements.txt", "Flask==3.0.0\n")
        self.write(root, "tests/test_setup.py", "import subprocess\nsubprocess.run(['git', 'init'], check=True)\n")
        report = audit_repo(root)
        self.assertFalse(report["pillars"]["3_testing"]["metrics"]["e2e_or_integration"])
        self.assertIn("feature-flag", format_report(report))
        self.assertNotIn("cli_exit_tests", report["pillars"]["5_runtime"]["metrics"])

    def test_bare_repo_reports_missing_across_all_seven_pillars(self):
        root = self.make_dir()
        report = audit_repo(root)
        for key, entry in report["pillars"].items():
            self.assertEqual(entry["status"], "missing", f"{key} was {entry['status']}: {entry}")

    def test_outcomes_measure_fix_share_and_7d_same_file_followups(self):
        root = self.make_repo()
        now = datetime.datetime.now(datetime.timezone.utc)
        t1 = (now - datetime.timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        t2 = (now - datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        t3 = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.write(root, "src/app.ts", "export const v = 1;\n")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "feat(auth): initial login", env={"GIT_AUTHOR_DATE": t1, "GIT_COMMITTER_DATE": t1})
        self.write(root, "src/app.ts", "export const v = 2;\n")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "fix(auth): repair token check", env={"GIT_AUTHOR_DATE": t2, "GIT_COMMITTER_DATE": t2})
        self.write(root, "src/other.ts", "export const ok = true;\n")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "feat(ui): add card", env={"GIT_AUTHOR_DATE": t3, "GIT_COMMITTER_DATE": t3})
        report = audit_repo(root, days=30)
        outcomes = report["outcomes"]
        self.assertEqual(outcomes["total_commits"], 3)
        self.assertEqual(outcomes["fix_commits"], 1)
        self.assertIn("src/app.ts", format_report(report))
        self.assertEqual(outcomes["top_scopes"], [["auth", 1]])
        self.assertEqual(outcomes["non_fix_commits"], 2)
        self.assertEqual(outcomes["same_file_followup_7d"], 1)
        self.assertEqual(outcomes["followup_rate"], 0.5)

    def test_audit_detects_gaps_across_all_seven_pillars(self):
        root = self.make_repo()
        self.write(root, "package.json", "{invalid json\n")
        self.write(root, "src/controllers/a.ts", "export const x: a" + "ny = 1;\n")
        self.write(root, "src/services/b.ts", "// @ts-" + "ignore\nexport const y = 2;\n")
        self.write(root, "src/worker.py", "def run():\n    return 1\n")
        self.write(root, "tests/a.test.ts", "test." + "skip('x', () => { setTimeout(() => {}, 10); });\n")
        self.write(root, ".github/workflows/ci.yml", "on: pull_request_target\njobs:\n  t:\n    steps:\n      - uses: actions/checkout@v4\n      - uses: 'actions/setup-node@0123456789abcdef0123456789abcdef01234567'\n")
        self.write(root, "docker-compose.yml", "services:\n  db:\n    image: postgres:16\n")
        self.write(root, "AGENTS.md", "word " * 1600)
        self.write(root, "CLAUDE.md", "duplicate\n")
        git(root, "add", ".")
        report = audit_repo(root)
        pillars = report["pillars"]
        self.assertEqual(pillars["1_codebase_shape"]["metrics"]["layout"], "layer-first")
        self.assertEqual(pillars["2_static_analysis"]["metrics"]["any_count"], 1)
        self.assertEqual(pillars["2_static_analysis"]["metrics"]["unreasoned_ts_suppress"], 1)
        self.assertEqual(pillars["2_static_analysis"]["metrics"]["unpinned_actions"], 1)
        self.assertEqual(pillars["2_static_analysis"]["metrics"]["pull_request_target_workflows"], 1)
        self.assertIn("no Python static type checker detected (pyright, mypy)", pillars["2_static_analysis"]["gaps"])
        self.assertEqual(pillars["3_testing"]["metrics"]["skipped_tests"], 1)
        self.assertEqual(pillars["3_testing"]["metrics"]["sleep_calls_in_tests"], 1)
        self.assertEqual(pillars["4_formal_methods"]["status"], "missing")
        self.assertEqual(pillars["5_runtime"]["status"], "missing")
        self.assertEqual(pillars["6_feedback_loop"]["metrics"]["docker_compose_postgres"], ["docker-compose.yml"])
        self.assertEqual(pillars["7_agent_judgment"]["metrics"]["duplicate_claude_md"], True)
        self.assertGreater(pillars["7_agent_judgment"]["metrics"]["agents_md_words"], 1500)
        markdown = format_report(report)
        self.assertIn("## Pillar Scorecard", markdown)
        self.assertIn("1. Codebase Shape", markdown)

    def test_audit_recognizes_hardened_repo(self):
        root = self.make_repo()
        self.write(root, "package.json", json.dumps({
            "engines": {"node": ">=22.20.0"},
            "scripts": {"check": "oxlint"},
            "dependencies": {"@opentelemetry/api": "1.0.0", "posthog-node": "1.0.0"},
            "devDependencies": {
                "oxlint": "1.0.0",
                "dependency-cruiser": "1.0.0",
                "knip": "1.0.0",
                "@playwright/test": "1.0.0",
                "msw": "2.0.0",
                "fast-check": "3.0.0",
                "@stryker-mutator/core": "8.0.0",
            },
        }))
        self.write(root, "tsconfig.json", json.dumps({"compilerOptions": {"strict": True}}))
        self.write(root, "sgconfig.yml", "ruleDirs: [rules]\n")
        self.write(root, ".pstack/feature-budgets.json", "{}\n")
        self.write(root, "src/features/billing/state.ts", "export function transition(s: string) { invariant(s, 'E', 'm'); return s; }\n")
        self.write(root, "tests/billing.test.ts", "export const ok = true;\n")
        self.write(root, "specs/billing.tla", "---- MODULE billing ----\n====\n")
        self.write(root, ".githooks/pre-commit", "#!/bin/sh\nexit 0\n")
        self.write(root, ".github/workflows/ci.yml", "jobs:\n  c:\n    steps:\n      - uses: actions/checkout@0123456789abcdef0123456789abcdef01234567\n")
        self.write(root, ".github/PULL_REQUEST_TEMPLATE.md", "## Verification\nRan:\n")
        self.write(root, "AGENTS.md", "Keep modules small.\n")
        git(root, "add", ".")
        report = audit_repo(root)
        for key, entry in report["pillars"].items():
            self.assertEqual(entry["status"], "met", f"{key} had gaps: {entry['gaps']}")

    def test_cli_audit_json_invalid_days_and_missing_target(self):
        root = self.make_repo()
        self.write(root, "AGENTS.md", "Short.\n")
        git(root, "add", ".")
        ok = subprocess.run([sys.executable, str(REPO / "bin/kolin-skills"), "audit", str(root), "--json"], text=True, capture_output=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        data = json.loads(ok.stdout)
        self.assertIn("pillars", data)
        bad_days = subprocess.run([sys.executable, str(REPO / "bin/kolin-skills"), "audit", str(root), "--days", "0"], text=True, capture_output=True)
        self.assertEqual(bad_days.returncode, 1)
        bad = subprocess.run([sys.executable, str(REPO / "bin/kolin-skills"), "audit", str(root / "missing")], text=True, capture_output=True)
        self.assertEqual(bad.returncode, 1)


class PillarSevenGateTests(unittest.TestCase):
    def make_dir(self):
        root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        return root

    def test_template_path_problems_flags_unix_and_windows_homes_and_allows_placeholders(self):
        root = self.make_dir()
        (root / "claude").mkdir()
        (root / "claude/settings.json").write_text('{"cmd": "/Users/alice/Kolin-Skills/hooks/x.py"}\n')
        self.assertEqual(len(template_path_problems(root)), 1)
        (root / "claude/settings.json").write_text('cmd=C:\\Users\\alice\\Kolin-Skills\\hooks\\x.py\n')
        self.assertEqual(len(template_path_problems(root)), 1)
        (root / "claude/settings.json").write_text('{"cmd": "{{REPO}}/hooks/x.py"}\n')
        self.assertEqual(template_path_problems(root), [])

    def test_shipped_templates_have_no_literal_home_paths(self):
        self.assertEqual(template_path_problems(REPO), [])

    def test_skill_reference_problems_flags_missing_reference_and_passes_when_present(self):
        root = self.make_dir()
        skill_dir = root / "skills/demo"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("Read `references/guide.md` and `assets/check.mjs`.\n")
        found = skill_reference_problems(root)
        self.assertEqual(len(found), 2)
        (skill_dir / "references").mkdir()
        (skill_dir / "references/guide.md").write_text("ok\n")
        (skill_dir / "assets").mkdir()
        (skill_dir / "assets/check.mjs").write_text("export {};\n")
        self.assertEqual(skill_reference_problems(root), [])

    def test_shipped_skills_have_valid_references(self):
        self.assertEqual(skill_reference_problems(REPO), [])


if __name__ == "__main__":
    unittest.main()
