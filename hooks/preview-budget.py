#!/usr/bin/env python3
import json
import pathlib
import sys

from hook_payload import allow_empty, decode_ag_args, extract_call, parse_emit, tool_use_id_of, transcript_path_of

PREVIEW_PREFIXES = ("mcp__t3-code__preview_", "mcp_t3-code_preview_")
WARN_EVERY = 15
SAME_BATCH = 4


def is_preview_name(name):
    return name.startswith(PREVIEW_PREFIXES)


def preview_call_count(transcript_path, exclude_id):
    path = pathlib.Path(transcript_path or "")
    if not path.is_file():
        return 0
    seen = set()
    with path.open(errors="ignore") as handle:
        for line in handle:
            if "preview_" not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            message = record.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                name, _, _, _, _ = extract_call({"tool_name": block.get("name"), "tool_input": block.get("input") or {}})
                if is_preview_name(name):
                    seen.add(block.get("id"))
            if record.get("type") == "PLANNER_RESPONSE":
                step_index = record.get("step_index")
                for idx, call in enumerate(record.get("tool_calls") or []):
                    if not isinstance(call, dict):
                        continue
                    name, _, _, _, _ = extract_call({"tool_name": call.get("name"), "tool_input": decode_ag_args(call.get("args"))})
                    if is_preview_name(name):
                        seen.add(call.get("id") or f"ag_{step_index}_{idx}")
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
    tool_name, _, _, _, _ = extract_call(event)
    if tool_name and not is_preview_name(tool_name):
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
