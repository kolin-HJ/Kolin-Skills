import json
import os
import pathlib
import re
import stat
import subprocess
import sys
import tempfile
import unittest


REPO = pathlib.Path(__file__).resolve().parent.parent
BASH_GUARD = REPO / "hooks/bash-guard.py"
ENV_HOOK = REPO / "hooks/block-env-reads.py"


def invoke(hook, tool_input, *args, **payload):
    with tempfile.TemporaryDirectory() as directory:
        return subprocess.run(
            [sys.executable, str(hook), *args],
            input=json.dumps({"tool_input": tool_input, **payload}),
            text=True,
            capture_output=True,
            cwd=directory,
            timeout=10,
        )


def updated_input(result):
    return json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"] if result.stdout else None


class HeavyJobsGuardTests(unittest.TestCase):
    def test_slot_prefix_names_no_git_path(self):
        command = "pnpm check"
        updated = updated_input(invoke(BASH_GUARD, {"command": command}))
        prefix = updated["command"].removesuffix(command)
        self.assertIn(".kolin-skills/bin/heavy-slot.py", prefix)
        self.assertNotIn("git", prefix.lower())

    def test_shell_file_edits_pass_on_the_main_thread(self):
        for command in ["sed -i 's/a/b/' src/app.ts", "cat > notes.md <<'EOF'\nhi\nEOF", "echo hi > src/x"]:
            with self.subTest(command=command):
                result = invoke(BASH_GUARD, {"command": command})
                self.assertEqual((result.returncode, result.stderr), (0, ""))

    def syntax_check(self, command):
        return subprocess.run(["bash", "-n"], input=command, text=True, capture_output=True).returncode

    def test_git_push_takes_a_slot_and_gate_filters_are_dropped(self):
        prefix_pattern = re.compile(r"^python3 \S+heavy-slot\.py \$\$ \d+\n")
        push = updated_input(invoke(BASH_GUARD, {"command": "git push origin feature"}))
        self.assertRegex(push["command"], prefix_pattern)
        heredoc = "cat <<'EOF'\npnpm check | tail -2\nEOF"
        cases = [
            ("git push -u origin x 2>&1 | tail -2", "git push -u origin x 2>&1", True),
            (
                'pnpm check 2>&1 | grep -E "FAIL|error" | head -20; git status',
                "pnpm check 2>&1; git status",
                True,
            ),
            ("npm run check:agents 2>&1 | tail -3; git add -A", "npm run check:agents 2>&1; git add -A", True),
            ("cd web && npm run check:all | awk '{print $1}'", "cd web && npm run check:all", True),
            ("yarn verify | head -5", "yarn verify", True),
            (heredoc, heredoc, False),
            ("pnpm vitest run | tail -20", "pnpm vitest run | tail -20", True),
            ("git push origin feature && echo done | tail -1", "git push origin feature && echo done | tail -1", True),
            ("git log | head -5", "git log | head -5", False),
            ("bun run model-check plan-writes 2>&1 | tail -5", "bun run model-check plan-writes 2>&1 | tail -5", True),
        ]
        stripped = [
            ("(npm run check 2>&1 | tail -25)", "(npm run check 2>&1)"),
            ("npm run check 2>&1 | tail -40; echo EXIT=$?", "npm run check 2>&1; echo EXIT=$?"),
            ("pnpm check 2>&1 | tail -45; echo EXIT $?", "pnpm check 2>&1; echo EXIT $?"),
            ("pnpm check 2>&1 | tail -8 && git commit -m x", "pnpm check 2>&1 && git commit -m x"),
            ('out=$(pnpm check 2>&1 | tail -5); echo "$out"', 'out=$(pnpm check 2>&1); echo "$out"'),
        ]
        for command, expected in stripped:
            with self.subTest(stripped=command):
                result = invoke(BASH_GUARD, {"command": command})
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                self.assertEqual(prefix_pattern.sub("", updated_input(result)["command"]), expected)
        rewritten = [
            (
                "pnpm check 2>&1 | grep -q FAIL && echo failed",
                r"\{ pnpm check > (/tmp/gate-\w+\.log) 2>&1; cat \1 \| grep -q FAIL; \} && echo failed",
            ),
            (
                "pnpm check 2>&1 | tail -2 > /tmp/out.txt; cat /tmp/out.txt",
                r"\{ pnpm check > (/tmp/gate-\w+\.log) 2>&1; cat \1 \| tail -2 > /tmp/out.txt; \}; cat /tmp/out.txt",
            ),
            (
                "pnpm check | grep error | wc -l",
                r"\{ pnpm check > (/tmp/gate-\w+\.log) 2>&1; cat \1 \| grep error \| wc -l; \}",
            ),
            (
                "git push 2>&1 | grep -q rejected; echo $?",
                r"\{ git push > (/tmp/gate-\w+\.log) 2>&1; cat \1 \| grep -q rejected; \}; echo \$\?",
            ),
            (
                "CI=1 pnpm check | grep -q FAIL",
                r"\{ CI=1 pnpm check > (/tmp/gate-\w+\.log) 2>&1; cat \1 \| grep -q FAIL; \}",
            ),
            (
                "pnpm check | grep foo\\|bar",
                r"\{ pnpm check > (/tmp/gate-\w+\.log) 2>&1; cat \1 \| grep foo\\\|bar; \}",
            ),
        ]
        for command, expected in stripped:
            with self.subTest(syntax=command):
                result = invoke(BASH_GUARD, {"command": command})
                self.assertEqual(self.syntax_check(prefix_pattern.sub("", updated_input(result)["command"])), 0)
        for command, pattern in rewritten:
            with self.subTest(rewritten=command):
                result = invoke(BASH_GUARD, {"command": command})
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                rewritten_command = updated_input(result)["command"]
                self.assertRegex(rewritten_command, prefix_pattern)
                self.assertEqual(self.syntax_check(prefix_pattern.sub("", rewritten_command)), 0)
                self.assertRegex(prefix_pattern.sub("", rewritten_command), f"^{pattern}$")
                context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
                self.assertRegex(context, r"/tmp/gate-\w+\.log")
        for command, expected, takes_slot in cases:
            with self.subTest(command=command):
                result = invoke(BASH_GUARD, {"command": command})
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                updated = updated_input(result)
                rewritten = updated["command"] if updated else command
                self.assertEqual(prefix_pattern.sub("", rewritten), expected)
                self.assertEqual(bool(prefix_pattern.match(rewritten)), takes_slot)

    def test_unquoted_include_globs_are_quoted_for_zsh(self):
        cases = [
            ("grep -rn foo --include=*.ts src", "grep -rn foo --include='*.ts' src"),
            ("grep -r foo --exclude-dir=node_* --exclude=*.map .", "grep -r foo --exclude-dir='node_*' --exclude='*.map' ."),
            ("echo x\ngrep -r foo --include=*.ts .", "echo x\ngrep -r foo --include='*.ts' ."),
        ]
        for command, expected in cases:
            with self.subTest(command=command):
                self.assertEqual(updated_input(invoke(BASH_GUARD, {"command": command}))["command"], expected)
        for command in ["grep -rn foo --include='*.ts' src", "grep -rn foo --include=ts src",
                        "cat > /tmp/x <<'EOF'\ngrep --include=*.ts\nEOF"]:
            with self.subTest(command=command):
                self.assertEqual(invoke(BASH_GUARD, {"command": command}).stdout, "")

    def test_glob_quoting_and_slot_prefix_arrive_in_one_updated_input(self):
        command = "pnpm test && grep -rn foo --include=*.ts src"
        updated = updated_input(invoke(BASH_GUARD, {"command": command}))
        self.assertRegex(updated["command"], r"^python3 \S+heavy-slot\.py \$\$ \d+\npnpm test && grep -rn foo --include='\*\.ts' src$")
        self.assertEqual(updated["timeout"], 180000)

    def test_poll_loops_are_blocked_and_name_the_background_fix(self):
        for command in [
            "until grep -q ok /tmp/x.log; do sleep 5; done",
            "while kill -0 123 2>/dev/null; do sleep 20; done; tail -8 /tmp/x.log",
            "sleep 30 && tail /tmp/x.log",
            "until ! pgrep -f verify >/dev/null\ndo\n  sleep 1\ndone",
            "sleep 2m; gh run view 1",
            "sleep 30s && tail /tmp/x.log",
        ]:
            with self.subTest(command=command):
                result = invoke(BASH_GUARD, {"command": command})
                self.assertEqual(result.returncode, 2)
                self.assertIn("run_in_background: true", result.stderr)

    def test_settle_delays_loops_without_sleep_and_background_jobs_pass(self):
        for tool_input in [
            {"command": "sleep 2 && curl -s localhost:3000"},
            {"command": "while read line; do echo $line; done < /tmp/x"},
            {"command": "echo 'sleep 30'"},
            {"command": "until grep -q ok /tmp/x.log; do sleep 5; done", "run_in_background": True},
            {"command": "while read -r id; do gh api repos/x/$id; sleep 1; done < ids.txt"},
            {"command": "sleep 30 & pnpm lint"},
        ]:
            with self.subTest(tool_input=tool_input):
                self.assertEqual(invoke(BASH_GUARD, tool_input).returncode, 0)

    def test_codex_keeps_its_poll_loops_and_heavy_jobs(self):
        for tool_input in [
            {"command": "until grep -q ok x; do sleep 5; done"},
            {"command": "pnpm check", "timeout": 600000},
        ]:
            with self.subTest(tool_input=tool_input):
                result = invoke(BASH_GUARD, tool_input, "--client", "codex", turn_id="t", hook_event_name="PreToolUse")
                self.assertEqual(result.returncode, 0)
        codex_heavy = invoke(BASH_GUARD, {"command": "pnpm check"}, "--client", "codex", turn_id="t", hook_event_name="PreToolUse")
        codex_out = json.loads(codex_heavy.stdout)["hookSpecificOutput"]
        self.assertEqual(codex_out["permissionDecision"], "allow")
        self.assertIn("heavy-slot.py", codex_out["updatedInput"]["command"])
        claude_heavy = invoke(BASH_GUARD, {"command": "pnpm check"})
        self.assertNotIn("permissionDecision", json.loads(claude_heavy.stdout)["hookSpecificOutput"])

    def test_antigravity_emit_guards_commands_and_rewrites_command_line(self):
        with tempfile.TemporaryDirectory() as directory:
            blocked = subprocess.run(
                [sys.executable, str(BASH_GUARD), "--emit", "antigravity"],
                input=json.dumps({"cwd": directory, "toolCall": {"name": "run_command", "args": {"CommandLine": "docker compose up -d postgres"}}}),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(blocked.returncode, 0, blocked.stderr)
            self.assertEqual(json.loads(blocked.stdout)["decision"], "deny")
            heavy = subprocess.run(
                [sys.executable, str(BASH_GUARD), "--emit", "antigravity"],
                input=json.dumps({"cwd": directory, "toolCall": {"name": "run_command", "args": {"CommandLine": "pnpm check"}}}),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(heavy.returncode, 0, heavy.stderr)
            heavy_out = json.loads(heavy.stdout)
            self.assertEqual(heavy_out["decision"], "allow")
            self.assertIn("heavy-slot.py", heavy_out["overwrite"]["CommandLine"])
            self.assertNotIn("timeout", heavy_out["overwrite"])
            clean = subprocess.run(
                [sys.executable, str(BASH_GUARD), "--emit", "antigravity"],
                input=json.dumps({"cwd": directory, "toolCall": {"name": "run_command", "args": {"CommandLine": "git status"}}}),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(json.loads(clean.stdout), {"decision": "allow"})

    def test_a_heavy_job_with_no_room_to_wait_for_a_slot_clamps_timeout_instead_of_blocking(self):
        clamped = invoke(BASH_GUARD, {"command": "pnpm check", "timeout": 600000})
        self.assertEqual((clamped.returncode, clamped.stderr), (0, ""))
        clamped_out = json.loads(clamped.stdout)["hookSpecificOutput"]
        self.assertRegex(clamped_out["updatedInput"]["command"], r"^python3 \S+heavy-slot\.py \$\$ 120\npnpm check$")
        self.assertEqual(clamped_out["updatedInput"]["timeout"], 600000)
        self.assertIn("run_in_background: true", clamped_out["additionalContext"])
        background = updated_input(invoke(BASH_GUARD, {"command": "pnpm check", "timeout": 600000, "run_in_background": True}))
        self.assertRegex(background["command"], r"^python3 \S+heavy-slot\.py \$\$ 300\n")
        fits = updated_input(invoke(BASH_GUARD, {"command": "pnpm check", "timeout": 400000}))
        self.assertEqual(fits["timeout"], 600000)

    def test_lightweight_verify_steps_skip_heavy_slots_while_heavy_verify_takes_one(self):
        for command in ("bun run verify goto /supply", "pnpm -s verify click --name Save", "bun run verify sql 'select 1'",
                        "bun run verify screenshot --path out.png", "bun run verify wait-text Ready"):
            with self.subTest(light=command):
                result = invoke(BASH_GUARD, {"command": command})
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        for command in ("bun run verify db", "bun run verify launch", "bun run verify cleanup", "pnpm verify", "npm run verify:pr"):
            with self.subTest(heavy=command):
                updated = updated_input(invoke(BASH_GUARD, {"command": command}))
                self.assertRegex(updated["command"], r"^python3 \S+heavy-slot\.py \$\$ \d+\n")

    def test_docker_database_message_tells_the_agent_to_carry_on(self):
        blocked = invoke(BASH_GUARD, {"command": "docker compose up -d postgres"})
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("carry on with the task", blocked.stderr)
        self.assertIn("pglite-replay", blocked.stderr)
        self.assertIn("never in Docker", blocked.stderr)


FAKE_GH = """#!/bin/sh
echo "$@" >> "$GH_CALLS"
if [ "$2" = "checks" ]; then
  case " $* " in
    *" --required "*)
      [ -n "$GH_REQUIRED_ERR" ] && echo "$GH_REQUIRED_ERR" >&2
      if [ -f "$GH_REQUIRED_OUT" ]; then
        cat "$GH_REQUIRED_OUT"
        exit "${GH_REQUIRED_EXIT:-0}"
      fi
      ;;
  esac
  [ -n "$GH_CHECKS_ERR" ] && echo "$GH_CHECKS_ERR" >&2
  [ -f "$GH_CHECKS_OUT" ] && cat "$GH_CHECKS_OUT"
  exit "${GH_CHECKS_EXIT:-0}"
fi
exit 0
"""


class MergeChecksGuardTests(unittest.TestCase):
    def run_merge(self, command, stdout="", exit_code=0, stderr="", required_stdout=None, required_exit=0):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            gh = bin_dir / "gh"
            gh.write_text(FAKE_GH)
            gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
            calls = root / "calls.txt"
            out = root / "checks.json"
            out.write_text(stdout)
            env = {
                **os.environ,
                "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                "GH_CALLS": str(calls),
                "GH_CHECKS_OUT": str(out),
                "GH_CHECKS_EXIT": str(exit_code),
                "GH_CHECKS_ERR": stderr,
            }
            if required_stdout is not None:
                required = root / "required.json"
                required.write_text(required_stdout)
                env["GH_REQUIRED_OUT"] = str(required)
                env["GH_REQUIRED_EXIT"] = str(required_exit)
            result = subprocess.run(
                [sys.executable, str(BASH_GUARD)],
                input=json.dumps({"tool_input": {"command": command}, "cwd": directory}),
                text=True,
                capture_output=True,
                cwd=directory,
                timeout=10,
                env=env,
            )
            result.gh_calls = calls.read_text() if calls.exists() else ""
            return result

    def assert_blocked(self, result, pr="12"):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(f"gh pr checks {pr} --watch --required --fail-fast", result.stderr)
        self.assertIn("then fix any red check", result.stderr)

    def test_merge_allows_when_every_required_check_passed(self):
        result = self.run_merge(
            "gh pr merge 12 --squash",
            stdout='[{"name":"ci","bucket":"pass"}]\n',
        )
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stderr)
        self.assertIn("pr checks 12 --required", result.gh_calls)
        repo = self.run_merge(
            "gh pr merge -R acme/app 12 --squash",
            stdout='[{"name":"ci","bucket":"pass"}]\n',
        )
        self.assertEqual((repo.returncode, repo.stderr), (0, ""), repo.stderr)
        self.assertIn("pr checks 12 --required", repo.gh_calls)
        self.assertRegex(repo.gh_calls, r"--repo acme/app|-R acme/app")

    def test_merge_blocks_while_required_checks_are_pending(self):
        for bucket, code in (("pending", 8), ("skipping", 0)):
            with self.subTest(bucket=bucket):
                result = self.run_merge(
                    "gh pr merge 12 --squash",
                    stdout=f'[{{"name":"ci","bucket":"{bucket}"}}]\n',
                    exit_code=code,
                )
                self.assert_blocked(result)
                self.assertIn("pr checks 12 --required", result.gh_calls)

    def test_merge_blocks_when_a_required_check_failed(self):
        result = self.run_merge(
            "gh pr merge 12 --squash",
            stdout='[{"name":"ci","bucket":"fail"}]\n',
            exit_code=1,
        )
        self.assert_blocked(result)

    def test_merge_blocks_when_no_required_checks_are_found(self):
        result = self.run_merge("gh pr merge 12 --squash", stdout="[]\n")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("no checks", result.stderr.lower())
        self.assertIn("gh pr checks 12 --watch --fail-fast", result.stderr)
        self.assertIn("then fix any red check", result.stderr)

    def test_merge_allows_when_no_required_checks_and_every_ran_check_passed(self):
        result = self.run_merge(
            "gh pr merge 12 --squash",
            stdout='[{"name":"ci","bucket":"pass"}]\n',
            required_stdout="[]\n",
        )
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stderr)
        required = [line for line in result.gh_calls.splitlines() if "pr checks" in line and "--required" in line]
        optional = [line for line in result.gh_calls.splitlines() if "pr checks" in line and "--required" not in line]
        self.assertGreater(len(required), 0, result.gh_calls)
        self.assertGreater(len(optional), 0, result.gh_calls)

    def test_merge_blocks_when_no_required_checks_and_one_is_pending(self):
        result = self.run_merge(
            "gh pr merge 12 --squash",
            stdout='[{"name":"ci","bucket":"pending"}]\n',
            exit_code=8,
            required_stdout="[]\n",
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("gh pr checks 12 --watch --fail-fast", result.stderr)
        self.assertIn("then fix any red check", result.stderr)
        self.assertNotIn("no checks found", result.stderr)
        self.assertGreaterEqual(result.gh_calls.count("pr checks"), 2)

    def test_merge_allows_auto_without_reading_checks(self):
        result = self.run_merge(
            "gh pr merge 12 --auto --squash",
            stdout="[]\n",
            exit_code=1,
            stderr="should not run",
        )
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stderr)
        self.assertNotIn("checks", result.gh_calls)
        flagged = self.run_merge("gh pr merge --auto 12", stdout="[]\n", exit_code=1)
        self.assertEqual((flagged.returncode, flagged.stderr), (0, ""), flagged.stderr)
        self.assertNotIn("checks", flagged.gh_calls)

    def test_merge_blocks_and_names_a_gh_error(self):
        result = self.run_merge(
            "gh pr merge 12 --squash",
            stdout="",
            exit_code=1,
            stderr="HTTP 401: Bad credentials",
        )
        self.assert_blocked(result)
        self.assertIn("HTTP 401: Bad credentials", result.stderr)

    def test_mcp_pull_request_merge_enforces_green_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            gh = bin_dir / "gh"
            gh.write_text(FAKE_GH)
            gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
            calls = root / "calls.txt"
            out = root / "checks.json"
            base_env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                        "GH_CALLS": str(calls), "GH_CHECKS_OUT": str(out)}
            payload = {"tool_name": "mcp__t3-code__pull_request_merge", "tool_input": {"number": 42, "repository": "acme/app"}, "cwd": directory}
            out.write_text('[{"name":"ci","bucket":"fail"}]\n')
            blocked = subprocess.run([sys.executable, str(BASH_GUARD)], input=json.dumps(payload), text=True,
                                     capture_output=True, cwd=directory, timeout=10, env={**base_env, "GH_CHECKS_EXIT": "1"})
            self.assertEqual(blocked.returncode, 2, blocked.stderr)
            self.assertIn("pr checks 42 --required", calls.read_text())
            out.write_text('[{"name":"ci","bucket":"pass"}]\n')
            allowed = subprocess.run([sys.executable, str(BASH_GUARD)], input=json.dumps(payload), text=True,
                                     capture_output=True, cwd=directory, timeout=10, env={**base_env, "GH_CHECKS_EXIT": "0"})
            self.assertEqual((allowed.returncode, allowed.stderr), (0, ""))
            out.write_text('[{"name":"ci","bucket":"fail"}]\n')
            for wrapped_payload in (
                {"toolCall": {"name": "mcp_t3-code_tool_call", "args": {"name": "pull_request_merge", "arguments": {"number": 42, "repository": "acme/app"}}}, "cwd": directory},
                {"toolCall": {"name": "call_mcp_tool", "args": {"ServerName": "t3-code", "ToolName": "tool_call", "Arguments": {"name": "pull_request_merge", "arguments": {"number": 42, "repository": "acme/app"}}}}, "cwd": directory},
            ):
                with self.subTest(wrapped_payload=wrapped_payload):
                    wrapped_blocked = subprocess.run(
                        [sys.executable, str(BASH_GUARD), "--emit", "antigravity"], input=json.dumps(wrapped_payload),
                        text=True, capture_output=True, cwd=directory, timeout=10, env={**base_env, "GH_CHECKS_EXIT": "1"},
                    )
                    self.assertEqual(wrapped_blocked.returncode, 0, wrapped_blocked.stderr)
                    self.assertEqual(json.loads(wrapped_blocked.stdout)["decision"], "deny")


class EnvGuardEmbeddedPathTests(unittest.TestCase):
    def test_env_path_inside_a_script_argument_is_blocked(self):
        blocked = [
            """node -e 'console.log(require("fs").readFileSync("apps/web/.env.local","utf8"))'""",
            """python3 -c "print(open('.env').read())\"""",
            "awk -F= '{print $1}' apps/web/.env.local",
            """node -e "require('dotenv').config({path:'./.env.production'})\"""",
        ]
        allowed = [
            """node -e 'console.log(process.env.NODE_ENV)'""",
            """node -e "require('dotenv/config')\"""",
            "cat .envrc",
            """node -e 'read("apps/web/.env.example")'""",
            "pnpm secrets pull",
        ]
        for command in blocked:
            with self.subTest(blocked=command):
                self.assertEqual(invoke(ENV_HOOK, {"command": command}).returncode, 2, command)
        for command in allowed:
            with self.subTest(allowed=command):
                result = invoke(ENV_HOOK, {"command": command})
                self.assertEqual((result.returncode, result.stderr), (0, ""), command)


class EnvGuardExistenceCheckTests(unittest.TestCase):
    def test_env_file_may_be_named_only_by_existence_checks(self):
        blocked = ["ls .env.local && cat .env.local", "cat .env.local", "ls .env; cat .env", "ls .env.local | xargs cat", "test -f .env && source .env"]
        allowed = ["ls -la .env.local", "test -f .env.local && echo yes", "[ -f .env ] || echo none",
                   "stat .env.production", "ls .env.local | wc -l"]
        for command in blocked:
            with self.subTest(blocked=command):
                result = invoke(ENV_HOOK, {"command": command})
                self.assertEqual(result.returncode, 2, command)
        for command in allowed:
            with self.subTest(allowed=command):
                result = invoke(ENV_HOOK, {"command": command})
                self.assertEqual((result.returncode, result.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main()
