import argparse
import subprocess
import sys

from kolin_skills.apply import import_into_repo, pull, run_apply
from kolin_skills.audit import run_audit
from kolin_skills.check import check, check_drift, check_quick
from kolin_skills.helpers import QUICK_CHECK_SECONDS, REPO, without_git_repo_env
from kolin_skills.stacks import stacks
from kolin_skills.verify_servers import verify_servers
from kolin_skills.vendor import upstream


REPLAYS = {
    "pr-proof": [
        [sys.executable, "-m", "unittest", "-v", "tests/test_pr_body.py", "tests/test_pr_proof.py"],
        ["node", "--test", "skills/repo-standard/assets/check-pr-proof.test.mjs"],
    ],
    "install": [[sys.executable, "-m", "unittest", "-v", "tests/test_apply.py"]],
    "smoke": [[sys.executable, "-m", "unittest", "-v", "tests.test_efficiency.WaitReadyTests"]],
}


def main():
    parser = argparse.ArgumentParser(prog="kolin-skills", description="Make every agent harness on this machine match the Kolin-Skills repo.")
    commands = parser.add_subparsers(dest="command", required=True)
    apply_parser = commands.add_parser("apply", help="link and render the repo into home; idempotent and offline")
    apply_parser.add_argument("--check", action="store_true", help="report drift and change nothing")
    apply_parser.add_argument("--quiet", action="store_true", help="print only changes")
    apply_parser.add_argument("--adopt", action="store_true", help="wire home to this checkout when another one owns it")
    apply_parser.add_argument("--if-wired", action="store_true", help="do nothing unless home is wired to this checkout")
    pull_parser = commands.add_parser("pull", help="fast-forward the repo from its remote, then apply")
    pull_parser.add_argument("--quiet", action="store_true", help="print only changes")
    pull_parser.add_argument("--emit", choices=("claude", "antigravity"), default="claude", help="hook output format when --quiet is set")
    import_parser = commands.add_parser("import", help="move a skill or agent made in home into the repo, or list an npx skill in upstream/skills.json, then apply")
    import_parser.add_argument("path")
    upstream_parser = commands.add_parser("upstream", help="check out vendored pstack and cursor-team-kit at their pins, add missing third-party skills, then apply")
    upstream_parser.add_argument("--bump", action="store_true", help="move each vendor pin to its newest upstream commit and print what changed")
    upstream_parser.add_argument("--profile", metavar="NAME", help="also install an optional skill profile from upstream/profiles.json")
    stacks_parser = commands.add_parser("stacks", help="list running native Supabase stacks and `verify launch` servers; --stop stops the idle ones, and the session-start hook runs it")
    stacks_parser.add_argument("--stop", action="store_true", help="send SIGTERM to each idle stack's supabase owner process and wait for postgres to exit, and runs `pnpm -s verify cleanup` in each idle verify server's checkout; skips a root another process works in or whose database is serving a query")
    stacks_parser.add_argument("--idle-hours", type=float, default=6, help="a stack is idle only after it has run this many hours; the 2-hour transcript window stays fixed")
    check_parser = commands.add_parser("check", help="the gate: drift, strays, missing skills, spend caps, file length and tests")
    check_mode = check_parser.add_mutually_exclusive_group()
    check_mode.add_argument("--files", action="store_true", help="fast static checks: file length, instruction size, skill refs, hook commands, template paths")
    check_mode.add_argument("--quick", action="store_true", help=f"home only, under {QUICK_CHECK_SECONDS}s: links resolve, hooks and policy are wired, self-invoking skills are not model-locked")
    check_parser.add_argument("target", nargs="?", help="scan this tree for a vendored pstack pin, synced senior-reviewer, or every-PR reviewer gate that drifted from this repo (skips the rest of the gate)")
    drift_parser = commands.add_parser("check-drift", help="fail when a tree's vendored pstack, synced senior-reviewer, or every-PR reviewer gate drifts from this repo")
    drift_parser.add_argument("target", help="repo root to scan")
    audit_parser = commands.add_parser("audit", help="deterministically measure outcomes and the 7 engineering pillars on a repo")
    audit_parser.add_argument("target", nargs="?", default=".", help="repo root to audit (default: current directory)")
    audit_parser.add_argument("--days", type=int, default=30, help="outcome lookback window in days (default: 30)")
    audit_parser.add_argument("--json", dest="output_format", action="store_const", const="json", default="text", help="emit machine-readable JSON")
    verify = commands.add_parser("verify", help="replay an isolated behavior suite")
    verify.add_argument("feature", choices=REPLAYS)
    commands.add_parser("install", help="first run on a machine: upstream, apply, check")
    args = parser.parse_args()
    if args.command == "verify":
        env = without_git_repo_env()
        for command in REPLAYS[args.feature]:
            result = subprocess.run(command, cwd=REPO, env=env)
            if result.returncode:
                return result.returncode
        return 0
    if args.command == "apply":
        return run_apply(args.check, args.quiet, args.adopt, args.if_wired)
    if args.command == "pull":
        return pull(args.quiet, args.emit)
    if args.command == "import":
        return import_into_repo(args.path)
    if args.command == "upstream":
        return upstream(args.bump, args.profile)
    if args.command == "stacks":
        return stacks(args.stop, args.idle_hours) | verify_servers(args.stop, args.idle_hours)
    if args.command == "check":
        if args.quick:
            return check_quick()
        if args.target and not args.files:
            return check_drift(args.target)
        return check(files_only=args.files)
    if args.command == "check-drift":
        return check_drift(args.target)
    if args.command == "audit":
        return run_audit(args.target, days=args.days, output_format=args.output_format)
    fetched = upstream()
    return check() or fetched
