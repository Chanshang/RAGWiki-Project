from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import re
import sqlite3
import struct
from typing import Iterable

from .config import Settings
from .database import connect, transaction
from .embeddings import EmbeddingProvider
from .errors import RAGWikiError


class IndexUnavailable(RAGWikiError):
    def __init__(self, message: str = "Search index is unavailable.") -> None:
        super().__init__("index_unavailable", message)


@dataclass(frozen=True)
class SearchResult:
    document_id: str
    title: str
    version: int
    chunk_id: str
    heading_path: str
    snippet: str
    score: float
    citation: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def _fts_query(question: str) -> str:
    terms = re.findall(r"[\w\u4e00-\u9fff]+", question, flags=re.UNICODE)
    if not terms:
        raise IndexUnavailable("Question has no searchable terms.")
    return " OR ".join(f'"{term.replace(chr(34), "")}"' for term in terms[:20])


def _unpack_vector(blob: bytes, dimension: int) -> list[float]:
    if len(blob) != dimension * 4:
        raise IndexUnavailable("Stored vector has an invalid size.")
    return list(struct.unpack(f"<{dimension}f", blob))


def _cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        return 0.0
    left_length = math.sqrt(sum(value * value for value in left))
    right_length = math.sqrt(sum(value * value for value in right))
    if not left_length or not right_length:
        return 0.0
    return sum(a * b for a, b in zip(left, right)) / (left_length * right_length)


class RetrievalService:
    def __init__(self, settings: Settings, provider: EmbeddingProvider | None = None) -> None:
        self.settings = settings
        self.provider = provider

    def index_document(self, document_id: str, version: int) -> int:
        if not self.provider:
            return 0
        with connect(self.settings.database_path) as connection:
            rows = connection.execute("SELECT id, content FROM chunks WHERE document_id = ? AND version = ? ORDER BY position", (document_id, version)).fetchall()
        return self._store_vectors(rows)

    def rebuild(self) -> int:
        if not self.provider:
            return 0
        with connect(self.settings.database_path) as connection:
            rows = connection.execute("""SELECT chunks.id, chunks.content FROM chunks
                JOIN documents ON documents.id = chunks.document_id
                WHERE documents.status = 'active' AND documents.current_version = chunks.version
                ORDER BY chunks.document_id, chunks.position""").fetchall()
        return self._store_vectors(rows)

    def _store_vectors(self, rows: Iterable[sqlite3.Row]) -> int:
        rows = list(rows)
        if not rows:
            return 0
        vectors = self.provider.embed([row["content"] for row in rows])  # type: ignore[union-attr]
        if len(vectors) != len(rows) or not vectors:
            raise IndexUnavailable("Embedding provider returned an unexpected vector count.")
        dimensions = {len(vector) for vector in vectors}
        if len(dimensions) != 1 or 0 in dimensions:
            raise IndexUnavailable("Embedding provider returned invalid vector dimensions.")
        dimension = dimensions.pop()
        with transaction(self.settings.database_path) as connection:
            for row, vector in zip(rows, vectors):
                blob = struct.pack(f"<{dimension}f", *vector)
                connection.execute("""INSERT INTO chunk_vectors(chunk_id, provider, model, dimension, vector_blob)
                    VALUES(?, ?, ?, ?, ?) ON CONFLICT(chunk_id, provider, model)
                    DO UPDATE SET dimension = excluded.dimension, vector_blob = excluded.vector_blob""", (row["id"], self.provider.provider_name, self.provider.model_name, dimension, blob))  # type: ignore[union-attr]
        return len(rows)

    def search(self, question: str, top_k: int = 5) -> tuple[str, list[SearchResult]]:
        if not question.strip():
            raise IndexUnavailable("Question must not be empty.")
        top_k = max(1, min(top_k, 20))
        bm25 = self._bm25(question, self.settings.retrieval_candidate_limit)
        vector = self._vector(question, self.settings.retrieval_candidate_limit) if self.provider else []
        if vector:
            ranked = self._rrf(bm25, vector)
            mode = "hybrid"
        else:
            ranked, mode = bm25, "bm25"
        return mode, [self._result(item, score) for item, score in ranked[:top_k]]

    def _bm25(self, question: str, limit: int) -> list[tuple[sqlite3.Row, float]]:
        try:
            with connect(self.settings.database_path) as connection:
                rows = connection.execute("""SELECT chunks.id, chunks.document_id, chunks.version, chunks.heading_path, chunks.content,
                    documents.title, bm25(chunks_fts) AS rank
                    FROM chunks_fts JOIN chunks ON chunks.id = chunks_fts.chunk_id
                    JOIN documents ON documents.id = chunks.document_id
                    WHERE chunks_fts MATCH ? AND documents.status = 'active' AND documents.current_version = chunks.version
                    ORDER BY rank LIMIT ?""", (_fts_query(question), limit)).fetchall()
        except sqlite3.OperationalError as exc:
            raise IndexUnavailable() from exc
        return [(row, -float(row["rank"])) for row in rows]

    def _vector(self, question: str, limit: int) -> list[tuple[sqlite3.Row, float]]:
        query_vector = self.provider.embed([question])[0]  # type: ignore[union-attr]
        with connect(self.settings.database_path) as connection:
            rows = connection.execute("""SELECT chunks.id, chunks.document_id, chunks.version, chunks.heading_path, chunks.content,
                documents.title, chunk_vectors.dimension, chunk_vectors.vector_blob
                FROM chunk_vectors JOIN chunks ON chunks.id = chunk_vectors.chunk_id
                JOIN documents ON documents.id = chunks.document_id
                WHERE documents.status = 'active' AND documents.current_version = chunks.version
                    AND chunk_vectors.provider = ? AND chunk_vectors.model = ?""", (self.provider.provider_name, self.provider.model_name)).fetchall()  # type: ignore[union-attr]
        scored = [(row, _cosine(query_vector, _unpack_vector(row["vector_blob"], row["dimension"]))) for row in rows]
        return sorted(scored, key=lambda item: item[1], reverse=True)[:limit]

    @staticmethod
    def _rrf(*rankings: list[tuple[sqlite3.Row, float]], constant: int = 60) -> list[tuple[sqlite3.Row, float]]:
        merged: dict[str, tuple[sqlite3.Row, float]] = {}
        for ranking in rankings:
            for rank, (row, _score) in enumerate(ranking, start=1):
                previous = merged.get(row["id"])
                score = (previous[1] if previous else 0.0) + 1.0 / (constant + rank)
                merged[row["id"]] = (row, score)
        return sorted(merged.values(), key=lambda item: item[1], reverse=True)

    @staticmethod
    def _result(row: sqlite3.Row, score: float) -> SearchResult:
        snippet = " ".join(row["content"].split())[:300]
        citation = f"[{row['title']} · v{row['version']} · {row['id'][:8]}]"
        return SearchResult(row["document_id"], row["title"], row["version"], row["id"], row["heading_path"], snippet, round(score, 6), citation)
