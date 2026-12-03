#!/usr/bin/env python3
import json
import sys

from hook_payload import allow_empty, extract_call, parse_emit, tool_use_id_of, transcript_events, transcript_path_of

PREVIEW_PREFIXES = ("mcp__t3-code__preview_", "mcp_t3-code_preview_")
WARN_EVERY = 15
SAME_BATCH = 4


def is_preview_name(name):
    return name.startswith(PREVIEW_PREFIXES)


def preview_call_count(transcript_path, exclude_id):
    seen = {
        call_id
        for kind, data in transcript_events(transcript_path)
        if kind == "call"
        for call_id, name, _ in (data,)
        if is_preview_name(name)
    }
    seen.discard(exclude_id)
    return len(seen)


def main():
    emit = parse_emit(sys.argv[1:])
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return allow_empty(emit)
    if not isinstance(event, dict):
        return allow_empty(emit)
    call = extract_call(event)
    if call.name and not is_preview_name(call.name):
        return allow_empty(emit)
    prior = preview_call_count(transcript_path_of(event), tool_use_id_of(event))
    if prior < WARN_EVERY or prior % WARN_EVERY >= SAME_BATCH:
        return allow_empty(emit)
    warning = (
        f"This thread already made {prior} preview calls. Each one re-reads the whole context. "
        "Hand the UI drive to the repo's `verifier` subagent (or its verify skill) and keep only its screenshots and verdict here."
    )
    if emit == "antigravity":
        print(json.dumps({"decision": "allow", "reason": warning}))
        return 0
    json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": warning}}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
