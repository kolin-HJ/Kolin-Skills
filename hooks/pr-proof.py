#!/usr/bin/env python3
import json
import pathlib
import re
import subprocess
import sys

DIFF_AUDIT = pathlib.Path(__file__).resolve().parent.parent / "bin/diff-audit"
PROOF = DIFF_AUDIT.parent.parent / "skills/repo-standard/assets/check-pr-proof.mjs"
TRIGGER = re.compile(r"(?:^|[;&|(\n])\s*(?:\w+=\S*\s+)*gh\s+pr\s+(create|ready)\b([^;&|)\n]*)")
MCP_CREATE_TOOLS = {"mcp__t3-code__pull_request_create", "mcp__t3_code__pull_request_create", "mcp_t3-code_pull_request_create"}
MCP_UPDATE_TOOLS = {"mcp__t3-code__pull_request_update", "mcp__t3_code__pull_request_update", "mcp_t3-code_pull_request_update"}
REPO_FLAG = re.compile(r"(?:--repo[=\s]|-R\s*)(\S+)")
PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][\w]*)\1.*?^\s*\2\s*$", re.DOTALL | re.MULTILINE)
QUOTED = re.compile(r"\"(?:\\.|[^\"\\])*\"|'[^']*'")
TEST_FILE = re.compile(r"(?:\.test\.|\.spec\.|(^|/)(?:__tests__|tests?)/)")
EXCLUDED_SIZE_FILE = re.compile(
    r"(?:^|/)(?:package-lock\.json|pnpm-lock\.yaml|yarn\.lock|bun\.lockb?|Cargo\.lock|poetry\.lock|uv\.lock|Gemfile\.lock|composer\.lock)$"
    r"|\.(?:snap|min\.js|min\.css|generated\.\w+|d\.ts|md)$"
    r"|(?:^|/)(?:generated|__generated__|dist|build)/"
)
MAX_PR_LINES = 800
MAX_BODY_CHARS = 2500
AUDIT_WAIVED = re.compile(r"^`?diff-audit`?,?[ \t]+because\b.*\S", re.IGNORECASE)
PR_FIELDS = "url,body,baseRefName,headRefName,headRefOid,isCrossRepository,isDraft,state"
NO_PR = "no pull requests found"


def run(cwd, *args, timeout=30, stdin=None):
    try:
        return subprocess.run(args, cwd=cwd, input=stdin, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as error:
        return subprocess.CompletedProcess(args, 1, "", str(error))


def named_pr(verb, rest, payload):
    if verb == "create":
        return PR_URL.findall(json.dumps(payload.get("tool_response") or ""))[-1:]
    repo = REPO_FLAG.search(rest)
    words = [word for word in REPO_FLAG.sub(" ", rest).split() if not word.startswith("-") and ">" not in word]
    return [*words[:1], *(["--repo", repo.group(1)] if repo else [])]


def mcp_pr_selector(tool_name, tool_input, payload):
    if tool_name in MCP_CREATE_TOOLS:
        if tool_input.get("draft"):
            return None
        urls = PR_URL.findall(json.dumps(payload.get("tool_response") or ""))
        return urls[-1:] or None
    if tool_name in MCP_UPDATE_TOOLS:
        if tool_input.get("ready") is not True and tool_input.get("body") is None:
            return None
        if tool_input.get("ready") is False:
            return None
        urls = PR_URL.findall(json.dumps(payload.get("tool_response") or ""))
        if urls:
            return urls[-1:]
        selector = []
        if tool_input.get("number"):
            selector.append(str(tool_input["number"]))
        if tool_input.get("repository"):
            selector.extend(["--repo", str(tool_input["repository"])])
        return selector
    return None


def is_release(pr):
    return pr["baseRefName"] == "main" and pr["headRefName"] == "staging" and not pr["isCrossRepository"]


def tool_uses(path):
    with path.open(errors="ignore") as handle:
        for line in handle:
            if '"tool_use"' not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            message = record.get("message") if isinstance(record, dict) else None
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tool_input = block.get("input")
                    yield str(block.get("name") or ""), tool_input if isinstance(tool_input, dict) else {}


def session_tool_uses(transcript):
    main = pathlib.Path(transcript)
    files = [main, *sorted(main.with_suffix("").glob("subagents/*.jsonl"))] if transcript and main.is_file() else []
    return [use for path in files for use in tool_uses(path)]


def audit_problems(base, kinds, cwd):
    allowed = [f"--allow={kind}" for kind in kinds]
    result = run(cwd, sys.executable, str(DIFF_AUDIT), base, "HEAD", *allowed, timeout=60)
    blocks = [line[len("block "):] for line in result.stdout.splitlines() if line.startswith("block ")]
    if result.returncode and not blocks:
        return [f"diff-audit could not run ({result.stderr.strip()[-200:]}), so nothing checked this diff for slop. Fix that, or add a filled-in line `- Not run: diff-audit, because ...`."]
    return [f"diff-audit: {block}. Fix it, or add a filled-in line `Allowed <kind>: ...`." for block in blocks]


def without_quoted_text(command):
    return QUOTED.sub(" ", HEREDOC.sub(" ", command))


def unseen_ran_lines(reported, uses):
    commands = [without_quoted_text(str(tool_input.get("command") or "")) for name, tool_input in uses if name == "Bash"]
    return [ran for ran in reported if not any(without_quoted_text(ran) in command for command in commands)] if commands else []


def inspect_proof(pr, files, cwd):
    data = {"body": pr["body"] or "", "changedFiles": [path for _, _, path in files], "head": pr["headRefOid"]}
    result = run(cwd, "node", str(PROOF), "--inspect", stdin=json.dumps(data))
    if result.returncode:
        raise SystemExit("PR evidence unchecked. Check Node and the installed proof script.")
    return json.loads(result.stdout)


def check(pr, payload, cwd):
    if run(cwd, "git", "rev-parse", "HEAD").stdout.strip() != pr["headRefOid"]:
        return inspect_proof(pr, [], cwd)["problems"], ["HEAD differs from the PR. Check the diff from its own checkout."]
    base_ref = pr["baseRefName"]
    base = f"origin/{base_ref}"
    fetched = run(cwd, "git", "fetch", "-q", "origin", f"+refs/heads/{base_ref}:refs/remotes/{base}")
    listed = run(cwd, "git", "diff", "--numstat", "-z", "--no-renames", f"{base}...{pr['headRefOid']}")
    files = [line.split("\t", 2) for line in listed.stdout.split("\0") if line]
    proof = inspect_proof(pr, files, cwd)
    problems, notes = proof["problems"], proof["notes"]
    if fetched.returncode or listed.returncode:
        notes.append(f"Could not refresh or compare {base}. The diff needs verification.")
    if proof["length"] > MAX_BODY_CHARS:
        notes.append(f"PR body is {proof['length']:,} chars. Trim it to one screen with pr-body.")
    changed = sum(int(a) + int(d) for a, d, path in files if a != "-" and d != "-"
                  and not TEST_FILE.search(path) and not EXCLUDED_SIZE_FILE.search(path))
    allowed_kinds = proof["allowed"]
    if changed > MAX_PR_LINES and "large-pr" not in allowed_kinds:
        problems.append(
            f"Diff has {changed:,} non-test changed lines (limit {MAX_PR_LINES}; policy stacks PRs over ~600 lines). "
            "Stack it into smaller PRs, or add a filled-in line `Allowed large-pr: <why>`."
        )
    if not any(AUDIT_WAIVED.match(reason) for reason in proof["notRun"]):
        problems += audit_problems(base, allowed_kinds, cwd)
    uses = session_tool_uses(payload.get("transcript_path") or "")
    unseen = unseen_ran_lines(proof["commands"], uses)
    if unseen:
        notes.append("These `Ran:` lines match no command in this session, so check that each really ran, or say what ran it: " + "; ".join(unseen[:5]))
    return problems, notes


def say_note(text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))


def main():
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    tool_name = str(payload.get("tool_name") or payload.get("toolName") or "")
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    if tool_name in MCP_CREATE_TOOLS or tool_name in MCP_UPDATE_TOOLS:
        selector = mcp_pr_selector(tool_name, tool_input, payload)
        if selector is None:
            return 0
    else:
        command = str(tool_input.get("command") or "")
        trigger = TRIGGER.search(without_quoted_text(command))
        if not trigger:
            return 0
        selector = named_pr(*trigger.groups(), payload)
    cwd = payload.get("cwd") or "."
    result = run(cwd, "gh", "pr", "view", *selector, "--json", PR_FIELDS)
    if result.returncode:
        if NO_PR not in result.stderr:
            say_note(f"pr-proof could not read the PR, so it checked nothing: {result.stderr.strip()[-200:]}")
        return 0
    try:
        pr = json.loads(result.stdout)
    except ValueError:
        say_note(f"pr-proof could not parse the PR from gh, so it checked nothing: {result.stdout.strip()[:200]}")
        return 0
    if pr["state"] != "OPEN" or pr["isDraft"] or is_release(pr):
        return 0
    problems, notes = check(pr, payload, cwd)
    if problems:
        undo = run(cwd, "gh", "pr", "ready", pr["url"], "--undo")
        drafted = "It is now a draft." if undo.returncode == 0 else f"Marking it draft failed: {undo.stderr.strip()[-200:]}"
        print(f"This PR is not ready for Kolin to trust yet. {drafted} Fix these, update it with `gh pr edit` or `pull_request_update`, then mark it ready.\n- " + "\n- ".join(problems), file=sys.stderr)
        return 2
    if notes:
        say_note(" ".join(notes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
