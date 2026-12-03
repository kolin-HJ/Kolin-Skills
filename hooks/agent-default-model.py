import json
import os
import pathlib
import re
import sys

from hook_payload import allow_empty, decode_ag_args, deny, extract_call, parse_emit, rewrap_input, tool_use_id_of, transcript_path_of

SEAT_FLOORS = {"senior-reviewer": "opus"}
MEETS_FLOOR = {"opus": ("opus", "fable", "mythos")}
SEAT_CEILINGS = {"poteto-agent": "sonnet"}
ABOVE_CEILING = {"sonnet": ("opus", "fable", "mythos")}
DELEGATE_TOOLS = {"mcp__t3-code__delegate_task", "mcp_t3-code_delegate_task"}
DELEGATE_SONNET_ROLES = {"implementation", "research", "test"}
DELEGATE_SONNET_MODEL = "claude-sonnet-5-5"
DELEGATE_OPUS_MODEL = "claude-opus-5-5"
CLAUDE_BELOW_OPUS = ("sonnet", "haiku")
ANTIGRAVITY_SUBAGENT_TOOL = "invoke_subagent"
ANTIGRAVITY_LOW_MODELS = {"flash", "flash_lite"}
MODEL_REASON = re.compile(r"^Model reason:[ \t]*\S", re.M | re.I)
BUILT_IN_DEFAULTS = {"Explore": "sonnet"}
PINNED = re.compile(r"^model:[ \t]*(\S+)", re.M)
INTERROGATE_DESC = re.compile(
    r"(?:^|\b)interrogate\s*[:\-]"
    r"|\binterrogate\b[^\n]*\b(?:lens|review|audit|pass|diff|correctness|security|operations)\b"
    r"|\b(?:lens|review|audit|pass)\b[^\n]*\binterrogate\b",
    re.I,
)
INTERROGATE_PROMPT = re.compile(
    r"(?:^|\s)/interrogate\b"
    r"|\binterrogate\b[^.\n]{0,60}\b(?:lens|correctness|security|operations|adversarial)\b",
    re.I,
)
REVIEW_WARN_AFTER = 4
REVIEW_BLOCK_AFTER = 8


def definition(agent, cwd):
    folders = []
    directory = cwd
    while True:
        folders.append(os.path.join(directory, ".claude", "agents"))
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
    for home in dict.fromkeys([os.environ.get("CLAUDE_CONFIG_DIR"), os.path.expanduser("~/.claude")]):
        if home:
            folders.append(os.path.join(home, "agents"))
    for folder in folders:
        path = os.path.join(folder, agent + ".md")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                return handle.read()
    return None


def pinned_model(text):
    header = text.split("---", 2)[1] if text.startswith("---") else ""
    match = PINNED.search(header)
    return match.group(1) if match else None


def chosen_model(agent, cwd):
    text = definition(agent, cwd)
    if text is None and agent in BUILT_IN_DEFAULTS:
        return BUILT_IN_DEFAULTS[agent], f"{agent} ignores CLAUDE_CODE_SUBAGENT_MODEL, so it runs on {BUILT_IN_DEFAULTS[agent]} unless the call passes a model"
    seat = SEAT_FLOORS.get(agent)
    pinned = pinned_model(text) if seat and text else None
    if pinned and not any(tier in pinned.lower() for tier in MEETS_FLOOR[seat]):
        return seat, f"{agent} runs on {seat}; this repo's copy pins a lower model"
    return None, None


def is_interrogate_call(tool_input):
    desc = str(tool_input.get("description") or tool_input.get("title") or tool_input.get("Role") or "")
    prompt = str(tool_input.get("prompt") or tool_input.get("task") or tool_input.get("Prompt") or "")[:300]
    return bool(INTERROGATE_DESC.search(desc) or INTERROGATE_PROMPT.search(prompt))


def is_review_seat(agent, tool_input, tool_name=""):
    if tool_name in DELEGATE_TOOLS:
        role = str(tool_input.get("role") or "").lower()
        return role == "review" or is_interrogate_call(tool_input)
    if tool_name == ANTIGRAVITY_SUBAGENT_TOOL:
        role = str(tool_input.get("Role") or "").lower()
        return "review" in role or is_interrogate_call(tool_input)
    return agent in ("senior-reviewer", "judge") or agent.endswith("-reviewer") or is_interrogate_call(tool_input)


def is_user_prompt(record):
    if record.get("type") == "USER_INPUT" and record.get("source") == "USER_EXPLICIT":
        return True
    if record.get("type") != "user" or record.get("promptSource") == "system":
        return False
    if any(record.get(key) for key in ("isMeta", "isSidechain", "isCompactSummary", "origin")):
        return False
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return True
    return isinstance(content, list) and not any(isinstance(block, dict) and block.get("type") == "tool_result" for block in content)


def transcript_tool_calls(record):
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        raw_name = str(block.get("name") or "")
        raw_input = block.get("input") if isinstance(block.get("input"), dict) else {}
        name, inp, _, _, _ = extract_call({"tool_name": raw_name, "tool_input": raw_input})
        yield block.get("id"), name, inp
    if record.get("type") == "PLANNER_RESPONSE":
        step_index = record.get("step_index")
        for idx, call in enumerate(record.get("tool_calls") or []):
            if not isinstance(call, dict):
                continue
            raw_name = str(call.get("name") or "")
            raw_input = decode_ag_args(call.get("args"))
            name, inp, _, _, _ = extract_call({"tool_name": raw_name, "tool_input": raw_input})
            yield call.get("id") or f"ag_{step_index}_{idx}", name, inp


def reviews_since_user_spoke(transcript_path, exclude_id=None):
    if not transcript_path:
        return 0
    path = pathlib.Path(transcript_path)
    if not path.is_file():
        return 0
    seen = set()
    count = 0
    with path.open(errors="ignore") as handle:
        for line in handle:
            spoke = ('"type":"user"' in line and '"toolUseResult"' not in line) or '"USER_INPUT"' in line
            if not spoke and '"tool_use"' not in line and '"tool_calls"' not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            if is_user_prompt(record):
                count = 0
                continue
            for call_id, name, inp in transcript_tool_calls(record):
                if name not in ("Agent", "Task", ANTIGRAVITY_SUBAGENT_TOOL) and name not in DELEGATE_TOOLS:
                    continue
                if call_id:
                    if call_id == exclude_id or call_id in seen:
                        continue
                    seen.add(call_id)
                agent = str(inp.get("subagent_type") or "")
                if is_review_seat(agent, inp, name):
                    count += 1
    return count


def sonnet_equivalent(asked):
    return DELEGATE_SONNET_MODEL if asked.startswith("claude-") else "sonnet"


def is_claude_target(asked, provider):
    return asked.startswith("claude-") or asked in CLAUDE_BELOW_OPUS or "claude" in provider


def opus_equivalent(asked, provider):
    return DELEGATE_OPUS_MODEL if asked.startswith("claude-") or "claude" in provider else "opus"


def main():
    emit = parse_emit(sys.argv[1:])
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return allow_empty(emit)
    if not isinstance(event, dict):
        return allow_empty(emit)
    tool_name, tool_input, outer_input, wrapper_key, wrapper_was_json = extract_call(event)
    if tool_name and tool_name not in ("Agent", "Task", ANTIGRAVITY_SUBAGENT_TOOL) and tool_name not in DELEGATE_TOOLS:
        return allow_empty(emit)
    agent = str(tool_input.get("subagent_type") or "")
    is_delegate = tool_name in DELEGATE_TOOLS
    is_ag_subagent = tool_name == ANTIGRAVITY_SUBAGENT_TOOL

    if not is_delegate and not is_ag_subagent and agent == "Plan":
        return deny(
            "Blocked: Plan starts without CLAUDE.md or AGENTS.md. "
            "Use `senior-reviewer` (Opus, read-only) for a diff or a judgment call, or `Explore` (Sonnet) for search.",
            emit,
        )

    updated = dict(tool_input)
    reasons = []
    notes = []

    if is_delegate:
        role = str(tool_input.get("role") or "").lower()
        task_text = str(tool_input.get("task") or "")
        target = tool_input.get("target") if isinstance(tool_input.get("target"), dict) else {}
        asked = str(target.get("model") or "").lower()
        provider = str(target.get("providerInstanceId") or "").lower()
        if role in DELEGATE_SONNET_ROLES and any(tier in asked for tier in ABOVE_CEILING["sonnet"]) and not MODEL_REASON.search(task_text):
            capped = sonnet_equivalent(asked)
            updated["target"] = {**target, "model": capped}
            reasons.append(f"delegate_task {role} runs on {capped} unless the task has a `Model reason:` line")
            notes.append(
                f"This {role} delegate runs on {capped}, not {asked}: the task gives no reason for the higher model. "
                "To run one unit higher, add a `Model reason: <why this unit needs it>` line to the task."
            )
        elif (role == "review" or is_interrogate_call(tool_input)) and is_claude_target(asked, provider) and any(tier in asked for tier in CLAUDE_BELOW_OPUS) and not MODEL_REASON.search(task_text):
            floored = opus_equivalent(asked, provider)
            updated["target"] = {**target, "model": floored}
            reasons.append(f"delegate_task review runs on {floored} unless the task has a `Model reason:` line")
            notes.append(
                f"This review delegate runs on {floored}, not {asked}: Claude review seats stay at Opus unless the task gives a `Model reason:` line."
            )
    elif is_ag_subagent:
        asked = str(tool_input.get("Model") or "").lower()
        prompt_text = str(tool_input.get("Prompt") or "")
        if is_review_seat("", tool_input, tool_name) and asked in ANTIGRAVITY_LOW_MODELS and not MODEL_REASON.search(prompt_text):
            updated["Model"] = "inherit"
            reasons.append("review subagent runs on inherit, not flash/flash_lite, unless the prompt has a `Model reason:` line")
            notes.append(
                f"This review subagent runs on inherit, not {asked}: add a `Model reason:` line to opt into a smaller model."
            )
    else:
        interrogate = is_interrogate_call(tool_input)
        if agent in ("", "general-purpose") and interrogate:
            updated["subagent_type"] = "senior-reviewer"
            agent = "senior-reviewer"
            if not updated.get("model"):
                updated["model"] = "opus"
            reasons.append("Interrogate must run read-only; redirected general-purpose to senior-reviewer")

        ceiling = SEAT_CEILINGS.get(agent)
        asked = str(updated.get("model") or "").lower()
        if ceiling and any(tier in asked for tier in ABOVE_CEILING[ceiling]) and not MODEL_REASON.search(str(tool_input.get("prompt") or "")):
            updated["model"] = ceiling
            reasons.append(f"{agent} runs on {ceiling} unless the brief has a `Model reason:` line")
            notes.append(
                f"This {agent} runs on {ceiling}, not {asked}: the brief gives no reason for the higher model. "
                "To run one unit higher, add a `Model reason: <why this unit needs it>` line to the brief."
            )

        if not updated.get("model"):
            model, reason = chosen_model(agent, event.get("cwd") or os.getcwd())
            if model:
                updated["model"] = model
                reasons.append(reason)

    if is_review_seat(agent, tool_input, tool_name):
        prior = reviews_since_user_spoke(transcript_path_of(event), exclude_id=tool_use_id_of(event))
        if prior >= REVIEW_BLOCK_AFTER:
            return deny(
                f"Blocked: {prior} review subagents since Kolin's last message. "
                "Stop patching, report the open findings to Kolin, and wait for a reply.",
                emit,
            )
        if prior >= REVIEW_WARN_AFTER:
            notes.append(
                f"This session spawned {prior} review subagents since Kolin's last message. "
                "If findings keep returning, stop patching, rethink the design, and tell Kolin."
            )

    if updated == tool_input and not notes:
        return allow_empty(emit)
    if emit == "antigravity":
        response = {"decision": "allow"}
        if updated != tool_input:
            final = rewrap_input(updated, outer_input, wrapper_key, wrapper_was_json)
            response["overwrite"] = {k: v for k, v in final.items() if outer_input.get(k) != v}
        if reasons or notes:
            response["reason"] = "; ".join(reasons + notes)
        print(json.dumps(response))
        return 0
    output = {"hookEventName": "PreToolUse"}
    if updated != tool_input:
        output["permissionDecision"] = "allow"
        output["permissionDecisionReason"] = "; ".join(reasons)
        output["updatedInput"] = rewrap_input(updated, outer_input, wrapper_key, wrapper_was_json)
    if notes:
        output["additionalContext"] = " ".join(notes)
    json.dump({"hookSpecificOutput": output}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
