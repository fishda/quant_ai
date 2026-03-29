from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

AUDIT_LOG_PATH = Path("outputs/audit_events.jsonl")


def append_audit_event(
    event_type: str,
    action: str,
    actor: str,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    reason: str = "",
    metadata: dict[str, Any] | None = None,
) -> str:
    """Append one immutable audit event as a JSON line."""
    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    event_id = str(uuid4())
    payload: dict[str, Any] = {
        "event_id": event_id,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "event_type": event_type,
        "action": action,
        "actor": actor,
        "reason": reason,
        "before_state": before_state or {},
        "after_state": after_state or {},
        "metadata": metadata or {},
    }
    with AUDIT_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return event_id


def list_audit_events(limit: int = 100) -> list[dict[str, Any]]:
    """Read latest audit events."""
    if not AUDIT_LOG_PATH.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in AUDIT_LOG_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows[-max(1, int(limit)) :]
