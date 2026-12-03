import json
import sys


TOOL_CALL_WRAPPERS = {"mcp_t3-code_tool_call", "mcp__t3-code__tool_call"}


def parse_emit(argv, default="claude"):
    if "--emit" in argv:
        index = argv.index("--emit")
        if index + 1 < len(argv):
            return argv[index + 1]
    return default


def parse_json_dict(value):
    if isinstance(value, dict):
        return value, False
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return None, False
        if isinstance(parsed, dict):
            return parsed, True
    return None, False


def decode_ag_value(value):
    if isinstance(value, str) and value[:1] in ('"', "{", "["):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def decode_ag_args(args):
    if not isinstance(args, dict):
        return {}
    return {key: decode_ag_value(value) for key, value in args.items()}


def extract_call(payload):
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    raw_name = str(payload.get("tool_name") or payload.get("toolName") or tool_call.get("name") or "")
    raw_input = payload.get("tool_input") or payload.get("toolInput") or tool_call.get("args") or {}
    if not isinstance(raw_input, dict):
        return raw_name, {}, {}, None, False
    if raw_name in TOOL_CALL_WRAPPERS:
        inner_name = str(raw_input.get("name") or "")
        inner_args, was_json = parse_json_dict(raw_input.get("arguments"))
        if inner_name and inner_args is not None:
            prefix = "mcp__t3-code__" if raw_name.startswith("mcp__") else "mcp_t3-code_"
            return prefix + inner_name, inner_args, raw_input, "arguments", was_json
    if raw_name == "call_mcp_tool":
        server = str(raw_input.get("ServerName") or raw_input.get("serverName") or "")
        inner_tool = str(raw_input.get("ToolName") or raw_input.get("toolName") or "")
        args_key = "Arguments" if "Arguments" in raw_input else "arguments"
        inner_args, was_json = parse_json_dict(raw_input.get(args_key))
        if server and inner_tool and inner_args is not None:
            return f"mcp_{server}_{inner_tool}", inner_args, raw_input, args_key, was_json
    return raw_name, raw_input, raw_input, None, False


def rewrap_input(updated_inner, outer_input, wrapper_key, wrapper_was_json):
    if wrapper_key is None:
        return updated_inner
    wrapped = json.dumps(updated_inner) if wrapper_was_json else updated_inner
    return {**outer_input, wrapper_key: wrapped}


def transcript_path_of(payload):
    return str(payload.get("transcript_path") or payload.get("transcriptPath") or "")


def tool_use_id_of(payload):
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    return payload.get("tool_use_id") or tool_call.get("id")


def deny(message, emit):
    if emit == "antigravity":
        print(json.dumps({"decision": "deny", "reason": message}))
        return 0
    print(message, file=sys.stderr)
    return 2


def allow_empty(emit):
    if emit == "antigravity":
        print(json.dumps({"decision": "allow"}))
    return 0
