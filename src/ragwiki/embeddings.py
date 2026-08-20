from __future__ import annotations

from collections.abc import Sequence
import json
import urllib.error
import urllib.request
from typing import Protocol

from .config import Settings
from .errors import RAGWikiError


class EmbeddingProviderUnavailable(RAGWikiError):
    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__("embedding_provider_unavailable", message, hint=hint)


class EmbeddingProvider(Protocol):
    provider_name: str
    model_name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class OpenAICompatibleEmbeddingProvider:
    provider_name = "openai-compatible"

    def __init__(self, base_url: str, model: str, api_key: str, timeout_seconds: float = 20.0) -> None:
        if not (base_url and model and api_key):
            raise EmbeddingProviderUnavailable("Embedding configuration is incomplete.", "Set base URL, model, and API key.")
        self.base_url = base_url.rstrip("/")
        self.model_name = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        request = urllib.request.Request(
            f"{self.base_url}/embeddings",
            data=json.dumps({"model": self.model_name, "input": list(texts)}).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise EmbeddingProviderUnavailable("Embedding provider is unavailable.") from exc
        try:
            rows = sorted(payload["data"], key=lambda item: item["index"])
            vectors = [[float(value) for value in item["embedding"]] for item in rows]
        except (KeyError, TypeError, ValueError) as exc:
            raise EmbeddingProviderUnavailable("Embedding provider returned an invalid response.") from exc
        if len(vectors) != len(texts) or not vectors or len({len(vector) for vector in vectors}) != 1:
            raise EmbeddingProviderUnavailable("Embedding provider returned inconsistent vectors.")
        return vectors


class SentenceTransformersEmbeddingProvider:
    provider_name = "sentence-transformers"

    def __init__(self, model: str) -> None:
        if not model:
            raise EmbeddingProviderUnavailable("A sentence-transformers model is required.")
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingProviderUnavailable("sentence-transformers is not installed.", "Install the optional local embedding dependency.") from exc
        self.model_name = model
        self._model = SentenceTransformer(model)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float(value) for value in row] for row in self._model.encode(list(texts), normalize_embeddings=True)]


def provider_from_settings(settings: Settings) -> EmbeddingProvider | None:
    if settings.embedding_provider == "none":
        return None
    if settings.embedding_provider == "openai-compatible":
        return OpenAICompatibleEmbeddingProvider(settings.embedding_base_url, settings.embedding_model, settings.embedding_api_key)
    if settings.embedding_provider == "sentence-transformers":
        return SentenceTransformersEmbeddingProvider(settings.embedding_model)
    raise EmbeddingProviderUnavailable(f"Unknown embedding provider: {settings.embedding_provider}")
