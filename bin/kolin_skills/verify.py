import fcntl
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import time

from kolin_skills.evidence import clean_head, digest
from kolin_skills.helpers import REPO, without_git_repo_env

MAP = ".kolin-verify.json"
ACTIONS = {"observe", "outcomes", "accept", "discover", "doctor", "run", "evidence", "cleanup"}


def strings(values):
    return isinstance(values, list) and values and all(isinstance(v, str) and v.strip() and "\0" not in v for v in values)


def contracts(root):
    try:
        data = json.loads((root / MAP).read_text())
    except (OSError, ValueError):
        raise SystemExit(f"Cannot read {MAP}. Run from a project root with a verification map.") from None
    if not isinstance(data, dict) or not data:
        raise SystemExit("Expected named verification targets.")
    for name, target in data.items():
        if not re.fullmatch("[a-z][a-z0-9-]*", name) or name in ACTIONS or not isinstance(target, dict):
            raise SystemExit("Invalid verification target.")
        if not strings(target.get("paths")) or not isinstance(target.get("checks"), list) or not target["checks"]:
            raise SystemExit(f"Expected paths and checks for {name}.")
        for check in target["checks"]:
            if not isinstance(check, dict) or not strings(check.get("argv")) or not strings([check.get("expect")]):
                raise SystemExit(f"Expected argv and observable result for {name}.")
    return data


def observed(check, output):
    argv, expect = check["argv"], check["expect"]
    lines = [line.strip() for line in output.splitlines() if expect in line]
    if argv[1:3] == ["-m", "unittest"]:
        return any(line.startswith(expect + " ") and line.endswith("... ok") for line in lines)
    if "--test" in argv:
        pattern = rf"(?:✔ {re.escape(expect)}(?: \([\d.]+ms\))?|ok \d+ - {re.escape(expect)})"
        return any(re.fullmatch(pattern, line) for line in lines)
    if pathlib.Path(argv[0]).name == "vitest":
        pattern = rf"✓ (?:.* > )?{re.escape(expect)}(?: [\d.]+m?s)?"
        return any(re.fullmatch(pattern, line) for line in lines)
    return bool(lines)


def exercise(root, target):
    for check in target["checks"]:
        result = subprocess.run(check["argv"], cwd=root, env=without_git_repo_env(),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        print(result.stdout, end="")
        if result.returncode:
            return result.returncode
        if not observed(check, result.stdout):
            print(f"Missing expected result: {check['expect']}")
            return 1
    return 0


def receipt(name):
    git_dir = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], text=True).strip()
    return pathlib.Path(git_dir) / f"kolin-verify-{name}.json"


def save(path, record):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as temp:
        json.dump(record, temp)
    pathlib.Path(temp.name).replace(path)


def accept(name, baseline):
    if not name or not baseline or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", baseline):
        raise SystemExit("Acceptance requires a target and --baseline TRUSTED_SHA.")
    head = clean_head()
    frozen = subprocess.run(["git", "show", f"{baseline}:{MAP}"], capture_output=True, text=True)
    if frozen.returncode:
        raise SystemExit("No verification map at the selected revision.")
    cases = json.loads(frozen.stdout).get(name, {}).get("accept")
    if not isinstance(cases, list) or not cases:
        raise SystemExit("No frozen acceptance cases for this target.")
    for index, case in enumerate(cases, 1):
        if not isinstance(case, dict) or not strings(case.get("argv")) or type(case.get("exit")) is not int or not isinstance(case.get("output"), str):
            raise SystemExit("Malformed acceptance case.")
        result = subprocess.run(case["argv"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=without_git_repo_env(), timeout=60)
        if result.returncode != case["exit"] or result.stdout != case["output"].encode():
            print(f"Counterexample {index} for {name} at {head} against {baseline}. Exit {result.returncode}, expected {case['exit']}.")
            return 1
    if clean_head() != head:
        raise SystemExit("Revision changed during acceptance.")
    print(f"Accepted {len(cases)} cases for {name} at {head} against {baseline}")
    return 0


def installed_probe(target, head, revision):
    probe = target.get("observe")
    if not isinstance(probe, dict) or revision != head:
        raise SystemExit("Choose an observable target with --revision matching this checkout.")
    if not strings(probe.get("argv")) or not strings([probe.get("expect"), probe.get("source")]):
        raise SystemExit("Expected an installed command, source and result.")
    command = probe["argv"][0]
    if pathlib.Path(command).name != command:
        raise SystemExit("Use the installed command name on PATH.")
    entry = shutil.which(command)
    source = pathlib.Path(probe["source"]).resolve()
    if not entry or not source.is_relative_to(pathlib.Path.cwd()) or pathlib.Path(entry).resolve() != source:
        raise SystemExit("Installed command does not resolve to this checkout.")
    return {"checks": [probe]}


def verify(args):
    action, name, baseline, interventions = args.action, args.target, args.baseline, args.intervention
    if args.revision and action != "observe":
        raise SystemExit("--revision requires observe.")
    if interventions and action != "run":
        raise SystemExit("--intervention requires run.")
    if action == "accept":
        return accept(name, baseline)
    if baseline:
        raise SystemExit("--baseline requires accept.")
    legacy = action not in ACTIONS
    root = REPO if legacy else pathlib.Path.cwd()
    targets = contracts(root)
    if legacy:
        if name or action not in targets:
            raise SystemExit("Unknown replay. Use verify discover.")
        return exercise(root, targets[action])
    if name is not None and name not in targets:
        raise SystemExit("Unknown target. Use verify discover.")
    if action in {"discover", "doctor"}:
        selected = {name: targets[name]} if name else targets
        missing = set()
        for key, target in selected.items():
            print(key, ", ".join(target["paths"]))
            for check in target["checks"]:
                print(" ", check["expect"])
                if not shutil.which(check["argv"][0]):
                    missing.add(check["argv"][0])
        if action == "doctor" and missing:
            raise SystemExit("Missing programs: " + ", ".join(sorted(missing)))
        return 0
    if not name:
        raise SystemExit("Choose a verification target.")
    path = receipt(name)
    with path.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(f"Another verification owns {name}.") from None
        return record(args, targets[name], path)


def scope_for(name, target, head):
    common = subprocess.check_output(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True)
    return {"repository": digest(common.strip()), "head": head, "target": name, "contract": digest(target)}


def current(path, scope):
    if not path.is_file():
        return {}
    try:
        history = json.loads(path.read_text())
    except (OSError, ValueError):
        raise SystemExit("Unreadable verification receipt. Inspect before cleanup.") from None
    if isinstance(history, dict) and all(history.get(k) == v for k, v in scope.items()):
        return history
    return {}


def proof_line(name, history):
    attempts = history.get("attempts")
    if attempts and type(attempts[-1].get("exit")) is int and attempts[-1]["exit"] == 0:
        return f"- Ran: `kolin-skills verify run {name}` exit 0 @ {history['head']}"
    return None


def mapped_lines(required, head):
    targets = contracts(pathlib.Path.cwd())
    for name in required:
        history = current(receipt(name), scope_for(name, targets[name], head))
        yield proof_line(name, history) or f"- TODO: kolin-skills verify run {name}"


def record(args, target, path):
    action, name = args.action, args.target
    if action == "cleanup":
        path.unlink(missing_ok=True)
        return 0
    head = clean_head()
    scope = scope_for(name, target, head)
    history = current(path, scope)
    if action == "outcomes":
        if not history:
            raise SystemExit("No outcomes on this revision.")
        print(json.dumps(history, indent=2))
        return 0
    if action in {"run", "observe"}:
        suite = installed_probe(target, head, args.revision) if action == "observe" else target
        if not history:
            history = dict(scope, attempts=[], reported_interventions=0)
        history["reported_interventions"] += args.intervention
        attempt = {"exit": None, "started": time.time()}
        history.setdefault("observations" if action == "observe" else "attempts", []).append(attempt)
        save(path, history)
        start = time.monotonic()
        status = exercise(pathlib.Path.cwd(), suite)
        attempt.update(seconds=round(time.monotonic() - start, 4), exit=status)
        if clean_head() != head:
            raise SystemExit("Revision changed during verification.")
        save(path, history)
        if status:
            return status
        if action == "observe":
            print(f"Observed installed {name} at {head}")
            return 0
    line = proof_line(name, history)
    if not line:
        raise SystemExit(f"Run kolin-skills verify run {name} for this revision.")
    print(line)
    return 0
