from __future__ import annotations

import json
from uuid import uuid4


def record_event(connection, *, request_id: str, event_type: str, resource_id: str | None, outcome: str, details: dict[str, object], created_at: str) -> None:
    connection.execute(
        """INSERT INTO audit_events(id, request_id, event_type, resource_id, outcome, details_json, created_at)
        VALUES(?, ?, ?, ?, ?, ?, ?)""",
        (str(uuid4()), request_id, event_type, resource_id, outcome, json.dumps(details, sort_keys=True), created_at),
    )
