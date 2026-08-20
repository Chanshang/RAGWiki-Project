from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
import json
import urllib.error
import urllib.request
from typing import Protocol

from .config import Settings
from .errors import RAGWikiError
from .retrieval import RetrievalService, SearchResult


class LLMProviderUnavailable(RAGWikiError):
    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__("llm_provider_unavailable", message, hint=hint)


class ChatProvider(Protocol):
    def answer(self, *, question: str, context: str) -> str: ...


class OpenAICompatibleChatProvider:
    def __init__(self, base_url: str, model: str, api_key: str, timeout_seconds: float = 30.0) -> None:
        if not (base_url and model and api_key):
            raise LLMProviderUnavailable("LLM configuration is incomplete.", "Set base URL, model, and API key.")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    def answer(self, *, question: str, context: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Answer only from the provided context. Cite every factual claim using one or more exact bracketed citation labels from the context. If context is insufficient, say so."},
                {"role": "user", "content": f"Question:\n{question}\n\nContext:\n{context}"},
            ],
            "temperature": 0,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
            answer = body["choices"][0]["message"]["content"].strip()
        except (urllib.error.URLError, TimeoutError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise LLMProviderUnavailable("LLM provider is unavailable.") from exc
        if not answer:
            raise LLMProviderUnavailable("LLM provider returned an empty answer.")
        return answer


@dataclass(frozen=True)
class AskResponse:
    answer: str | None
    citations: list[dict[str, object]]
    retrieval_mode: str
    generation_mode: str
    generation_error: dict[str, object] | None = None

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def chat_provider_from_settings(settings: Settings) -> ChatProvider | None:
    if not (settings.llm_base_url or settings.llm_model or settings.llm_api_key):
        return None
    return OpenAICompatibleChatProvider(settings.llm_base_url, settings.llm_model, settings.llm_api_key)


class RAGService:
    def __init__(self, settings: Settings, retrieval: RetrievalService, chat_provider: ChatProvider | None = None) -> None:
        self.settings = settings
        self.retrieval = retrieval
        self.chat_provider = chat_provider

    def ask(self, question: str, top_k: int = 5) -> AskResponse:
        retrieval_mode, results = self.retrieval.search(question, top_k)
        citations = [result.as_dict() for result in results]
        if not self.chat_provider:
            return AskResponse(None, citations, retrieval_mode, "retrieval_only")
        context = self._context(results)
        if not context:
            return AskResponse(None, citations, retrieval_mode, "retrieval_only")
        try:
            answer = self.chat_provider.answer(question=question, context=context)
            labels = {result.citation for result in results}
            if not any(label in answer for label in labels):
                raise LLMProviderUnavailable("LLM answer did not include a retrieved citation.")
            return AskResponse(answer, citations, retrieval_mode, "generated")
        except LLMProviderUnavailable as exc:
            return AskResponse(None, citations, retrieval_mode, "generation_failed", exc.as_dict())

    def _context(self, results: Sequence[SearchResult]) -> str:
        sections: list[str] = []
        used = 0
        for result in results:
            text = f"{result.citation}\n{result.snippet}\n"
            if used + len(text) > self.settings.context_char_budget:
                remaining = self.settings.context_char_budget - used
                if remaining > len(result.citation) + 10:
                    sections.append(f"{result.citation}\n{result.snippet[:remaining - len(result.citation) - 1]}\n")
                break
            sections.append(text)
            used += len(text)
        return "\n".join(sections)
