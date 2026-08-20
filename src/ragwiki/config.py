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
        )
