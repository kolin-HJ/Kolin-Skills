import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock


REPO = pathlib.Path(__file__).resolve().parent.parent
LINT_HOOK = REPO / "hooks/lint-changed-lines.py"
ENV_HOOK = REPO / "hooks/block-env-reads.py"
BASH_GUARD = REPO / "hooks/bash-guard.py"
SLOT = REPO / "hooks/heavy-slot.py"
MODEL_HOOK = REPO / "hooks/agent-default-model.py"
TURN_HOOK = REPO / "hooks/subagent-turn-guard.py"
PREVIEW_HOOK = REPO / "hooks/preview-budget.py"


def invoke(hook, payload, cwd):
    return subprocess.run(
        [sys.executable, str(hook)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=cwd,
        timeout=10,
    )


class NativeHookPayloadTests(unittest.TestCase):
    def test_lint_reports_the_edited_file_for_native_payloads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "package.json").write_text("{}")
            (root / "edited.ts").write_text("const value = 1;\n")
            executable = root / "node_modules/.bin/eslint"
            executable.parent.mkdir(parents=True)
            executable.write_text(
                f"#!{sys.executable}\n"
                "import json,sys\n"
                "print(json.dumps([{'messages': [{'ruleId': 'fixture/no-unused-value', "
                "'severity': 2, 'line': 1, 'column': 7, 'message': 'Unused value.'}]}]))\n"
                "sys.exit(1)\n"
            )
            executable.chmod(0o755)
            payloads = [
                {"tool_input": {"file_path": "edited.ts"}},
                {"toolInput": {"target_file": "edited.ts"}},
                {"tool_input": {"path": "edited.ts"}},
                {"tool_input": "*** Begin Patch\n*** Update File: edited.ts\n*** End Patch"},
            ]
            for payload in payloads:
                with self.subTest(payload=payload):
                    result = invoke(LINT_HOOK, {"cwd": directory, **payload}, directory)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("Lint: 1 error on lines you changed in edited.ts", result.stderr)
                    self.assertIn("1:7  error  Unused value.  (fixture/no-unused-value)", result.stderr)

    def test_lint_fails_loudly_when_a_linter_prints_non_json_or_the_payload_is_not_json(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "package.json").write_text("{}")
            (root / "edited.ts").write_text("const value = 1;\n")
            executable = root / "node_modules/.bin/eslint"
            executable.parent.mkdir(parents=True)
            executable.write_text(f"#!{sys.executable}\nprint('not json')\n")
            executable.chmod(0o755)
            garbled = invoke(LINT_HOOK, {"cwd": directory, "tool_input": {"file_path": "edited.ts"}}, directory)
            self.assertEqual(garbled.returncode, 0, garbled.stderr)
            self.assertIn("eslint exited 0 and checked nothing: not json", garbled.stdout)
            bad_payload = subprocess.run([sys.executable, str(LINT_HOOK)], input="{", text=True,
                                         capture_output=True, cwd=directory, timeout=10)
            self.assertNotEqual(bad_payload.returncode, 0)
            self.assertIn("JSONDecodeError", bad_payload.stderr)

    def test_lint_is_silent_when_a_package_has_eslint_but_no_eslint_config(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "package.json").write_text("{}")
            (root / "edited.ts").write_text("const value = 1;\n")
            executable = root / "node_modules/.bin/eslint"
            executable.parent.mkdir(parents=True)
            for message in ["ESLint couldn't find an eslint.config.* file.", "ESLint couldn't find a configuration file."]:
                with self.subTest(message=message):
                    executable.write_text(
                        f"#!{sys.executable}\nimport sys\n"
                        "print('Oops! Something went wrong! :(', file=sys.stderr)\n"
                        f"print({message!r}, file=sys.stderr)\n"
                        "sys.exit(2)\n"
                    )
                    executable.chmod(0o755)
                    result = invoke(LINT_HOOK, {"cwd": directory, "tool_input": {"file_path": "edited.ts"}}, directory)
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_lint_names_unchecked_files_when_the_checked_ones_are_clean(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            (root / ".gitignore").write_text("node_modules\n")
            (root / "package.json").write_text("{}")
            names = ["a.ts", "b.ts", "c.ts", "d.ts", "e.ts"]
            for name in names:
                (root / name).write_text("const value = 1;\n")
            executable = root / "node_modules/.bin/eslint"
            executable.parent.mkdir(parents=True)
            executable.write_text(f"#!{sys.executable}\nprint('[]')\n")
            executable.chmod(0o755)
            command = "sed -i '' s/1/2/ " + " ".join(names)
            result = invoke(LINT_HOOK, {"cwd": directory, "tool_name": "Bash", "tool_input": {"command": command}}, directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(context, "Not linted, so run the repo's lint for: e.ts.")

    def test_lint_covers_files_a_shell_command_wrote(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            (root / "package.json").write_text("{}")
            executable = root / "node_modules/.bin/eslint"
            executable.parent.mkdir(parents=True)
            executable.write_text(
                f"#!{sys.executable}\n"
                "import json,sys\n"
                "print(json.dumps([{'messages': [{'ruleId': 'fixture/no-unused-value', "
                "'severity': 2, 'line': 1, 'column': 7, 'message': 'Unused value.'}]}]))\n"
                "sys.exit(1)\n"
            )
            executable.chmod(0o755)
            (root / ".gitignore").write_text("node_modules\n")
            (root / "edited.ts").write_text("const value = 1;\n")
            written = invoke(LINT_HOOK, {"cwd": directory, "tool_name": "Bash",
                                         "tool_input": {"command": "sed -i '' 's/1/2/' edited.ts"}}, directory)
            read_only = invoke(LINT_HOOK, {"cwd": directory, "tool_name": "Bash",
                                           "tool_input": {"command": "rg -n value edited.ts"}}, directory)
            self.assertEqual(written.returncode, 2, written.stderr)
            self.assertIn("Lint: 1 error on lines you changed in edited.ts", written.stderr)
            for command in ["sed -E -i '' s/1/2/ edited.ts", "printf 'const value = 2;' > edited.ts",
                            "python3 -c \"json.dump(1, open('edited.ts','w'))\""]:
                with self.subTest(command=command):
                    result = invoke(LINT_HOOK, {"cwd": directory, "tool_name": "Bash",
                                                "tool_input": {"command": command}}, directory)
                    self.assertEqual(result.returncode, 2, result.stderr)
            search = invoke(LINT_HOOK, {"cwd": directory, "tool_name": "Bash",
                                        "tool_input": {"command": "rg -n '=>' src > /tmp/out <<< x"}}, directory)
            self.assertEqual((read_only.returncode, read_only.stderr), (0, ""))
            self.assertEqual((search.returncode, search.stderr), (0, ""))
            for name in "abcde":
                (root / f"{name}.ts").write_text("const value = 1;\n")
            many = invoke(LINT_HOOK, {"cwd": directory, "tool_name": "Bash", "tool_input": {
                "command": "sed -i '' 's/1/2/' a.ts b.ts c.ts d.ts e.ts"}}, directory)
            self.assertEqual(many.returncode, 2, many.stderr)
            self.assertEqual(many.stderr.count("Lint: 1 error on lines you changed in"), 4, many.stderr)
            self.assertIn("Not linted, so run the repo's lint for: e.ts.", many.stderr)

    def lint_with_fake_linters(self, eslint_messages, oxlint_script):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "package.json").write_text("{}")
            (root / ".oxlintrc.json").write_text("{}")
            (root / "edited.ts").write_text("const value = 1;\n")
            bin_dir = root / "node_modules/.bin"
            bin_dir.mkdir(parents=True)
            for name, script in (
                ("eslint", f"print(json.dumps([{{'messages': {eslint_messages!r}}}]))\nsys.exit(1)\n"),
                ("oxlint", oxlint_script),
            ):
                executable = bin_dir / name
                executable.write_text(f"#!{sys.executable}\nimport json,sys\n{script}")
                executable.chmod(0o755)
            return invoke(LINT_HOOK, {"cwd": directory, "tool_input": {"file_path": "edited.ts"}}, directory)

    def test_lint_stays_quiet_when_oxlint_ignores_the_edited_file(self):
        result = self.lint_with_fake_linters(
            [],
            "print('No files found to lint. Please check your paths and ignore patterns.')\nsys.exit(1)\n",
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_lint_skips_rules_that_fire_mid_edit(self):
        eslint_noise = [
            {"ruleId": "@typescript-eslint/no-unused-vars", "severity": 2, "line": 1, "column": 7,
             "message": "unused import"},
            {"ruleId": "react/jsx-no-undef", "severity": 2, "line": 1, "column": 1, "message": "undefined tag"},
        ]
        oxlint_noise = [
            {"code": "eslint(no-unused-vars)", "message": "unused var", "severity": "error",
             "labels": [{"span": {"line": 1, "column": 7}}]},
            {"code": "react(jsx-no-undef)", "message": "undefined tag", "severity": "error",
             "labels": [{"span": {"line": 1, "column": 1}}]},
        ]
        real = {"code": "eslint(no-restricted-syntax)", "message": "banned syntax", "severity": "error",
                "labels": [{"span": {"line": 1, "column": 1}}]}
        quiet = self.lint_with_fake_linters(
            eslint_noise, f"print(json.dumps({{'diagnostics': {oxlint_noise!r}}}))\nsys.exit(1)\n")
        blocked = self.lint_with_fake_linters(
            eslint_noise, f"print(json.dumps({{'diagnostics': {oxlint_noise + [real]!r}}}))\nsys.exit(1)\n")
        self.assertEqual((quiet.returncode, quiet.stdout, quiet.stderr), (0, "", ""))
        self.assertEqual(blocked.returncode, 2, blocked.stderr)
        self.assertIn("Lint: 1 error on lines you changed in edited.ts", blocked.stderr)
        self.assertIn("(eslint(no-restricted-syntax))", blocked.stderr)
        self.assertNotIn("no-unused-vars)", blocked.stderr)
        self.assertNotIn("jsx-no-undef", blocked.stderr)

    def test_lint_reports_metric_rules_without_blocking(self):
        def diagnostic(code, message):
            return {"code": code, "message": message, "severity": "error",
                    "labels": [{"span": {"line": 1, "column": 1}}]}
        metric = diagnostic("eslint(complexity)", "too complex")
        other = diagnostic("typescript-eslint(no-explicit-any)", "no any")
        size = diagnostic("eslint(max-lines)", "file too long")
        for diagnostics, returncode in (([metric], 0), ([metric, other], 2)):
            with self.subTest(rules=[d["code"] for d in diagnostics]):
                result = self.lint_with_fake_linters(
                    [], f"print(json.dumps({{'diagnostics': {diagnostics!r}}}))\nsys.exit(1)\n")
                self.assertEqual(result.returncode, returncode, result.stderr)
                if returncode == 0:
                    self.assertIn("too complex", json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"])
                else:
                    self.assertIn("too complex", result.stderr)
        blocked_size = self.lint_with_fake_linters(
            [], f"print(json.dumps({{'diagnostics': {[size]!r}}}))\nsys.exit(1)\n")
        self.assertEqual(blocked_size.returncode, 2, blocked_size.stderr)
        self.assertIn("file too long", blocked_size.stderr)

    def test_lint_emits_antigravity_overwrite_result_for_tool_call_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "package.json").write_text("{}")
            (root / "edited.ts").write_text("const value = 1;\n")
            executable = root / "node_modules/.bin/eslint"
            executable.parent.mkdir(parents=True)
            executable.write_text(
                f"#!{sys.executable}\n"
                "import json,sys\n"
                "print(json.dumps([{'messages': [{'ruleId': 'fixture/no-unused-value', "
                "'severity': 2, 'line': 1, 'column': 7, 'message': 'Unused value.'}]}]))\n"
                "sys.exit(1)\n"
            )
            executable.chmod(0o755)
            result = subprocess.run(
                [sys.executable, str(LINT_HOOK), "--emit", "antigravity"],
                input=json.dumps({"cwd": directory, "toolCall": {"name": "edit_file", "args": {"Path": str(root / "edited.ts")}}}),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Unused value.", json.loads(result.stdout)["overwriteResult"])

    def test_agent_model_keeps_the_reviewer_seat_on_opus_runs_unpinned_explore_on_sonnet_and_leaves_other_agents_alone(self):
        with tempfile.TemporaryDirectory() as directory:
            agents = pathlib.Path(directory) / ".claude/agents"
            agents.mkdir(parents=True)
            (agents / "senior-reviewer.md").write_text(
                "---\nname: senior-reviewer\ntools: Read, Grep, Glob, Bash\nmodel: claude-sonnet-5-5\n---\n")
            (agents / "repo-builder.md").write_text("---\nname: repo-builder\n---\n")
            nested = pathlib.Path(directory, "app/src")
            nested.mkdir(parents=True)
            cases = [
                ({"subagent_type": "senior-reviewer"}, "opus"),
                ({"subagent_type": "senior-reviewer", "model": "sonnet"}, None),
                ({"subagent_type": "repo-builder", "model": "opus"}, None),
                ({"subagent_type": "general-purpose"}, None),
                ({"subagent_type": "Explore"}, "sonnet"),
                ({"subagent_type": "Explore", "model": "opus"}, None),
                ({"subagent_type": "fork"}, None),
                ({}, None),
            ]
            for tool_input, expected in cases:
                with self.subTest(tool_input=tool_input):
                    result = invoke(MODEL_HOOK, {"cwd": str(nested), "tool_input": tool_input}, directory)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    output = json.loads(result.stdout)["hookSpecificOutput"] if result.stdout else None
                    self.assertEqual(output["updatedInput"]["model"] if output else None, expected)
            (agents / "Explore.md").write_text("---\nname: Explore\nmodel: haiku\n---\n")
            pinned = invoke(MODEL_HOOK, {"cwd": str(nested), "tool_input": {"subagent_type": "Explore"}}, directory)
            self.assertEqual((pinned.returncode, pinned.stdout), (0, ""))

    def test_agent_model_leaves_a_reviewer_seat_pinned_at_or_above_opus_alone(self):
        for pinned in ["claude-opus-5-5", "opus", "claude-fable-5-2", "fable"]:
            with self.subTest(pinned=pinned), tempfile.TemporaryDirectory() as directory:
                agents = pathlib.Path(directory) / ".claude/agents"
                agents.mkdir(parents=True)
                (agents / "senior-reviewer.md").write_text(
                    f"---\nname: senior-reviewer\ntools: Read, Grep\nmodel: {pinned}\n---\n")
                result = invoke(MODEL_HOOK, {"cwd": directory, "tool_input": {"subagent_type": "senior-reviewer"}}, directory)
                self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_agent_model_blocks_plan_and_redirects_interrogate_off_general_purpose(self):
        with tempfile.TemporaryDirectory() as directory:
            blocked = invoke(MODEL_HOOK, {"cwd": directory, "tool_input": {"subagent_type": "Plan", "description": "Plan refactor"}}, directory)
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("senior-reviewer", blocked.stderr)
            cases = [
                ({"subagent_type": "general-purpose", "description": "Interrogate: correctness lens"}, "senior-reviewer", "opus"),
                ({"description": "Interrogate: correctness lens"}, "senior-reviewer", "opus"),
                ({"subagent_type": "general-purpose", "model": "sonnet", "description": "Interrogate: operations lens"}, "senior-reviewer", "sonnet"),
                ({"subagent_type": "general-purpose", "model": "opus", "prompt": "Run interrogate security lens on this diff"}, "senior-reviewer", "opus"),
            ]
            for tool_input, expected_type, expected_model in cases:
                with self.subTest(tool_input=tool_input):
                    result = invoke(MODEL_HOOK, {"cwd": directory, "tool_input": tool_input}, directory)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    updated = json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]
                    self.assertEqual(updated["subagent_type"], expected_type)
                    self.assertEqual(updated["model"], expected_model)
            unrelated = invoke(MODEL_HOOK, {"cwd": directory, "tool_input": {"subagent_type": "general-purpose", "description": "Update interrogate drift tests"}}, directory)
            self.assertEqual((unrelated.returncode, unrelated.stdout), (0, ""))

    def test_agent_model_warns_after_four_prior_review_spawns_in_one_session(self):
        with tempfile.TemporaryDirectory() as directory:
            transcript = pathlib.Path(directory) / "session.jsonl"
            calls = [
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"toolu_{n}", "name": "Agent", "input": {"subagent_type": "senior-reviewer"}}]}}
                for n in range(4)
            ]
            transcript.write_text("".join(json.dumps(call) + "\n" for call in calls))
            self_excluded = invoke(MODEL_HOOK, {"cwd": directory, "transcript_path": str(transcript), "tool_use_id": "toolu_3", "tool_input": {"subagent_type": "senior-reviewer", "model": "opus"}}, directory)
            self.assertEqual((self_excluded.returncode, self_excluded.stdout), (0, ""))
            warned = invoke(MODEL_HOOK, {"cwd": directory, "transcript_path": str(transcript), "tool_use_id": "toolu_4", "tool_input": {"subagent_type": "senior-reviewer", "model": "opus"}}, directory)
            self.assertEqual(warned.returncode, 0, warned.stderr)
            context = json.loads(warned.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("4 review subagents", context)
            quiet = invoke(MODEL_HOOK, {"cwd": directory, "transcript_path": str(transcript), "tool_input": {"subagent_type": "poteto-agent"}}, directory)
            self.assertEqual((quiet.returncode, quiet.stdout), (0, ""))

    def test_agent_model_runs_a_builder_on_sonnet_unless_the_brief_gives_a_model_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            cases = [
                ({"subagent_type": "poteto-agent", "model": "opus", "prompt": "Build the grid."}, "sonnet"),
                ({"subagent_type": "poteto-agent", "model": "claude-fable-5-2", "prompt": "Build the grid."}, "sonnet"),
                ({"subagent_type": "poteto-agent", "model": "opus", "prompt": "Build the queue.\nModel reason: lock-free code, wrong twice on sonnet."}, None),
                ({"subagent_type": "poteto-agent", "model": "sonnet", "prompt": "Build the grid."}, None),
                ({"subagent_type": "poteto-agent", "prompt": "Build the grid."}, None),
            ]
            for tool_input, expected in cases:
                with self.subTest(tool_input=tool_input):
                    result = invoke(MODEL_HOOK, {"cwd": directory, "tool_input": tool_input}, directory)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    output = json.loads(result.stdout)["hookSpecificOutput"] if result.stdout else None
                    self.assertEqual(output["updatedInput"]["model"] if output else None, expected)
                    self.assertEqual("Model reason:" in output["additionalContext"] if output else None, True if expected else None)

    def test_agent_model_blocks_the_ninth_review_since_the_user_spoke_and_counts_again_after_a_reply(self):
        with tempfile.TemporaryDirectory() as directory:
            transcript = pathlib.Path(directory) / "session.jsonl"
            records = [
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"toolu_{n}", "name": "Agent", "input": {"subagent_type": "senior-reviewer"}}]}}
                for n in range(8)
            ]
            records.append({"type": "user", "promptSource": "system", "origin": {"kind": "task-notification"}, "message": {"content": "<task-notification>done</task-notification>"}})
            records.append({"type": "user", "toolUseResult": {"stdout": ""}, "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_7", "content": "Ship"}]}})
            payload = {"cwd": directory, "transcript_path": str(transcript), "tool_use_id": "toolu_next", "tool_input": {"subagent_type": "senior-reviewer", "model": "opus"}}

            def write(lines):
                transcript.write_text("".join(json.dumps(line, separators=(",", ":")) + "\n" for line in lines))

            write(records)
            blocked = invoke(MODEL_HOOK, payload, directory)
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("8 review subagents since Kolin's last message", blocked.stderr)
            judge_records = [
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"toolu_j{n}", "name": "Agent", "input": {"subagent_type": "judge" if n % 2 == 0 else "plm-reviewer"}}]}}
                for n in range(8)
            ]
            write(judge_records)
            blocked_judge = invoke(MODEL_HOOK, {**payload, "tool_input": {"subagent_type": "judge"}}, directory)
            self.assertEqual(blocked_judge.returncode, 2)
            self.assertIn("8 review subagents since Kolin's last message", blocked_judge.stderr)
            write(records + [{"type": "user", "promptSource": "sdk", "message": {"content": "Review it once more."}}])
            allowed = invoke(MODEL_HOOK, payload, directory)
            self.assertEqual((allowed.returncode, allowed.stdout), (0, ""))

    def test_delegate_task_caps_builder_models_to_sonnet_and_counts_delegated_reviews(self):
        with tempfile.TemporaryDirectory() as directory:
            opus_build = invoke(MODEL_HOOK, {
                "cwd": directory,
                "tool_name": "mcp__t3-code__delegate_task",
                "tool_input": {"role": "implementation", "task": "Build feature.", "target": {"providerInstanceId": "claudeAgent_claude_personal", "model": "claude-opus-5-5"}},
            }, directory)
            self.assertEqual(opus_build.returncode, 0, opus_build.stderr)
            out = json.loads(opus_build.stdout)["hookSpecificOutput"]
            self.assertEqual(out["updatedInput"]["target"]["model"], "claude-sonnet-5-5")
            self.assertIn("Model reason:", out["additionalContext"])
            reasoned = invoke(MODEL_HOOK, {
                "cwd": directory,
                "tool_name": "mcp__t3-code__delegate_task",
                "tool_input": {"role": "implementation", "task": "Build lock.\nModel reason: failed twice on sonnet.", "target": {"model": "claude-opus-5-5"}},
            }, directory)
            self.assertEqual((reasoned.returncode, reasoned.stdout), (0, ""))
            review_opus = invoke(MODEL_HOOK, {
                "cwd": directory,
                "tool_name": "mcp__t3-code__delegate_task",
                "tool_input": {"role": "review", "task": "Review PR", "target": {"model": "claude-opus-5-5"}},
            }, directory)
            self.assertEqual((review_opus.returncode, review_opus.stdout), (0, ""))
            transcript = pathlib.Path(directory) / "session.jsonl"
            records = [
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"d_{n}", "name": "mcp__t3-code__delegate_task", "input": {"role": "review", "task": "Review"}}]}}
                for n in range(8)
            ]
            transcript.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records))
            blocked = invoke(MODEL_HOOK, {
                "cwd": directory, "transcript_path": str(transcript), "tool_use_id": "d_9",
                "tool_name": "mcp__t3-code__delegate_task",
                "tool_input": {"role": "review", "task": "Review again"},
            }, directory)
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("8 review subagents", blocked.stderr)
            self.assertNotIn("Policy caps review", blocked.stderr)

    def test_delegate_task_floors_claude_reviews_at_opus_and_handles_wrappers_and_antigravity(self):
        with tempfile.TemporaryDirectory() as directory:
            sonnet_review = invoke(MODEL_HOOK, {
                "cwd": directory,
                "tool_name": "mcp__t3-code__delegate_task",
                "tool_input": {"role": "review", "task": "Review diff", "target": {"providerInstanceId": "claudeAgent", "model": "claude-sonnet-5-5"}},
            }, directory)
            self.assertEqual(sonnet_review.returncode, 0, sonnet_review.stderr)
            self.assertEqual(json.loads(sonnet_review.stdout)["hookSpecificOutput"]["updatedInput"]["target"]["model"], "claude-opus-5-5")
            gpt_review = invoke(MODEL_HOOK, {
                "cwd": directory,
                "tool_name": "mcp__t3-code__delegate_task",
                "tool_input": {"role": "review", "task": "Review diff", "target": {"providerInstanceId": "codex", "model": "gpt-6.1-sol"}},
            }, directory)
            self.assertEqual((gpt_review.returncode, gpt_review.stdout), (0, ""))
            reasoned_review = invoke(MODEL_HOOK, {
                "cwd": directory,
                "tool_name": "mcp__t3-code__delegate_task",
                "tool_input": {"role": "review", "task": "Review diff\nModel reason: trivial typo check.", "target": {"providerInstanceId": "claudeAgent", "model": "claude-sonnet-5-5"}},
            }, directory)
            self.assertEqual((reasoned_review.returncode, reasoned_review.stdout), (0, ""))
            ag_wrapped = subprocess.run(
                [sys.executable, str(MODEL_HOOK), "--emit", "antigravity"],
                input=json.dumps({
                    "cwd": directory,
                    "toolCall": {
                        "name": "mcp_t3-code_tool_call",
                        "args": {"name": "delegate_task", "arguments": {"role": "review", "task": "Review PR", "target": {"providerInstanceId": "claudeAgent", "model": "claude-haiku-5-5"}}},
                    },
                }),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(ag_wrapped.returncode, 0, ag_wrapped.stderr)
            ag_out = json.loads(ag_wrapped.stdout)
            self.assertEqual(ag_out["decision"], "allow")
            self.assertEqual(ag_out["overwrite"]["arguments"]["target"]["model"], "claude-opus-5-5")
            ag_unrelated = subprocess.run(
                [sys.executable, str(MODEL_HOOK), "--emit", "antigravity"],
                input=json.dumps({
                    "cwd": directory,
                    "toolCall": {"name": "mcp_t3-code_tool_call", "args": {"name": "pull_request_update", "arguments": {"title": "Interrogate: correctness lens"}}},
                }),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(json.loads(ag_unrelated.stdout), {"decision": "allow"})
            ag_subagent = subprocess.run(
                [sys.executable, str(MODEL_HOOK), "--emit", "antigravity"],
                input=json.dumps({
                    "cwd": directory,
                    "toolCall": {"name": "invoke_subagent", "args": {"Role": "Code Reviewer", "Model": "flash", "Prompt": "Review this diff"}},
                }),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(json.loads(ag_subagent.stdout)["overwrite"]["Model"], "inherit")
            ag_preview_role = subprocess.run(
                [sys.executable, str(MODEL_HOOK), "--emit", "antigravity"],
                input=json.dumps({
                    "cwd": directory,
                    "toolCall": {"name": "invoke_subagent", "args": {"Role": "Preview Verifier", "Model": "flash", "Prompt": "Check layout"}},
                }),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(json.loads(ag_preview_role.stdout), {"decision": "allow"})
            ag_double_wrapped = subprocess.run(
                [sys.executable, str(MODEL_HOOK), "--emit", "antigravity"],
                input=json.dumps({
                    "cwd": directory,
                    "toolCall": {
                        "name": "call_mcp_tool",
                        "args": {
                            "ServerName": "t3-code",
                            "ToolName": "tool_call",
                            "Arguments": {"name": "delegate_task", "arguments": {"role": "review", "task": "Review PR", "target": {"providerInstanceId": "claudeAgent", "model": "claude-haiku-5-5"}}},
                        },
                    },
                }),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(json.loads(ag_double_wrapped.stdout)["overwrite"]["Arguments"]["arguments"]["target"]["model"], "claude-opus-5-5")
            ag_transcript = pathlib.Path(directory) / "ag.jsonl"
            ag_transcript.write_text("".join(
                json.dumps({"step_index": n, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "mcp_t3-code_delegate_task", "args": {"role": '"review"'}}]}) + "\n"
                for n in range(8)
            ))
            ag_blocked = subprocess.run(
                [sys.executable, str(MODEL_HOOK), "--emit", "antigravity"],
                input=json.dumps({
                    "cwd": directory, "transcriptPath": str(ag_transcript),
                    "toolCall": {"id": "ag_next", "name": "mcp_t3-code_delegate_task", "args": {"role": "review", "task": "Review again"}},
                }),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(ag_blocked.returncode, 0, ag_blocked.stderr)
            self.assertEqual(json.loads(ag_blocked.stdout)["decision"], "deny")

    def test_subagent_turn_guard_warns_at_55_and_65_only_for_subagents(self):
        with tempfile.TemporaryDirectory() as directory:
            sub_dir = pathlib.Path(directory) / "session/subagents"
            sub_dir.mkdir(parents=True)
            sub = sub_dir / "agent-1.jsonl"
            main = pathlib.Path(directory) / "session.jsonl"
            lines = [json.dumps({"type": "assistant", "message": {"id": f"m{n}", "content": []}}) + "\n" for n in range(65)]
            sub.write_text("".join(lines[:55]))
            main.write_text("".join(lines[:55]))
            warn55 = invoke(TURN_HOOK, {"transcript_path": str(sub)}, directory)
            self.assertEqual(warn55.returncode, 0, warn55.stderr)
            self.assertIn("turn 55 of 80", json.loads(warn55.stdout)["hookSpecificOutput"]["additionalContext"])
            self.assertEqual(invoke(TURN_HOOK, {"transcript_path": str(main)}, directory).stdout, "")
            sub.write_text("".join(lines[:56]))
            self.assertEqual(invoke(TURN_HOOK, {"transcript_path": str(sub)}, directory).stdout, "")
            sub.write_text("".join(lines[:65]))
            warn65 = invoke(TURN_HOOK, {"transcript_path": str(sub)}, directory)
            self.assertIn("turn 65 of 80", json.loads(warn65.stdout)["hookSpecificOutput"]["additionalContext"])
            ag_sub = pathlib.Path(directory) / "ag-transcript.jsonl"
            ag_sub.write_text("".join(json.dumps({"type": "PLANNER_RESPONSE", "step_index": n}) + "\n" for n in range(55)))
            ag_warn = subprocess.run(
                [sys.executable, str(TURN_HOOK), "--emit", "antigravity"],
                input=json.dumps({"transcriptPath": str(ag_sub)}),
                text=True, capture_output=True, cwd=directory, timeout=10,
                env={**os.environ, "T3_IS_SUBAGENT": "1"},
            )
            self.assertIn("turn 55 of 80", json.loads(ag_warn.stdout)["reason"])
            ag_main = subprocess.run(
                [sys.executable, str(TURN_HOOK), "--emit", "antigravity"],
                input=json.dumps({"transcriptPath": str(ag_sub)}),
                text=True, capture_output=True, cwd=directory, timeout=10,
                env={k: v for k, v in os.environ.items() if k != "T3_IS_SUBAGENT"},
            )
            self.assertEqual(json.loads(ag_main.stdout), {"decision": "allow"})

    def test_preview_budget_warns_when_the_count_crosses_each_fifteenth_call(self):
        with tempfile.TemporaryDirectory() as directory:
            transcript = pathlib.Path(directory) / "session.jsonl"
            calls = [
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"toolu_{n}", "name": "mcp__t3-code__preview_evaluate", "input": {}}]}}
                for n in range(25)
            ]

            def preview_hook_after(prior):
                transcript.write_text("".join(json.dumps(call) + "\n" for call in calls[:prior]))
                return invoke(PREVIEW_HOOK, {"transcript_path": str(transcript), "tool_use_id": f"toolu_{prior}"}, directory)

            warned = preview_hook_after(15)
            self.assertEqual(warned.returncode, 0, warned.stderr)
            self.assertIn("15 preview calls", json.loads(warned.stdout)["hookSpecificOutput"]["additionalContext"])
            self.assertIn("16 preview calls", preview_hook_after(16).stdout)
            self.assertEqual(preview_hook_after(14).stdout, "")
            self.assertEqual(preview_hook_after(19).stdout, "")
            self.assertEqual(invoke(PREVIEW_HOOK, {"tool_use_id": "toolu_1"}, directory).stdout, "")
            ag_transcript = pathlib.Path(directory) / "ag-preview.jsonl"
            ag_transcript.write_text("".join(
                json.dumps({"step_index": n, "type": "PLANNER_RESPONSE", "tool_calls": [{"name": "mcp_t3-code_tool_call", "args": {"name": '"preview_click"', "arguments": "{}"}}]}) + "\n"
                for n in range(15)
            ))
            ag_warned = subprocess.run(
                [sys.executable, str(PREVIEW_HOOK), "--emit", "antigravity"],
                input=json.dumps({
                    "transcriptPath": str(ag_transcript),
                    "toolCall": {"id": "ag_next", "name": "mcp_t3-code_tool_call", "args": {"name": "preview_click", "arguments": {}}},
                }),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(ag_warned.returncode, 0, ag_warned.stderr)
            self.assertIn("15 preview calls", json.loads(ag_warned.stdout)["reason"])
            ag_other = subprocess.run(
                [sys.executable, str(PREVIEW_HOOK), "--emit", "antigravity"],
                input=json.dumps({
                    "transcriptPath": str(ag_transcript),
                    "toolCall": {"id": "ag_next", "name": "mcp_t3-code_tool_call", "args": {"name": "t3_thread_read", "arguments": {}}},
                }),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(json.loads(ag_other.stdout), {"decision": "allow"})

    def test_env_guard_blocks_native_commands_and_allows_safe_operands(self):
        with tempfile.TemporaryDirectory() as directory:
            for key in ["tool_input", "toolInput"]:
                with self.subTest(key=key):
                    blocked = invoke(ENV_HOOK, {key: {"command": "cat .env.production"}}, directory)
                    allowed = invoke(ENV_HOOK, {key: {"command": "cat README.md"}}, directory)
                    self.assertEqual(blocked.returncode, 2)
                    self.assertIn("Blocked: `.env.production` is a .env file, and agents do not read secrets.", blocked.stderr)
                    self.assertEqual((allowed.returncode, allowed.stdout, allowed.stderr), (0, "", ""))

    def test_env_guard_covers_file_tools_not_only_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            for tool_input in [{"file_path": f"{directory}/.env.local"}, {"pattern": "KEY", "path": ".env"},
                               {"pattern": "KEY", "glob": ".env*"}]:
                with self.subTest(tool_input=tool_input):
                    result = invoke(ENV_HOOK, {"tool_input": tool_input}, directory)
                    self.assertEqual(result.returncode, 2, result.stderr)
            for tool_input in [{"file_path": f"{directory}/.env.example"}, {"pattern": "env", "path": "src"}]:
                with self.subTest(tool_input=tool_input):
                    self.assertEqual(invoke(ENV_HOOK, {"tool_input": tool_input}, directory).returncode, 0)

    def test_env_guard_emits_antigravity_decisions_for_tool_call_args(self):
        with tempfile.TemporaryDirectory() as directory:
            for args in [{"CommandLine": "cat .env.production"}, {"Path": f"{directory}/.env.local"}]:
                with self.subTest(blocked=args):
                    result = subprocess.run(
                        [sys.executable, str(ENV_HOOK), "--emit", "antigravity"],
                        input=json.dumps({"toolCall": {"name": "run_command", "args": args}, "cwd": directory}),
                        text=True, capture_output=True, cwd=directory, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    decision = json.loads(result.stdout)
                    self.assertEqual(decision["decision"], "deny")
                    self.assertIn(".env", decision["reason"])
            for args in [{"CommandLine": "cat README.md"}, {"Path": f"{directory}/.env.example"}]:
                with self.subTest(allowed=args):
                    result = subprocess.run(
                        [sys.executable, str(ENV_HOOK), "--emit", "antigravity"],
                        input=json.dumps({"toolCall": {"name": "read_file", "args": args}, "cwd": directory}),
                        text=True, capture_output=True, cwd=directory, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout), {"decision": "allow"})

    def test_bash_guard_blocks_a_database_run_in_docker(self):
        with tempfile.TemporaryDirectory() as directory:
            cases = [
                ("docker exec supabase_db_hj-plm psql -U postgres -c 'select 1'", 2),
                ("docker ps --format '{{.Names}}' | grep supabase_db", 2),
                ("docker compose up -d postgres", 2),
                ("docker run -d -p 5432:5432 postgres:17", 2),
                ("supabase start --runtime native --output-format json", 0),
                ("psql \"$DB_URL\" -c 'select 1'", 0),
                ("docker build -t app .", 0),
                ("echo 'never docker exec supabase_db'", 0),
            ]
            for command, code in cases:
                with self.subTest(command=command):
                    result = invoke(BASH_GUARD, {"tool_input": {"command": command}}, directory)
                    self.assertEqual(result.returncode, code, result.stderr)
            blocked = invoke(BASH_GUARD, {"tool_input": {"command": cases[0][0]}}, directory)
            self.assertIn("local-supabase", blocked.stderr)
            codex = invoke(BASH_GUARD, {"toolInput": {"command": cases[0][0]}}, directory)
            self.assertEqual(codex.returncode, 2)

    def test_bash_guard_queues_gate_commands_behind_a_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            cases = [
                ({"command": "pnpm check 2>&1", "description": "Run gate"}, 60, 180000),
                ({"command": "cd web && npx vitest run", "timeout": 300000}, 150, 450000),
                ({"command": "pnpm verify", "run_in_background": True}, 900, 2700000),
            ]
            for tool_input, max_wait, timeout in cases:
                with self.subTest(tool_input=tool_input):
                    result = invoke(BASH_GUARD, {"tool_input": tool_input}, directory)
                    updated = json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]
                    command = f"python3 {pathlib.Path.home() / '.kolin-skills/bin/heavy-slot.py'} $$ {max_wait}\n{tool_input['command']}"
                    self.assertEqual(updated, {**tool_input, "command": command, "timeout": timeout})
            for command in ["git status --short", 'git commit -m "gate: pnpm check green"',
                            "gh pr create --body 'Ran: pnpm check'", "rg tsc docs/", "cat vitest.config.ts",
                            "pnpm test --watch", "pnpm dev"]:
                with self.subTest(command=command):
                    light = invoke(BASH_GUARD, {"tool_input": {"command": command}}, directory)
                    self.assertEqual((light.returncode, light.stdout, light.stderr), (0, "", ""))

    def test_heavy_slot_keeps_the_machine_awake_until_the_job_exits(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = pathlib.Path(directory) / "bin"
            bin_dir.mkdir()
            record = pathlib.Path(directory) / "caffeinate-args"
            fake = bin_dir / "caffeinate"
            fake.write_text(f"#!/bin/sh\necho \"$@\" > '{record}'\n")
            fake.chmod(0o755)
            env = {**os.environ, "HEAVY_SLOT_DIR": directory, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
            job = subprocess.run(["sh", "-c", f"python3 '{SLOT}' $$ 0; echo $$"], env=env,
                                 capture_output=True, text=True, timeout=10)
            deadline = time.monotonic() + 5
            while not record.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertEqual(record.read_text(), f"-i -w {job.stdout.strip()}\n")

    def test_heavy_slot_runs_three_jobs_and_queues_the_fourth_until_one_exits(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "HEAVY_SLOT_DIR": directory}
            def job(max_wait, then):
                return subprocess.Popen(["sh", "-c", f"python3 '{SLOT}' $$ {max_wait}; {then}"], env=env,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            holders = [job(5, "sleep 3") for _ in range(3)]
            time.sleep(1)
            impatient = job(0, "echo ran")
            self.assertEqual(impatient.communicate(timeout=10), ("ran\n", "heavy-slot: all 3 heavy-job slots stayed busy for 0s; running anyway.\n"))
            started = time.monotonic()
            fourth = job(30, "echo ran")
            out, err = fourth.communicate(timeout=30)
            self.assertEqual(out, "ran\n")
            self.assertRegex(err, r"^heavy-slot: waited \d+s for one of 3 heavy-job slots\.\n$")
            self.assertGreaterEqual(time.monotonic() - started, 1)
            for holder in holders:
                self.assertEqual(holder.communicate(timeout=10), ("", ""))


if __name__ == "__main__":
    unittest.main()
