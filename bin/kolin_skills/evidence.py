import hashlib
import json
import pathlib
import shlex
import subprocess


def clean_head():
    if subprocess.check_output(["git", "rev-parse", "--show-prefix"]).strip():
        raise SystemExit("Run evidence commands from the repository root.")
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"]):
        raise SystemExit("Evidence requires a clean checkout. Commit the tested changes first.")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def digest(args):
    return hashlib.sha256(json.dumps(args).encode()).hexdigest()


def verification_line(path, command, head):
    if any(c in command for c in "\r\n`"):
        raise SystemExit("Use a single public command without backticks.")
    try:
        record = json.loads(pathlib.Path(path).read_text())
        args = shlex.split(command)
    except (OSError, ValueError):
        raise SystemExit("Unreadable evidence or invalid command.") from None
    if not isinstance(record, dict) or type(record.get("exit")) is not int or record != {
        "head": head, "command": digest(args), "exit": 0
    }:
        raise SystemExit("Expected a successful gate-run for this command and revision.")
    return f"- Ran: `{command}` exit 0 @ {head}"
