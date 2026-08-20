from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class RAGWikiError(Exception):
    code: str
    message: str
    hint: str | None = None
    details: dict[str, Any] | None = None

    def as_dict(self, request_id: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.hint:
            payload["hint"] = self.hint
        if request_id:
            payload["request_id"] = request_id
        if self.details:
            payload["details"] = self.details
        return payload


class DocumentTypeUnsupported(RAGWikiError):
    def __init__(self, source: str) -> None:
        super().__init__("document_type_unsupported", "Only .md and .txt documents are supported.", details={"source": source})


class DocumentTooLarge(RAGWikiError):
    def __init__(self, source: str, limit: int) -> None:
        super().__init__("document_too_large", "Document exceeds the configured size limit.", details={"source": source, "limit_bytes": limit})


class DocumentEncodingInvalid(RAGWikiError):
    def __init__(self, source: str) -> None:
        super().__init__("document_encoding_invalid", "Document must be valid UTF-8 text.", details={"source": source})


class DocumentNotFound(RAGWikiError):
    def __init__(self, document_id: str) -> None:
        super().__init__("document_not_found", "Document does not exist.", details={"document_id": document_id})
