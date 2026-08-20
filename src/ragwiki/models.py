from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class KnowledgeAsset:
    """A source document represented without storing its full body in the manifest."""

    asset_id: str
    source: str
    title: str
    tags: tuple[str, ...]
    content_hash: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SemanticEntity:
    name: str
    allowed_tables: tuple[str, ...]
    dimensions: tuple[str, ...]
    metrics: tuple[str, ...]


@dataclass(frozen=True)
class AuditEvent:
    request_id: str
    decision: str
    reason: str | None = None
    created_at: str = ""

    def as_dict(self) -> dict[str, str | None]:
        timestamp = self.created_at or datetime.now(timezone.utc).isoformat()
        return {
            "request_id": self.request_id,
            "decision": self.decision,
            "reason": self.reason,
            "created_at": timestamp,
        }
