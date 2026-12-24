import os
import pathlib
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
WRAPPER = REPO / "bin/hj-brain"
GIT = "git"


def git(cwd, *args):
    return subprocess.run(
        [GIT, "-C", str(cwd), "-c", "user.email=t@t", "-c", "user.name=t", *args],
        check=True, capture_output=True, text=True,
    )


def load_wrapper():
    return runpy.run_path(str(WRAPPER), run_name="not_main")


class HjBrainTests(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.home)
        self.record = self.home / "record.txt"
        self.env = {
            key: value for key, value in os.environ.items()
            if not key.startswith("GIT_") and key not in {"HJ_BRAIN_DIR", "HJ_BRAIN_NO_PULL", "HJ_BRAIN_PULL_TTL"}
        }
        self.env["HOME"] = str(self.home)
        self.env["HJ_BRAIN_RECORD"] = str(self.record)

    def write_brain(self, root):
        cli = root / "bin/brain"
        cli.parent.mkdir(parents=True)
        cli.write_text(
            "#!/bin/sh\n"
            "printf '%s\\n' \"$0\" \"$@\" > \"$HJ_BRAIN_RECORD\"\n"
        )
        cli.chmod(0o755)
        return cli

    def run_wrapper(self, *args, extra=None, timeout=20):
        env = dict(self.env)
        if extra:
            env.update(extra)
        return subprocess.run(
            [sys.executable, str(WRAPPER), *args],
            env=env, text=True, capture_output=True, timeout=timeout,
        )

    def recorded(self):
        return self.record.read_text().splitlines()

    def test_hj_brain_dir_beats_workspace_and_home(self):
        chosen = self.home / "override"
        workspace = self.home / "workspace"
        workspace.mkdir()
        self.write_brain(chosen)
        result = self.run_wrapper(
            "search", "sku", extra={"HJ_BRAIN_DIR": str(chosen), "HJ_BRAIN_NO_PULL": "1"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded(), [str(chosen / "bin/brain"), "search", "sku"])
        module = load_wrapper()
        self.assertEqual(
            module["brain_dir"]({"HJ_BRAIN_DIR": str(chosen)}, home=self.home, workspace=workspace),
            chosen,
        )
        self.assertEqual(module["brain_dir"]({}, home=self.home, workspace=workspace), workspace)
        missing = self.home / "no-workspace"
        self.assertEqual(
            module["brain_dir"]({}, home=self.home, workspace=missing),
            self.home / "hj-brain",
        )

    def test_arguments_are_forwarded_to_the_brain_cli(self):
        root = self.home / "hj-brain"
        self.write_brain(root)
        result = self.run_wrapper(
            "rules-for", "item.sku", "--json",
            extra={"HJ_BRAIN_DIR": str(root), "HJ_BRAIN_NO_PULL": "1"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded(), [str(root / "bin/brain"), "rules-for", "item.sku", "--json"])

    def seeded_clone(self):
        seed = self.home / "seed"
        self.write_brain(seed)
        git(seed, "init", "-q", "-b", "main")
        git(seed, "add", "-A")
        git(seed, "commit", "-qm", "init")
        origin = self.home / "origin.git"
        git(self.home, "clone", "-q", "--bare", "--no-local", str(seed), str(origin))
        clone = self.home / "clone"
        git(self.home, "clone", "-q", str(origin), str(clone))
        other = self.home / "other"
        git(self.home, "clone", "-q", str(origin), str(other))
        return clone, other

    def age_fetch_head(self, root, seconds=20 * 60):
        marker = root / ".git/FETCH_HEAD"
        if not marker.is_file():
            marker.write_text("")
        stamp = time.time() - seconds
        os.utime(marker, (stamp, stamp))
        pulled = root / ".git/hj-brain-pulled"
        if pulled.is_file():
            os.utime(pulled, (stamp, stamp))

    def advance_origin(self, other, name):
        (other / name).write_text(name + "\n")
        git(other, "add", "-A")
        git(other, "commit", "-qm", name)
        git(other, "push", "-q", "origin", "main")

    def head(self, root):
        return git(root, "rev-parse", "HEAD").stdout.strip()

    def test_pulls_when_clean_and_stale(self):
        clone, other = self.seeded_clone()
        before = self.head(clone)
        self.advance_origin(other, "ahead")
        self.age_fetch_head(clone)
        result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.head(clone), before)
        self.assertEqual(self.head(clone), self.head(other))
        self.assertEqual(self.recorded()[1:], ["search", "lead"])

    def touch_fetch_head(self, root):
        marker = root / ".git/FETCH_HEAD"
        if not marker.is_file():
            marker.write_text("")
        now = time.time()
        os.utime(marker, (now, now))

    def test_skips_pull_when_fetch_head_is_fresh(self):
        clone, other = self.seeded_clone()
        before = self.head(clone)
        self.touch_fetch_head(clone)
        self.advance_origin(other, "fresh-skip")
        result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.head(clone), before)
        self.assertEqual(self.recorded()[1:], ["search", "lead"])

    def test_unsaved_local_files_do_not_block_updates(self):
        clone, other = self.seeded_clone()
        self.advance_origin(other, "ahead")
        (clone / "draft.md").write_text("local\n")
        self.age_fetch_head(clone)
        result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.head(clone), self.head(other))
        self.assertEqual((clone / "draft.md").read_text(), "local\n")
        self.assertEqual(result.stderr, "")

    def test_says_so_when_the_copy_cannot_update(self):
        clone, other = self.seeded_clone()
        before = self.head(clone)
        self.advance_origin(other, "clash")
        (clone / "clash").write_text("mine\n")
        self.age_fetch_head(clone)
        for _ in range(2):
            result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
            self.assertEqual(result.returncode, 0)
            self.assertIn("1 commit behind GitHub", result.stderr)
        self.assertEqual(self.head(clone), before)
        self.assertEqual((clone / "clash").read_text(), "mine\n")

    def test_skips_pull_when_no_pull_is_set(self):
        clone, other = self.seeded_clone()
        before = self.head(clone)
        self.advance_origin(other, "no-pull")
        self.age_fetch_head(clone)
        result = self.run_wrapper(
            "search", "lead", extra={"HJ_BRAIN_DIR": str(clone), "HJ_BRAIN_NO_PULL": "1"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.head(clone), before)
        self.assertEqual(self.recorded()[1:], ["search", "lead"])

    def test_skips_pull_before_sync(self):
        clone, other = self.seeded_clone()
        before = self.head(clone)
        self.advance_origin(other, "sync-skip")
        self.age_fetch_head(clone)
        result = self.run_wrapper("sync", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.head(clone), before)
        self.assertEqual(self.recorded()[1:], ["sync"])

    def test_offline_pull_does_not_fail_the_query(self):
        clone, _other = self.seeded_clone()
        git(clone, "remote", "set-url", "origin", "https://127.0.0.1:1/hj-brain.git")
        self.age_fetch_head(clone)
        result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded()[1:], ["search", "lead"])
        self.assertIn("could not reach GitHub", result.stderr)
        again = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertIn("could not reach GitHub", again.stderr)

    def test_reaching_github_again_clears_the_warning(self):
        clone, other = self.seeded_clone()
        git(clone, "remote", "set-url", "origin", "https://127.0.0.1:1/hj-brain.git")
        self.age_fetch_head(clone)
        self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        git(clone, "remote", "set-url", "origin", str(self.home / "origin.git"))
        self.advance_origin(other, "back")
        self.age_fetch_head(clone)
        result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.head(clone), self.head(other))

    def test_another_tools_fetch_clears_the_warning(self):
        clone, _other = self.seeded_clone()
        git(clone, "remote", "set-url", "origin", "https://127.0.0.1:1/hj-brain.git")
        self.age_fetch_head(clone)
        self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        git(clone, "remote", "set-url", "origin", str(self.home / "origin.git"))
        git(clone, "fetch", "-q")
        result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.stderr, "")

    def test_says_so_on_a_branch_or_commit_that_tracks_nothing(self):
        clone, other = self.seeded_clone()
        self.advance_origin(other, "ahead")
        for checkout in (("switch", "-qc", "local"), ("switch", "-q", "--detach")):
            git(clone, *checkout)
            self.age_fetch_head(clone)
            result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
            self.assertEqual(result.returncode, 0)
            self.assertIn("1 commit behind GitHub", result.stderr)

    def test_updates_a_linked_worktree_and_respects_the_wait(self):
        clone, other = self.seeded_clone()
        git(clone, "switch", "-q", "--detach")
        linked = self.home / "linked"
        git(clone, "worktree", "add", "-q", str(linked), "main")
        self.advance_origin(other, "first")
        self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(linked)})
        updated = self.head(other)
        self.assertEqual(self.head(linked), updated)
        self.advance_origin(other, "second")
        self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(linked)})
        self.assertEqual(self.head(linked), updated)

    def test_catches_up_when_another_tool_already_fetched(self):
        clone, other = self.seeded_clone()
        self.advance_origin(other, "ahead")
        git(clone, "fetch", "-q")
        result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.head(clone), self.head(other))

    def test_says_so_when_git_files_cannot_be_written(self):
        clone, other = self.seeded_clone()
        self.advance_origin(other, "ahead")
        self.age_fetch_head(clone)
        git_dir = clone / ".git"
        git_dir.chmod(0o555)
        self.addCleanup(git_dir.chmod, 0o755)
        result = self.run_wrapper("search", "lead", extra={"HJ_BRAIN_DIR": str(clone)})
        self.assertEqual(result.returncode, 0)
        self.assertIn("could not update this copy", result.stderr)

    def test_keeps_the_git_sign_in_settings_of_the_machine(self):
        wrapper = load_wrapper()
        kept = wrapper["git_env"]({"GIT_SSH_COMMAND": "ssh -i key", "GIT_ASKPASS": "ask", "GIT_DIR": "/elsewhere"})
        self.assertEqual(kept, {"GIT_SSH_COMMAND": "ssh -i key", "GIT_ASKPASS": "ask"})


if __name__ == "__main__":
    unittest.main()
