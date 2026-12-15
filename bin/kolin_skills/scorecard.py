from __future__ import annotations

import collections
import csv
import dataclasses
import decimal
import enum
import json
import math
import re
import statistics

FIELDS = ("kind,case,revision,profile,outcome,evidence,seconds,usd,attempts,interventions,"
          "repeats,reviews,useful,delegated,rewrites,defects,correction").split(",")
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
AMOUNT = re.compile(r"[0-9]{1,10}(?:\.[0-9]{1,8})?")
MIN_PAIRS = 5


class Outcome(enum.Enum):
    ACCEPTED = "accepted"
    FAILED = "failed"
    CRITICAL = "critical"


@dataclasses.dataclass(frozen=True)
class Run:
    outcome: Outcome
    seconds: decimal.Decimal
    usd: decimal.Decimal | None
    attempts: int
    interventions: int
    repeats: int
    reviews: int
    useful: int
    delegated: int
    rewrites: int
    defects: int | None


def parse(row, number):
    def require(valid, message):
        if not valid:
            raise SystemExit(f"scorecard row {number}: {message}")

    require(len(row) == len(FIELDS), "wrong field count")
    kind, case, revision, profile, result, evidence, elapsed, usd, *counts, defects, correction = row
    require(all(LABEL.fullmatch(v) for v in (kind, case, revision, profile)), "use short identifiers")
    require(not correction or LABEL.fullmatch(correction), "use one correction tag")
    require(result in {v.value for v in Outcome}, "expected accepted, failed or critical")
    require(evidence.strip() and evidence.strip().lower() not in {"-", "todo", "tbd"}, "missing evidence reference")
    require(AMOUNT.fullmatch(elapsed) and decimal.Decimal(elapsed) > 0, "expected positive seconds")
    require(not usd or AMOUNT.fullmatch(usd), "invalid spend")
    require(all(re.fullmatch(r"[0-9]{1,9}", v) for v in [*counts, defects or "0"]), "invalid count")
    run = Run(Outcome(result), decimal.Decimal(elapsed), decimal.Decimal(usd) if usd else None,
              *map(int, counts), int(defects) if defects else None)
    require(run.attempts > 0 and run.useful <= run.reviews and run.rewrites <= run.delegated, "inconsistent counts")
    return kind, (case, revision), profile, run, correction


@dataclasses.dataclass(frozen=True)
class Summary:
    accepted: frozenset
    elapsed: decimal.Decimal | None
    cost: decimal.Decimal | None


def summarize(profile, cases):
    runs = list(cases.values())
    accepted = frozenset(k for k, r in cases.items() if r.outcome is Outcome.ACCEPTED)
    first = sum(cases[k].attempts == 1 for k in accepted)
    elapsed = statistics.median(cases[k].seconds for k in accepted) if accepted else None
    cost = None
    if accepted and all(r.usd is not None for r in runs):
        cost = sum(r.usd for r in runs if r.usd is not None) / len(accepted)
    spend = f"${cost:.2f}/accepted" if cost is not None else "cost unknown"
    time = f"{elapsed:g}s median" if elapsed else "time unknown"
    observed = [r.defects for r in runs if r.defects is not None]
    print(f"  {profile}  {len(accepted)}/{len(runs)} accepted, {first}/{len(runs)} first try, {time}, {spend}")
    print(f"    {sum(r.interventions for r in runs)} interventions, {sum(r.repeats for r in runs)} repeats, "
          f"{sum(r.useful for r in runs)}/{sum(r.reviews for r in runs)} useful reviews, "
          f"{sum(r.rewrites for r in runs)}/{sum(r.delegated for r in runs)} rewrites, "
          f"{sum(observed)} defects ({len(observed)}/{len(runs)} observed), "
          f"{sum(r.outcome is Outcome.CRITICAL for r in runs)} critical")
    return Summary(accepted, elapsed, cost)


def compare(profiles, scores):
    baseline = next(iter(profiles))
    original = profiles[baseline]
    before = scores[baseline]
    for name, cases in list(profiles.items())[1:]:
        after = scores[name]
        if original.keys() != cases.keys():
            yield f"hold {name}, unmatched cases or revisions"
        elif not before.accepted <= after.accepted or any(r.outcome is Outcome.CRITICAL for r in cases.values()):
            yield f"hold {name}, lost acceptance or critical miss"
        elif any(r.defects is None or r.defects > 0 for r in cases.values()) or any(r.defects is None for r in original.values()):
            yield f"hold {name}, defects or incomplete follow-up"
        elif sum(r.interventions for r in cases.values()) > sum(r.interventions for r in original.values()):
            yield f"hold {name}, more interventions"
        elif len({case for case, _ in before.accepted}) < MIN_PAIRS or not before.cost or after.cost is None:
            yield f"hold {name}, need {MIN_PAIRS} matched successes and known spend with a positive baseline"
        elif (statistics.median(cases[k].seconds for k in before.accepted) * 4 <= before.elapsed * 3
              and after.cost * 4 <= before.cost * 3):
            yield f"{name} met time and cost targets against {baseline} on recorded cases"
        else:
            yield f"hold {name}, below the 25% time and cost targets"


def scorecard(path, ablation=None):
    groups = collections.defaultdict(dict)
    corrections = collections.defaultdict(dict)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        if next(rows, None) != FIELDS:
            raise SystemExit("scorecard header must be " + ",".join(FIELDS))
        for row in rows:
            kind, key, profile, run, correction = parse(row, rows.line_num)
            cases = groups[kind].setdefault(profile, {})
            if key in cases:
                raise SystemExit(f"scorecard row {rows.line_num}: duplicate case, include retries in the original row")
            cases[key] = run
            if correction:
                corrections[correction].setdefault((kind, key[0]), rows.line_num)
    if not groups:
        raise SystemExit("scorecard needs at least one measured task")
    if ablation is not None:
        if not LABEL.fullmatch(ablation) or any(len(profiles) != 2 for profiles in groups.values()):
            raise SystemExit("ablation needs one short rule label and exactly two profiles per kind")
        print(f"Offline ablation of {ablation} (control first, rule removed second)")
    for kind, profiles in groups.items():
        print(f"{kind} (baseline {next(iter(profiles))})")
        scores = {name: summarize(name, cases) for name, cases in profiles.items()}
        for decision in compare(profiles, scores):
            print("  " + decision)
    for tag, tasks in sorted(corrections.items()):
        if len(tasks) >= 2:
            rows = ", ".join(map(str, tasks.values()))
            print(f"Propose a regression check for {tag} ({len(tasks)} distinct tasks, evidence rows {rows})")
            print("  Replay both inputs at their recorded revisions. Isolate the shared cause, then assert the corrected outcome.")


def observed_once(record):
    if record.get("reported_interventions") != 0:
        return False
    end = 0
    for stage in ("attempts", "observations"):
        events = record.get(stage)
        if not isinstance(events, list) or len(events) != 1 or not isinstance(events[0], dict):
            return False
        event = events[0]
        start, duration = event.get("started"), event.get("seconds")
        if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in (start, duration)):
            return False
        if type(event.get("exit")) is not int or event["exit"] != 0 or start < end:
            return False
        end = start + duration
    return True


def readiness(directory):
    groups = collections.defaultdict(list)
    for path in sorted(directory.glob("*.json")):
        try:
            record = json.loads(path.read_text())
        except (ValueError, OSError):
            raise SystemExit("Unreadable outcome export.") from None
        fields = ("repository", "target", "contract", "head")
        if not isinstance(record, dict) or not all(isinstance(record.get(k), str) for k in fields):
            raise SystemExit("Expected an exported verification outcome.")
        repo, target, contract, head = (record[k] for k in fields)
        if not LABEL.fullmatch(target) or not re.fullmatch("[a-f0-9]{40}|[a-f0-9]{64}", head) or not all(re.fullmatch("[a-f0-9]{64}", value) for value in (repo, contract)):
            raise SystemExit("Invalid outcome identifiers.")
        groups[repo, target, contract].append(record)
    if not groups:
        raise SystemExit("No outcome exports found.")
    for (repo, target, contract), records in groups.items():
        count = len({record["head"] for record in records})
        verdict = "hold"
        if count >= MIN_PAIRS and count == len(records) and all(map(observed_once, records)):
            verdict = "eligible for human review"
        print(f"{target} {repo[:8]} {contract[:8]} {count} revisions, {verdict}. Permissions unchanged.")
