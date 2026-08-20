from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


def _default_data_dir() -> Path:
    value = os.environ.get("RAGWIKI_DATA_DIR")
    return Path(value).expanduser() if value else Path(".ragwiki")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    max_document_bytes: int = 5 * 1024 * 1024
    chunk_size: int = 1200
    chunk_overlap: int = 150
    embedding_provider: str = "none"
    embedding_model: str = ""
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    retrieval_candidate_limit: int = 30
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    context_char_budget: int = 6000
    api_key: str = ""

    @property
    def database_path(self) -> Path:
        return self.data_dir / "ragwiki.db"

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = _default_data_dir()
        return cls(
            data_dir=data_dir,
            max_document_bytes=int(os.environ.get("RAGWIKI_MAX_DOCUMENT_BYTES", 5 * 1024 * 1024)),
            chunk_size=int(os.environ.get("RAGWIKI_CHUNK_SIZE", 1200)),
            chunk_overlap=int(os.environ.get("RAGWIKI_CHUNK_OVERLAP", 150)),
            embedding_provider=os.environ.get("RAGWIKI_EMBEDDING_PROVIDER", "none"),
            embedding_model=os.environ.get("RAGWIKI_EMBEDDING_MODEL", ""),
            embedding_base_url=os.environ.get("RAGWIKI_EMBEDDING_BASE_URL", ""),
            embedding_api_key=os.environ.get("RAGWIKI_EMBEDDING_API_KEY", ""),
            retrieval_candidate_limit=int(os.environ.get("RAGWIKI_RETRIEVAL_CANDIDATE_LIMIT", 30)),
            llm_base_url=os.environ.get("RAGWIKI_LLM_BASE_URL", ""),
            llm_model=os.environ.get("RAGWIKI_LLM_MODEL", ""),
            llm_api_key=os.environ.get("RAGWIKI_LLM_API_KEY", ""),
            context_char_budget=int(os.environ.get("RAGWIKI_CONTEXT_CHAR_BUDGET", 6000)),
            api_key=os.environ.get("RAGWIKI_API_KEY", ""),
        )
