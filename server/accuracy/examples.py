"""Per-factory few-shot examples (text only, capped and versioned) for Live instructions."""
import hashlib
import json
from typing import Any

from ..store import db

MAX_EXAMPLES = 5


def _clean_text(text: str) -> str:
    return " ".join((text or "").replace("\r", " ").replace("\n", " ").split())[:200]


def recent_examples(factory_id: str, register_id: str, limit: int = MAX_EXAMPLES) -> list[dict[str, Any]]:
    """Return up to `limit` recent confirmed voice examples (text only) for one factory and register."""
    cap = max(1, min(int(limit), MAX_EXAMPLES))
    rows = db.query(
        "SELECT id, register_id, template_version, transcript, final_values_json, created_at "
        "FROM correction_logs "
        "WHERE factory_id = ? AND register_id = ? AND discarded = 0 AND transcript != '' "
        "ORDER BY id DESC LIMIT ?",
        (factory_id, register_id, cap),
    )
    items = []
    for row in rows:
        values = json.loads(row["final_values_json"])
        if not values:
            continue
        items.append(
            {
                "id": row["id"],
                "register_id": row["register_id"],
                "template_version": int(row["template_version"]),
                "transcript": _clean_text(row["transcript"]),
                "values": values,
                "created_at": row["created_at"],
            }
        )
    return items


def examples_version(items: list[dict[str, Any]]) -> str:
    if not items:
        return "none"
    payload = [
        {"t": item["transcript"], "v": item["values"], "tv": item["template_version"]}
        for item in items
    ]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]


def instruction_block(factory_id: str, register_id: str, limit: int = MAX_EXAMPLES) -> str:
    """Render a compact, capped, versioned instruction block of recent confirmed examples."""
    items = recent_examples(factory_id, register_id, limit=limit)
    if not items:
        return ""
    ver = examples_version(items)
    lines = [f"Recent confirmed examples for this factory (examples_v={ver}):"]
    for item in items:
        pairs = ", ".join(f"{k}={v}" for k, v in item["values"].items())
        lines.append(f'- Said "{item["transcript"]}" -> {pairs}')
    return "\n".join(lines)
