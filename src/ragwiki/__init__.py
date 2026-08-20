"""Local-first, generic Wiki and RAG building blocks."""

from .api_contract import QueryRequest, QueryResponse
from .config import Settings
from .documents import DocumentStore, IngestResult
from .indexer import build_manifest
from .sql_guard import DEFAULT_QUERY_POLICY, QueryPolicy, SqlPolicyError, validate_readonly_sql

__all__ = [
    "QueryPolicy",
    "QueryRequest",
    "QueryResponse",
    "Settings",
    "DocumentStore",
    "DEFAULT_QUERY_POLICY",
    "IngestResult",
    "SqlPolicyError",
    "build_manifest",
    "validate_readonly_sql",
]
