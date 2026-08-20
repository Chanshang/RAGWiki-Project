from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class QueryRequest:
    request_id: str
    question: str
    parameters: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.question.strip():
            raise ValueError("question must not be empty")
        try:
            UUID(self.request_id)
        except ValueError as exc:
            raise ValueError("request_id must be a UUID") from exc


@dataclass(frozen=True)
class QueryResponse:
    request_id: str
    answer: str
    citations: tuple[str, ...]
    audit_decision: str
