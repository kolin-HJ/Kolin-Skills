import datetime
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest

CLI = pathlib.Path(__file__).resolve().parent.parent / "bin/kolin-skills"
SLEEP = "import time; time.sleep(300)"
SLOW_EXIT = "import signal, sys, time; signal.signal(signal.SIGTERM, lambda *_: (time.sleep(1.5), sys.exit(0))); time.sleep(300)"
FAKE_PS = """if [ "$1" = "-p" ]; then exec /bin/ps "$@"; fi
case "$*" in *ppid=*) cat PS_TABLE; exit 0;; esac
while IFS=: read -r pid line; do
  kill -0 "$pid" 2>/dev/null && echo "$line"
done < PS_OUT
exit 0
"""


class StacksTests(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp())
        self.bin = self.home / "fakebin"
        self.bin.mkdir()
        self.ps_lines = []
        self.owners = {}
        self.checkout = (self.home / "checkout").resolve()
        self.checkout.mkdir()
        self.lsof_out = ""
        self.table_lines = []

    def tearDown(self):
        for owner in self.owners.values():
            owner.kill()
            owner.wait()
        shutil.rmtree(self.home)

    def executable(self, path, body):
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def stack(self, name, hours_started, root=None, transcript_hours=None, running=True, owner_argv0="supabase", owner_code=SLEEP):
        directory = self.home / ".supabase/stacks" / name
        directory.mkdir(parents=True)
        root = root or str(self.checkout)
        owner = subprocess.Popen([sys.executable, "-c", owner_code, owner_argv0])
        threading.Thread(target=owner.wait, daemon=True).start()
        self.owners[name] = owner
        (directory / "state.json").write_text(json.dumps({"identity": {"projectRoot": root}, "runtime": "native"}))
        started = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours_started)
        (directory / "owner.json").write_text(json.dumps({"startedAt": started.isoformat().replace("+00:00", "Z"), "pid": owner.pid}))
        if running:
            self.ps_lines.append(f"{owner.pid}:/cache/bin/.postgres-wrapped -D {directory}/data/x")
            self.table_lines.append(f"{owner.pid} 1 /cache/bin/.postgres-wrapped -D {directory}/data/x")
        if transcript_hours is not None:
            self.touch_transcript(root, transcript_hours)

    def touch_transcript(self, root, hours_ago):
        transcript = self.home / ".claude_personal/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root)) / "s.jsonl"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.write_text("{}")
        when = datetime.datetime.now().timestamp() - hours_ago * 3600
        os.utime(transcript, (when, when))

    def verify_server(self, name, hours_started, transcript_hours=None, manager="pnpm", exit_code=0, server_pid=1):
        root = self.home / ".t3/worktrees/repo" / name
        (root / ".verify").mkdir(parents=True)
        (root / "package.json").write_text(json.dumps({"packageManager": f"{manager}@1.0.0"}))
        started = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours_started)
        (root / ".verify/state.json").write_text(json.dumps({"startedAt": started.isoformat().replace("+00:00", "Z"), "serverPid": server_pid, "chromePid": 2}))
        self.executable(self.bin / manager, f'echo "{manager} $PWD $*" >> {self.home / "cleanup.log"}; exit {exit_code}')
        if transcript_hours is not None:
            self.touch_transcript(root, transcript_hours)
        return root

    def cleanup_calls(self):
        log = self.home / "cleanup.log"
        return log.read_text().splitlines() if log.exists() else []

    def backend(self, name, title):
        self.table_lines.append(f"99{len(self.table_lines)} {self.owners[name].pid} postgres: main: {title}          ")

    def signalled(self, name):
        try:
            self.owners[name].wait(timeout=1)
        except subprocess.TimeoutExpired:
            return False
        return True

    def run_cli(self, *args):
        (self.home / "ps.out").write_text("\n".join(self.ps_lines) + "\n")
        (self.home / "ps.table").write_text("\n".join(self.table_lines) + "\n")
        self.executable(self.bin / "ps", FAKE_PS.replace("PS_OUT", str(self.home / "ps.out")).replace("PS_TABLE", str(self.home / "ps.table")))
        (self.home / "lsof.out").write_text(self.lsof_out)
        self.executable(self.bin / "lsof", f"cat {self.home / 'lsof.out'}")
        env = {**os.environ, "HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}", "CLAUDE_CONFIG_DIR": str(self.home / ".claude")}
        return subprocess.run([sys.executable, str(CLI), "stacks", *args], env=env, text=True, capture_output=True, timeout=60)

    def test_idle_stack_is_listed_then_stopped_by_signalling_its_owner(self):
        self.stack("a1", 30)
        listed = self.run_cli()
        self.assertIn(f"idle  {self.checkout}", listed.stdout)
        self.assertIsNone(self.owners["a1"].poll())
        stopped = self.run_cli("--stop")
        self.assertEqual(stopped.returncode, 0)
        self.assertIn(f"{self.checkout}: stopped", stopped.stdout)
        self.assertTrue(self.signalled("a1"))
        self.assertEqual(self.owners["a1"].returncode, -15)

    def test_stop_waits_until_postgres_is_gone(self):
        self.stack("a1", 30, owner_code=SLOW_EXIT)
        result = self.run_cli("--stop")
        self.assertIn(f"{self.checkout}: stopped", result.stdout)
        self.assertEqual(result.returncode, 0)

    def test_stack_with_fresh_transcript_is_kept(self):
        self.stack("a1", 30, transcript_hours=0.5)
        result = self.run_cli("--stop")
        self.assertIn(f"keep  {self.checkout}", result.stdout)
        self.assertFalse(self.signalled("a1"))

    def test_stack_with_old_transcript_is_stopped(self):
        self.stack("a1", 30, transcript_hours=5)
        self.run_cli("--stop")
        self.assertTrue(self.signalled("a1"))

    def test_recently_started_stack_is_kept(self):
        self.stack("a1", 3)
        result = self.run_cli("--stop")
        self.assertIn("keep", result.stdout)
        self.assertFalse(self.signalled("a1"))
        self.run_cli("--stop", "--idle-hours", "1")
        self.assertTrue(self.signalled("a1"))

    def test_stack_without_running_postgres_is_ignored(self):
        self.stack("a1", 30, running=False)
        self.assertIn("0 running, 0 idle", self.run_cli("--stop").stdout)
        self.assertFalse(self.signalled("a1"))

    def test_owner_pid_that_is_not_supabase_is_never_signalled(self):
        self.stack("a1", 30, owner_argv0="reused")
        result = self.run_cli("--stop")
        self.assertIn("is not a supabase process", result.stdout)
        self.assertEqual(result.returncode, 1)
        self.assertFalse(self.signalled("a1"))

    def test_root_with_a_working_process_is_skipped(self):
        self.stack("a1", 30)
        self.stack("a2", 30, root="/work/other")
        self.lsof_out = f"p10\ncnode\nn{self.checkout}/src\np11\ncsupabase\nn/work/other\n"
        result = self.run_cli("--stop")
        self.assertIn("skipped", result.stdout)
        self.assertFalse(self.signalled("a1"))
        self.assertTrue(self.signalled("a2"))

    def test_a_leftover_headless_browser_does_not_keep_an_idle_stack_alive(self):
        self.stack("a1", 30)
        self.stack("a2", 30, root="/work/other")
        self.table_lines += ["800 1 /Applications/Google Chrome --headless=new --remote-debugging-port=0", "801 800 Google Chrome Helper", "802 1 /Applications/chrome_crashpad_handler",
                             "900 1 /Applications/Google Chrome --remote-debugging-port=0"]
        self.lsof_out = f"p800\ncGoogle Chrome\nn{self.checkout}\np801\ncGoogle Chrome Helper\nn{self.checkout}\np802\ncchrome_crashpad_\nn{self.checkout}\np900\ncGoogle Chrome\nn/work/other\n"
        result = self.run_cli("--stop")
        self.assertTrue(self.signalled("a1"), result.stdout)
        self.assertIn("skipped: a process works in /work/other", result.stdout)
        self.assertFalse(self.signalled("a2"))

    def test_stack_serving_a_query_is_kept_and_idle_connections_do_not_count(self):
        self.stack("a1", 30)
        self.stack("a2", 30, root="/work/other")
        self.backend("a1", "postgres postgres [local] COPY")
        self.backend("a2", "postgres postgres [local] idle")
        self.backend("a2", "autovacuum launcher")
        result = self.run_cli("--stop")
        self.assertIn(f"skipped: a client is running a query on the database of {self.checkout}", result.stdout)
        self.assertFalse(self.signalled("a1"))
        self.assertTrue(self.signalled("a2"))

    def test_transcript_folder_name_replaces_every_symbol(self):
        self.stack("a1", 30, root="/work/my_app.v2", transcript_hours=0.5)
        self.assertIn("keep  /work/my_app.v2", self.run_cli().stdout)

    def test_idle_verify_server_gets_the_repos_own_cleanup(self):
        root = self.verify_server("a1", 30, transcript_hours=5)
        listed = self.run_cli()
        self.assertIn(f"idle  {root}  verify server", listed.stdout)
        self.assertEqual(self.cleanup_calls(), [])
        stopped = self.run_cli("--stop")
        self.assertEqual(stopped.returncode, 0)
        self.assertIn(f"{root}: stopped", stopped.stdout)
        self.assertEqual(self.cleanup_calls(), [f"pnpm {root.resolve()} -s verify cleanup"])

    def test_idle_verify_server_in_a_bun_repo_cleans_up_through_bun(self):
        root = self.verify_server("b1", 30, transcript_hours=5, manager="bun")
        stopped = self.run_cli("--stop")
        self.assertEqual(stopped.returncode, 0)
        self.assertEqual(self.cleanup_calls(), [f"bun {root.resolve()} run --silent verify cleanup"])

    def test_verify_server_with_a_fresh_transcript_or_a_recent_start_is_kept(self):
        self.verify_server("busy", 30, transcript_hours=0.5)
        self.verify_server("new", 1)
        result = self.run_cli("--stop")
        self.assertIn("keep  ", result.stdout)
        self.assertIn("2 verify servers, 0 idle", result.stdout)
        self.assertEqual(self.cleanup_calls(), [])

    def test_verify_server_is_kept_while_another_process_works_in_its_checkout(self):
        root = self.verify_server("live", 30, server_pid=500)
        self.table_lines += ["500 1 next-server", "501 500 node turbopack-worker", "700 1 codex"]
        self.lsof_out = f"p500\ncnext-server\nn{root}\np501\ncnode\nn{root}\np700\ncnode\nn{root}\n"
        result = self.run_cli("--stop")
        self.assertIn(f"skipped: a process works in {root}", result.stdout)
        self.assertEqual(self.cleanup_calls(), [])

    def test_verify_servers_own_processes_do_not_keep_it_alive(self):
        root = self.verify_server("stale", 30, server_pid=500)
        self.table_lines += ["500 1 next-server", "501 500 node turbopack-worker"]
        self.lsof_out = f"p500\ncnext-server\nn{root}\np501\ncnode\nn{root}\n"
        result = self.run_cli("--stop")
        self.assertIn(f"{root}: stopped", result.stdout)

    def test_unknown_package_manager_is_one_failure_line_and_others_still_stop(self):
        odd = self.verify_server("yarn-repo", 30, manager="yarn")
        bun = self.verify_server("bun-repo", 30, manager="bun")
        result = self.run_cli("--stop")
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"{odd}: verify cleanup not run: no cleanup runner for packageManager yarn", result.stdout)
        self.assertIn(f"{bun}: stopped", result.stdout)

    def test_unreadable_verify_states_are_one_line_each_and_others_still_stop(self):
        good = self.verify_server("good", 30, manager="bun")
        for name, body in [("list", "[]"), ("naive", json.dumps({"startedAt": "2026-01-01T00:00:00"})), ("broken", "{")]:
            root = self.home / ".t3/worktrees/repo" / name
            (root / ".verify").mkdir(parents=True)
            (root / ".verify/state.json").write_text(body)
        result = self.run_cli("--stop")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count("unreadable verify state"), 3)
        self.assertIn(f"{good}: stopped", result.stdout)

    def test_failed_verify_cleanup_fails_the_command(self):
        root = self.verify_server("a1", 30, exit_code=1)
        result = self.run_cli("--stop")
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"{root}: verify cleanup failed", result.stdout)


if __name__ == "__main__":
    unittest.main()
