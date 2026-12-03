import dataclasses
import json
import pathlib
import sys


TOOL_CALL_WRAPPERS = {"mcp_t3-code_tool_call", "mcp__t3-code__tool_call"}
MAX_UNWRAP_DEPTH = 4


@dataclasses.dataclass
class WrapLayer:
    outer: dict
    key: str
    encode: object


@dataclasses.dataclass
class HookCall:
    name: str
    args: dict
    outer: dict
    layers: list

    def rewrap(self, updated):
        value = updated
        for layer in reversed(self.layers):
            value = {**layer.outer, layer.key: layer.encode(value)}
        return value


def parse_emit(argv, default="claude"):
    if "--emit" in argv:
        index = argv.index("--emit")
        if index + 1 < len(argv):
            return argv[index + 1]
    return default


def parse_json_dict(value):
    if isinstance(value, dict):
        return value, lambda item: item
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return None, None
        if isinstance(parsed, dict):
            return parsed, json.dumps
    return None, None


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


def unwrap_once(name, args):
    if name in TOOL_CALL_WRAPPERS:
        inner_name = str(args.get("name") or "")
        inner_args, encode = parse_json_dict(args.get("arguments"))
        if inner_name and inner_args is not None:
            prefix = "mcp__t3-code__" if name.startswith("mcp__") else "mcp_t3-code_"
            return prefix + inner_name, inner_args, WrapLayer(args, "arguments", encode)
    if name == "call_mcp_tool":
        server = str(args.get("ServerName") or args.get("serverName") or "")
        inner_tool = str(args.get("ToolName") or args.get("toolName") or "")
        args_key = "Arguments" if "Arguments" in args else "arguments"
        inner_args, encode = parse_json_dict(args.get(args_key))
        if server and inner_tool and inner_args is not None:
            return f"mcp_{server}_{inner_tool}", inner_args, WrapLayer(args, args_key, encode)
    return None


def extract_call(payload):
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    name = str(payload.get("tool_name") or payload.get("toolName") or tool_call.get("name") or "")
    raw_input = payload.get("tool_input") or payload.get("toolInput") or tool_call.get("args") or {}
    if not isinstance(raw_input, dict):
        return HookCall(name, {}, {}, [])
    args, layers = raw_input, []
    for _ in range(MAX_UNWRAP_DEPTH):
        unwrapped = unwrap_once(name, args)
        if unwrapped is None:
            break
        name, args, layer = unwrapped
        layers.append(layer)
    return HookCall(name, args, raw_input, layers)


def transcript_path_of(payload):
    return str(payload.get("transcript_path") or payload.get("transcriptPath") or "")


def tool_use_id_of(payload):
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    return payload.get("tool_use_id") or tool_call.get("id")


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


def transcript_events(path_raw):
    path = pathlib.Path(path_raw or "")
    if not path.is_file():
        return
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
                yield "user_prompt", None
                continue
            message = record.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                raw_input = block.get("input") if isinstance(block.get("input"), dict) else {}
                call = extract_call({"tool_name": str(block.get("name") or ""), "tool_input": raw_input})
                yield "call", (block.get("id"), call.name, call.args)
            if record.get("type") == "PLANNER_RESPONSE":
                step_index = record.get("step_index")
                for idx, item in enumerate(record.get("tool_calls") or []):
                    if not isinstance(item, dict):
                        continue
                    call = extract_call({"tool_name": str(item.get("name") or ""), "tool_input": decode_ag_args(item.get("args"))})
                    yield "call", (item.get("id") or f"ag_{step_index}_{idx}", call.name, call.args)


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


def post_empty(emit):
    if emit == "antigravity":
        print("{}")
    return 0
