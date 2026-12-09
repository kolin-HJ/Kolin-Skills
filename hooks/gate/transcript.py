def is_user_prompt(record):
    if record.get("type") != "user" or record.get("promptSource") == "system":
        return False
    if any(record.get(key) for key in ("isMeta", "isSidechain", "isCompactSummary", "origin")):
        return False
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return True
    return isinstance(content, list) and not any(
        isinstance(block, dict) and block.get("type") == "tool_result" for block in content
    )
