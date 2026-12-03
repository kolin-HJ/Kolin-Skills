#!/usr/bin/env python3
import json
import os
import pathlib
import sys

from hook_payload import allow_empty, parse_emit, transcript_path_of

WARN_AT = (55, 65)


def assistant_turns(transcript_path):
    path = pathlib.Path(transcript_path or "")
    if not path.is_file():
        return 0
    seen = set()
    with path.open(errors="ignore") as handle:
        for line in handle:
            is_claude = '"type":"assistant"' in line or '"type": "assistant"' in line
            is_ag = '"PLANNER_RESPONSE"' in line
            if not is_claude and not is_ag:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            if record.get("type") == "assistant":
                message = record.get("message")
                identifier = (message.get("id") if isinstance(message, dict) else None) or record.get("uuid")
                if identifier:
                    seen.add(identifier)
            elif record.get("type") == "PLANNER_RESPONSE":
                step_index = record.get("step_index")
                if step_index is not None:
                    seen.add(f"ag_{step_index}")
    return len(seen)


def is_subagent_transcript(transcript):
    normalized = transcript.replace(os.sep, "/")
    return "/subagents/" in normalized or os.environ.get("T3_IS_SUBAGENT") == "1"


def main():
    emit = parse_emit(sys.argv[1:])
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return allow_empty(emit)
    if not isinstance(event, dict):
        return allow_empty(emit)
    transcript = transcript_path_of(event)
    if not is_subagent_transcript(transcript):
        return allow_empty(emit)
    turns = assistant_turns(transcript)
    if turns not in WARN_AT:
        return allow_empty(emit)
    note = (
        f"Subagent turn {turns} of 80: do not start new files or extra exploration. "
        "Finish the current hunk, run the check in your brief, and write your report now so maxTurns does not cut you off."
    )
    if emit == "antigravity":
        print(json.dumps({"decision": "allow", "reason": note}))
        return 0
    json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": note}}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
