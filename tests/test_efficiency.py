import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
WAIT_READY = REPO / "bin/wait-ready"
GATE_RUN = REPO / "bin/gate-run"
BASH_GUARD = REPO / "hooks/bash-guard.py"
LINT_HOOK = REPO / "hooks/lint-changed-lines.py"
MODEL_HOOK = REPO / "hooks/agent-default-model.py"


class WaitReadyTests(unittest.TestCase):
    def test_generated_smoke_outcomes_release_ports_and_scratch(self):
        with tempfile.TemporaryDirectory() as directory:
            tool = pathlib.Path(directory) / "npm"
            tool.write_text(f"""#!{sys.executable}
import os, signal, socket, sys
if sys.argv[2] == "dev":
    with socket.socket() as server:
        server.bind(("127.0.0.1", int(os.environ["PORT"])))
        server.listen()
        if os.environ["MODE"] == "stall":
            server.accept()
        else:
            signal.pause()
print(os.environ["TMPDIR"], flush=True)
if os.environ["MODE"] == "stall":
    signal.alarm(4)
    signal.pause()
if os.environ["MODE"] == "interrupt":
    os.kill(os.getppid(), signal.SIGTERM)
    signal.pause()
sys.exit(int(os.environ["MODE"]))
""")
            tool.chmod(0o700)
            for mode in ("interrupt", "stall", *map(str, (0, 1, 7, 42, 125))):
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    port = str(sock.getsockname()[1])
                env = dict(os.environ, PATH=directory + os.pathsep + os.environ["PATH"], MODE=mode)
                result = subprocess.run([str(WAIT_READY), "--port", "127.0.0.1:" + port,
                                         "--timeout", "1", "--smoke", "npm"],
                                        env=env, capture_output=True, text=True, timeout=10)
                if mode == "interrupt":
                    self.assertNotEqual(result.returncode, 0)
                else:
                    expected = 124 if mode == "stall" else int(mode)
                    self.assertEqual(result.returncode, expected, result.stderr)
                self.assertIn("verify-", result.stdout)
                self.assertTrue(tool.exists())
                self.assertFalse(pathlib.Path(result.stdout.strip()).exists())
                with socket.socket() as probe:
                    self.assertNotEqual(probe.connect_ex(("127.0.0.1", int(port))), 0)

    def test_smoke_rejects_nested_commands_and_occupied_targets(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            port = str(sock.getsockname()[1])
            for args in (["--smoke", "docker"], ["--smoke", "npm"], ["--smoke", "npm", "--check", "docker"]):
                result = subprocess.run([str(WAIT_READY), "--port", "127.0.0.1:" + port, *args],
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 2)
            self.assertIn("unrecognized arguments", result.stderr)

    def test_waits_for_tcp_port_and_file_contains(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            port = srv.getsockname()[1]
            result = subprocess.run(
                [sys.executable, str(WAIT_READY), "--port", f"127.0.0.1:{port}", "--timeout", "3"],
                text=True, capture_output=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("ready in", result.stdout)
        with tempfile.TemporaryDirectory() as directory:
            target = pathlib.Path(directory) / "ready.log"
            def writer():
                time.sleep(0.15)
                target.write_text("booting\nSERVER_READY\n")
            thread = threading.Thread(target=writer)
            thread.start()
            result = subprocess.run(
                [sys.executable, str(WAIT_READY), "--file", str(target), "--contains", "SERVER_READY", "--timeout", "3", "--interval", "0.05"],
                text=True, capture_output=True, timeout=10,
            )
            thread.join()
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_invalid_inputs_and_times_out_cleanly(self):
        for bad_args in (
            ["--port", "abc"],
            ["--port", "99999"],
            ["--url", "file:///etc/hosts"],
            ["--pid-exit", "0"],
            ["--pid-exit", "-5"],
        ):
            with self.subTest(bad_args=bad_args):
                bad = subprocess.run([sys.executable, str(WAIT_READY), *bad_args], text=True, capture_output=True, timeout=10)
                self.assertEqual(bad.returncode, 2)
        with tempfile.TemporaryDirectory() as directory:
            missing = pathlib.Path(directory) / "never.txt"
            result = subprocess.run(
                [sys.executable, str(WAIT_READY), "--file", str(missing), "--timeout", "0.2", "--interval", "0.05"],
                text=True, capture_output=True, timeout=10,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("timed out", result.stderr)


class GateRunTests(unittest.TestCase):
    def test_wide_gate_keeps_full_log_and_bounded_diagnostics(self):
        for code in (0, 3):
            result = subprocess.run([str(GATE_RUN), "--", sys.executable, "-c",
                                     f"print('ERROR ' + 'x'*100000 + ' end'); exit({code})"],
                                    text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, code)
            output = result.stderr if code else result.stdout
            self.assertLess(len(output), 8500)
            self.assertIn("ERROR ", output)
            self.assertIn(" end", output)
            log = pathlib.Path(output.split("full log: ")[1].strip()[:-1])
            self.addCleanup(log.unlink)
            self.assertEqual(log.read_text(), "ERROR " + "x"*100000 + " end\n")

    def test_short_output_passes_through_verbatim_and_missing_binary_exits_127(self):
        result = subprocess.run(
            [sys.executable, str(GATE_RUN), "--", sys.executable, "-c", "print('line1\\nline2')"],
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "line1\nline2")
        missing = subprocess.run(
            [sys.executable, str(GATE_RUN), "--", "nonexistent-command-xyz-12345"],
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(missing.returncode, 127)
        self.assertIn("cannot execute", missing.stderr)

    def test_long_passing_run_compresses_output_and_keeps_log_path(self):
        result = subprocess.run(
            [sys.executable, str(GATE_RUN), "--", sys.executable, "-c", "for i in range(80): print(f'ok {i}')"],
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("gate-run: PASS (exit 0, 80 lines; full log: /tmp/gate-", result.stdout)
        self.assertNotIn("ok 0\n", result.stdout)
        self.assertIn("ok 79", result.stdout)

    def test_long_failing_run_keeps_node_vitest_pytest_and_tsc_error_lines(self):
        script = (
            "print('  ✖ my node test failed')\n"
            "print('FAILED tests/test_foo.py::test_bar')\n"
            "print('src/a.ts(10,5): error TS2322: bad type')\n"
            "for i in range(80): print(f'noise {i}')\n"
            "import sys; sys.exit(3)"
        )
        result = subprocess.run(
            [sys.executable, str(GATE_RUN), "--", sys.executable, "-c", script],
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 3)
        self.assertIn("✖ my node test failed", result.stderr)
        self.assertIn("FAILED tests/test_foo.py::test_bar", result.stderr)
        self.assertIn("src/a.ts(10,5): error TS2322: bad type", result.stderr)
        self.assertIn("gate-run: FAIL (exit 3, 83 lines; full log: /tmp/gate-", result.stderr)


class BashGuardEfficiencyTests(unittest.TestCase):
    def run_guard(self, payload, env=None):
        with tempfile.TemporaryDirectory() as directory:
            return subprocess.run(
                [sys.executable, str(BASH_GUARD)],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                cwd=directory,
                env={**os.environ, "HOME": directory, **(env or {})},
                timeout=10,
            )

    def test_polling_block_points_to_wait_ready(self):
        result = self.run_guard({"tool_input": {"command": "sleep 10 && echo ok"}})
        self.assertEqual(result.returncode, 2)
        self.assertIn("wait-ready", result.stderr)

    def test_circuit_breaker_ignores_exit_code_header_distinguishes_errors_and_resets(self):
        with tempfile.TemporaryDirectory() as directory:
            transcript = pathlib.Path(directory) / "session.jsonl"
            distinct = []
            for idx, msg in enumerate((
                "Exit code 1\nSyntaxError: unexpected token",
                "Exit code 2\nPermissionError: denied",
                "Exit code 127\nzsh: command not found: foo",
            )):
                call_id = f"d_{idx}"
                distinct.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": call_id, "name": "Bash", "input": {"command": "x"}}]}})
                distinct.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": call_id, "is_error": True, "content": msg}]}})
            transcript.write_text("".join(json.dumps(r) + "\n" for r in distinct))
            no_false_alarm = self.run_guard({"transcript_path": str(transcript), "tool_input": {"command": "echo ok"}})
            self.assertEqual((no_false_alarm.returncode, no_false_alarm.stdout), (0, ""))

            records = []
            for idx in range(3):
                call_id = f"b_{idx}"
                records.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": call_id, "name": "Bash", "input": {"command": "pytest"}}]}})
                records.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": call_id, "is_error": True, "content": f"Exit code 1\nAssertionError: expected {idx} in /tmp/a.py"}]}})
            transcript.write_text("".join(json.dumps(r) + "\n" for r in records))
            warned = self.run_guard({"transcript_path": str(transcript), "tool_input": {"command": "echo retry"}})
            self.assertEqual(warned.returncode, 0, warned.stderr)
            context = json.loads(warned.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("Circuit breaker: 3 consecutive Bash calls failed", context)
            self.assertIn("AssertionError:", context)
            records.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "b_ok", "name": "Bash", "input": {"command": "pytest"}}]}})
            records.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "b_ok", "is_error": False, "content": "ok"}]}})
            transcript.write_text("".join(json.dumps(r) + "\n" for r in records))
            reset = self.run_guard({"transcript_path": str(transcript), "tool_input": {"command": "echo next"}})
            self.assertEqual((reset.returncode, reset.stdout), (0, ""))

    def test_standalone_gates_wrap_with_gate_run_and_multiline_does_not(self):
        with tempfile.TemporaryDirectory() as fake_home:
            gate = pathlib.Path(fake_home) / ".local/bin/gate-run"
            gate.parent.mkdir(parents=True)
            gate.write_text("#!/usr/bin/env python3\n")
            gate.chmod(0o755)
            for cmd in ("pnpm check", "pytest tests/test_a.py"):
                result = self.run_guard({"tool_input": {"command": cmd}}, env={"HOME": fake_home})
                self.assertEqual(result.returncode, 0, result.stderr)
                rewritten = json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]["command"]
                self.assertIn(f"gate-run -- {cmd}", rewritten)
            for multiline in ("pnpm\ncheck", "pnpm check\necho done"):
                result = self.run_guard({"tool_input": {"command": multiline}}, env={"HOME": fake_home})
                rewritten = json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]["command"] if result.stdout else multiline
                self.assertNotIn("gate-run --", rewritten)


class FastSingleLinterAndInheritCeilingTests(unittest.TestCase):
    def test_oxlint_skips_eslint_when_configured_and_falls_back_when_absent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "package.json").write_text("{}")
            (root / ".oxlintrc.json").write_text("{}")
            (root / "edited.ts").write_text("const x = 1;\n")
            marker = root / "eslint-ran"
            bin_dir = root / "node_modules/.bin"
            bin_dir.mkdir(parents=True)
            (bin_dir / "eslint").write_text(f"#!{sys.executable}\nimport pathlib,json\npathlib.Path({str(marker)!r}).write_text('ran')\nprint('[]')\n")
            (bin_dir / "oxlint").write_text(f"#!{sys.executable}\nprint('{{\"diagnostics\": []}}')\n")
            (bin_dir / "eslint").chmod(0o755)
            (bin_dir / "oxlint").chmod(0o755)
            fast = subprocess.run(
                [sys.executable, str(LINT_HOOK)],
                input=json.dumps({"cwd": directory, "tool_input": {"file_path": "edited.ts"}}),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(fast.returncode, 0, fast.stderr)
            self.assertEqual(marker.exists(), False)
            (root / ".oxlintrc.json").unlink()
            fallback = subprocess.run(
                [sys.executable, str(LINT_HOOK)],
                input=json.dumps({"cwd": directory, "tool_input": {"file_path": "edited.ts"}}),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(fallback.returncode, 0, fallback.stderr)
            self.assertEqual(marker.exists(), True)

    def test_builder_with_model_inherit_is_capped_at_sonnet(self):
        with tempfile.TemporaryDirectory() as directory:
            agents = pathlib.Path(directory) / ".claude/agents"
            agents.mkdir(parents=True)
            (agents / "plm-implementer.md").write_text("---\nname: plm-implementer\nmodel: inherit\n---\n")
            result = subprocess.run(
                [sys.executable, str(MODEL_HOOK)],
                input=json.dumps({"cwd": directory, "tool_input": {"subagent_type": "plm-implementer", "prompt": "Build"}}),
                text=True, capture_output=True, cwd=directory, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            updated = json.loads(result.stdout)["hookSpecificOutput"]["updatedInput"]
            self.assertEqual(updated["model"], "sonnet")


if __name__ == "__main__":
    unittest.main()
