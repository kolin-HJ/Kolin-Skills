import datetime
import json
import os
import pathlib
import re
import signal
import subprocess
import time

from kolin_skills.helpers import HOME, antigravity_transcript_files

STACKS_DIR = HOME / ".supabase/stacks"
FRESH_TRANSCRIPT_HOURS = 2
STOP_WAIT_SECONDS = 15
ACTIVE_BACKEND = re.compile(r"^postgres: \S+: \S+ \S+ (?:\[local\]|\S+\(\d+\)) (?!idle$)\S")


def process_commands(*selector):
    return subprocess.run(["ps", *(selector or ["-axww"]), "-o", "command="], capture_output=True, text=True).stdout


def postmaster_marker(directory):
    return f".postgres-wrapped -D {directory}/"


def postgres_running(directory):
    return postmaster_marker(directory) in process_commands()


def process_table():
    rows = [line.split(None, 2) for line in process_commands("-axww", "-o", "pid=,ppid=").splitlines() if line.strip()]
    return [(int(pid), int(ppid), command.rstrip()) for pid, ppid, command in rows]


def serving_query(directory, table):
    postmasters = {pid for pid, _, command in table if postmaster_marker(directory) in command}
    return any(ppid in postmasters and ACTIVE_BACKEND.match(command) for _, ppid, command in table)


def running_stacks():
    commands = process_commands()
    stacks_found = []
    for directory in sorted(STACKS_DIR.iterdir()) if STACKS_DIR.is_dir() else []:
        if postmaster_marker(directory) not in commands:
            continue
        state = json.loads((directory / "state.json").read_text())
        if state.get("runtime") != "native":
            continue
        owner = json.loads((directory / "owner.json").read_text())
        stacks_found.append({"id": directory.name, "pid": owner["pid"], "root": state["identity"]["projectRoot"], "started": datetime.datetime.fromisoformat(owner["startedAt"].replace("Z", "+00:00"))})
    return stacks_found


def antigravity_writes_for(root):
    needle = os.path.realpath(root)
    writes = []
    for path in antigravity_transcript_files():
        try:
            mtime = path.stat().st_mtime
            with path.open(errors="ignore") as handle:
                head = handle.read(16_384)
        except OSError:
            continue
        if root in head or needle in head:
            writes.append(mtime)
    return writes


def hours_since_transcript(root):
    name = re.sub(r"[^A-Za-z0-9]", "-", root)
    config_dirs = {pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR", HOME / ".claude")), HOME / ".claude", HOME / ".claude_personal"}
    writes = [path.stat().st_mtime for config in config_dirs for path in (config / "projects" / name).rglob("*") if path.is_file()]
    writes += antigravity_writes_for(root)
    return (datetime.datetime.now().timestamp() - max(writes)) / 3600 if writes else None


def is_idle(stack, idle_hours):
    started_hours = (datetime.datetime.now(datetime.timezone.utc) - stack["started"]).total_seconds() / 3600
    quiet = stack["transcript_hours"] is None or stack["transcript_hours"] > FRESH_TRANSCRIPT_HOURS
    return started_hours > idle_hours and quiet


def signal_owner(stack):
    if "supabase" not in process_commands("-p", str(stack["pid"])):
        return False
    os.kill(stack["pid"], signal.SIGTERM)
    return True


def stop_stacks(targets):
    signalled = [stack for stack in targets if signal_owner(stack)]
    deadline = time.monotonic() + STOP_WAIT_SECONDS
    while time.monotonic() < deadline and any(postgres_running(STACKS_DIR / stack["id"]) for stack in signalled):
        time.sleep(0.5)
    for stack in targets:
        if stack not in signalled:
            print(f"  {stack['root']}: owner pid {stack['pid']} is not a supabase process")
        else:
            print(f"  {stack['root']}: {'still running' if postgres_running(STACKS_DIR / stack['id']) else 'stopped'}")
    return all(stack in signalled and not postgres_running(STACKS_DIR / stack["id"]) for stack in targets)


def process_tree(table, leaders):
    tree, grew = set(leaders), True
    while grew:
        children = {pid for pid, ppid, _ in table if ppid in tree} - tree
        tree |= children
        grew = bool(children)
    return tree


def busy_roots(roots, ignore_pids=frozenset()):
    listing = subprocess.run(["lsof", "-a", "-d", "cwd", "-F", "pcn"], capture_output=True, text=True).stdout
    busy, pid, command = set(), 0, ""
    for line in listing.splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("c"):
            command = line[1:]
        elif line.startswith("n") and pid not in ignore_pids and not command.startswith(("supabase", "postgres", ".postgres")):
            busy.update(root for root in roots if line[1:] == root or line[1:].startswith(root + "/"))
    return busy


def stacks(stop, idle_hours):
    found = running_stacks()
    for stack in found:
        stack["transcript_hours"] = hours_since_transcript(stack["root"])
        stack["idle"] = is_idle(stack, idle_hours)
    idle = [stack for stack in found if stack["idle"]]
    busy = busy_roots({stack["root"] for stack in idle}) if stop and idle else set()
    for stack in found:
        transcript = "none" if stack["transcript_hours"] is None else f"{stack['transcript_hours']:.1f}h ago"
        print(f"{'idle' if stack['idle'] else 'keep'}  {stack['root']}  started {stack['started'].astimezone():%Y-%m-%d %H:%M}  transcript {transcript}")
    print(f"{len(found)} running, {len(idle)} idle")
    if not stop:
        return 0
    table = process_table() if idle else []
    querying = {stack["root"] for stack in idle if serving_query(STACKS_DIR / stack["id"], table)}
    for stack in idle:
        if stack["root"] in busy:
            print(f"  skipped: a process works in {stack['root']}")
        elif stack["root"] in querying:
            print(f"  skipped: a client is running a query on the database of {stack['root']}")
    return 0 if stop_stacks([stack for stack in idle if stack["root"] not in busy | querying]) else 1
