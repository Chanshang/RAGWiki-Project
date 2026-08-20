from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from .audit import record_event
from .chunking import chunk_text, normalize_text
from .config import Settings
from .database import connect, initialize, transaction
from .errors import DocumentEncodingInvalid, DocumentNotFound, DocumentTooLarge, DocumentTypeUnsupported


@dataclass(frozen=True)
class IngestResult:
    document_id: str
    version: int
    status: str
    chunk_count: int
    created: bool


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _media_type(source: str) -> str:
    suffix = Path(source).suffix.lower()
    if suffix == ".md":
        return "text/markdown"
    if suffix == ".txt":
        return "text/plain"
    raise DocumentTypeUnsupported(source)


class DocumentStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def initialize(self) -> None:
        initialize(self.settings.database_path)

    def ingest_file(self, path: Path, tags: tuple[str, ...] = (), request_id: str | None = None, source: str | None = None) -> IngestResult:
        if not path.is_file():
            raise FileNotFoundError(path)
        if path.stat().st_size > self.settings.max_document_bytes:
            raise DocumentTooLarge(source or path.name, self.settings.max_document_bytes)
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentEncodingInvalid(source or path.name) from exc
        return self.ingest_text(content, source=source or path.name, title=path.stem, tags=tags, request_id=request_id)

    def ingest_text(self, content: str, *, source: str, title: str | None = None, tags: tuple[str, ...] = (), request_id: str | None = None) -> IngestResult:
        media_type = _media_type(source)
        normalized = normalize_text(content)
        if len(normalized.encode("utf-8")) > self.settings.max_document_bytes:
            raise DocumentTooLarge(source, self.settings.max_document_bytes)
        content_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        request_id = request_id or str(uuid4())
        timestamp = _now()
        display_title = (title or Path(source).stem).strip() or "Untitled document"
        drafts = chunk_text(normalized, media_type, self.settings.chunk_size, self.settings.chunk_overlap)
        self.initialize()

        with transaction(self.settings.database_path) as connection:
            existing = connection.execute("SELECT * FROM documents WHERE source = ?", (source,)).fetchone()
            if existing:
                version_row = connection.execute(
                    "SELECT version FROM document_versions WHERE document_id = ? AND content_hash = ?",
                    (existing["id"], content_hash),
                ).fetchone()
                if version_row:
                    if existing["status"] == "deleted":
                        connection.execute("UPDATE documents SET status = 'active', updated_at = ? WHERE id = ?", (timestamp, existing["id"]))
                        self._activate_version_fts(connection, existing["id"], version_row["version"], display_title)
                    record_event(connection, request_id=request_id, event_type="document.ingest", resource_id=existing["id"], outcome="idempotent", details={"source": source, "version": version_row["version"]}, created_at=timestamp)
                    return IngestResult(existing["id"], version_row["version"], "active", len(drafts), False)
                document_id, version, created = existing["id"], existing["current_version"] + 1, False
                connection.execute("DELETE FROM chunks_fts WHERE document_id = ?", (document_id,))
                connection.execute("UPDATE documents SET title = ?, tags_json = ?, current_version = ?, status = 'active', updated_at = ? WHERE id = ?", (display_title, json.dumps(sorted(set(tags))), version, timestamp, document_id))
            else:
                document_id, version, created = str(uuid4()), 1, True
                connection.execute("INSERT INTO documents(id, title, source, tags_json, current_version, status, created_at, updated_at) VALUES(?, ?, ?, ?, ?, 'active', ?, ?)", (document_id, display_title, source, json.dumps(sorted(set(tags))), version, timestamp, timestamp))
            connection.execute("INSERT INTO document_versions(document_id, version, content_hash, content, media_type, created_at) VALUES(?, ?, ?, ?, ?, ?)", (document_id, version, content_hash, normalized, media_type, timestamp))
            for position, draft in enumerate(drafts):
                chunk_id = str(uuid4())
                chunk_hash = hashlib.sha256(draft.content.encode("utf-8")).hexdigest()
                connection.execute("INSERT INTO chunks(id, document_id, version, position, heading_path, content, content_hash, char_count) VALUES(?, ?, ?, ?, ?, ?, ?, ?)", (chunk_id, document_id, version, position, draft.heading_path, draft.content, chunk_hash, len(draft.content)))
                connection.execute("INSERT INTO chunks_fts(chunk_id, document_id, version, title, heading_path, content) VALUES(?, ?, ?, ?, ?, ?)", (chunk_id, document_id, version, display_title, draft.heading_path, draft.content))
            record_event(connection, request_id=request_id, event_type="document.ingest", resource_id=document_id, outcome="created" if created else "version_created", details={"source": source, "version": version, "chunk_count": len(drafts)}, created_at=timestamp)
        return IngestResult(document_id, version, "active", len(drafts), created)

    def _activate_version_fts(self, connection, document_id: str, version: int, title: str) -> None:
        for chunk in connection.execute("SELECT id, heading_path, content FROM chunks WHERE document_id = ? AND version = ? ORDER BY position", (document_id, version)):
            connection.execute("INSERT INTO chunks_fts(chunk_id, document_id, version, title, heading_path, content) VALUES(?, ?, ?, ?, ?, ?)", (chunk["id"], document_id, version, title, chunk["heading_path"], chunk["content"]))

    def ingest_directory(self, root: Path, tags: tuple[str, ...] = ()) -> list[IngestResult]:
        root = root.resolve()
        if not root.is_dir():
            raise NotADirectoryError(root)
        results: list[IngestResult] = []
        for path in sorted(candidate for candidate in root.rglob("*") if candidate.is_file() and candidate.suffix.lower() in {".md", ".txt"}):
            results.append(self.ingest_file(path, tags, source=path.relative_to(root).as_posix()))
        return results

    def list_documents(self, *, limit: int = 50, offset: int = 0, include_deleted: bool = False) -> list[dict[str, object]]:
        self.initialize()
        where = "" if include_deleted else "WHERE status = 'active'"
        with connect(self.settings.database_path) as connection:
            rows = connection.execute(f"SELECT * FROM documents {where} ORDER BY updated_at DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
        return [self._document_metadata(row) for row in rows]

    def get_document(self, document_id: str, *, include_deleted: bool = False) -> dict[str, object]:
        self.initialize()
        with connect(self.settings.database_path) as connection:
            row = connection.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
            if not row or (row["status"] == "deleted" and not include_deleted):
                raise DocumentNotFound(document_id)
            version = connection.execute("SELECT * FROM document_versions WHERE document_id = ? AND version = ?", (document_id, row["current_version"])).fetchone()
        payload = self._document_metadata(row)
        payload.update({"content": version["content"], "media_type": version["media_type"]})
        return payload

    def list_versions(self, document_id: str) -> list[dict[str, object]]:
        self.get_document(document_id, include_deleted=True)
        with connect(self.settings.database_path) as connection:
            rows = connection.execute("SELECT version, content_hash, media_type, created_at FROM document_versions WHERE document_id = ? ORDER BY version DESC", (document_id,)).fetchall()
        return [dict(row) for row in rows]

    def delete_document(self, document_id: str, request_id: str | None = None) -> None:
        request_id, timestamp = request_id or str(uuid4()), _now()
        self.initialize()
        with transaction(self.settings.database_path) as connection:
            row = connection.execute("SELECT status FROM documents WHERE id = ?", (document_id,)).fetchone()
            if not row:
                raise DocumentNotFound(document_id)
            connection.execute("UPDATE documents SET status = 'deleted', updated_at = ? WHERE id = ?", (timestamp, document_id))
            connection.execute("DELETE FROM chunks_fts WHERE document_id = ?", (document_id,))
            record_event(connection, request_id=request_id, event_type="document.delete", resource_id=document_id, outcome="deleted", details={}, created_at=timestamp)

    @staticmethod
    def _document_metadata(row) -> dict[str, object]:
        payload = dict(row)
        payload["tags"] = json.loads(payload.pop("tags_json"))
        return payload
