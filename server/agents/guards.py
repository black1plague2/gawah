"""Authorize Live tools against the current server-owned draft."""
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

TOOL_NAMES = frozenset({"propose_record", "confirm", "save_record", "log_downtime", "check_dial", "shift_status"})
FIELDS = ("batch_no", "machine", "temperature_c", "rejects")
DOWNTIME_FIELDS = ("machine", "minutes", "reason_code")


def save_error(state) -> dict | None:
    """Return a refusal, or None when this exact draft can be saved."""
    draft_id = state.get("draft_id")
    if draft_id and draft_id in state.get("saved_draft_ids", []):
        return {"error": "already_saved", "message": "This draft has already been saved."}
    draft = state.get("draft") or {}
    fields = draft.get("fields") or {}
    kind = state.get("draft_kind")
    # A register draft is complete only when the register engine says so: it checked every required field.
    missing = kind != "entry" and any(fields.get(key) is None for key in (DOWNTIME_FIELDS if kind == "downtime" else FIELDS))
    if (not draft_id or draft.get("draft_id") != draft_id or draft.get("status") != "complete" or draft.get("problems")
            or missing):
        return {"error": "incomplete_draft", "message": "Complete the draft and read it back before saving."}
    if state.get("confirmed_draft_id") != draft_id:
        return {"error": "unconfirmed_draft", "message": "Wait for haan for the current read-back."}
    return None


def before_tool_callback(tool: BaseTool, args: dict, tool_context: ToolContext) -> dict | None:
    """ADK skips the function when this callback returns a result dictionary."""
    if tool.name not in TOOL_NAMES:
        return {"error": "unknown_tool", "message": "This tool is not available in the Live conversation."}
    if tool_context.state.get("live_session_token") and tool.name in {"confirm", "save_record"}:
        action = "confirmation" if tool.name == "confirm" else "save"
        return {"error": "untrusted_" + action, "message": "Wait for the worker's answer."}
    if tool.name == "save_record":
        return save_error(tool_context.state)
    return None
