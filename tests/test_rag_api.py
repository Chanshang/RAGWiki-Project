from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from ragwiki.api import create_app, run_server
from ragwiki.config import Settings
from ragwiki.documents import DocumentStore
from ragwiki.rag import RAGService
from ragwiki.retrieval import RetrievalService


class CitingChatProvider:
    def answer(self, *, question: str, context: str) -> str:
        return f"The guide requires an owner. {context.splitlines()[0]}"


class UncitedChatProvider:
    def answer(self, *, question: str, context: str) -> str:
        return "The guide requires an owner."


class RAGServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.settings = Settings(Path(self.temporary_directory.name) / "data")
        DocumentStore(self.settings).ingest_text("# Incident guide\n\nEvery incident needs an owner.", source="guide.md")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_without_llm_returns_retrieval_only(self) -> None:
        response = RAGService(self.settings, RetrievalService(self.settings)).ask("incident owner")
        self.assertIsNone(response.answer)
        self.assertEqual(response.generation_mode, "retrieval_only")
        self.assertEqual(len(response.citations), 1)

    def test_cited_generation_is_accepted(self) -> None:
        response = RAGService(self.settings, RetrievalService(self.settings), CitingChatProvider()).ask("incident owner")
        self.assertEqual(response.generation_mode, "generated")
        self.assertIn("[guide", response.answer)

    def test_uncited_generation_is_rejected_without_losing_results(self) -> None:
        response = RAGService(self.settings, RetrievalService(self.settings), UncitedChatProvider()).ask("incident owner")
        self.assertEqual(response.generation_mode, "generation_failed")
        self.assertIsNone(response.answer)
        self.assertEqual(len(response.citations), 1)
        self.assertEqual(response.generation_error["code"], "llm_provider_unavailable")


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.settings = Settings(Path(self.temporary_directory.name) / "api-data", api_key="test-key")
        self.client = TestClient(create_app(self.settings))

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_document_search_and_ask_api_flow(self) -> None:
        unauthenticated = self.client.get("/v1/documents")
        self.assertEqual(unauthenticated.status_code, 401)
        headers = {"x-api-key": "test-key", "x-request-id": "request-123"}
        created = self.client.post("/v1/documents", headers=headers, json={"source": "guide.md", "title": "Guide", "content": "# Guide\n\nIncident owner is required.", "tags": ["demo"]})
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["request_id"], "request-123")
        search = self.client.post("/v1/search", headers=headers, json={"question": "incident owner"})
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.json()["retrieval_mode"], "bm25")
        ask = self.client.post("/v1/ask", headers=headers, json={"question": "incident owner"})
        self.assertEqual(ask.status_code, 200)
        self.assertEqual(ask.json()["generation_mode"], "retrieval_only")

    def test_non_loopback_server_requires_api_key(self) -> None:
        with self.assertRaises(ValueError):
            run_server(Settings(Path(self.temporary_directory.name) / "blocked"), "0.0.0.0", 8000)

    def test_sql_validation_api_uses_anonymous_allow_list(self) -> None:
        response = self.client.post("/v1/sql/validate", headers={"x-api-key": "test-key"}, json={"sql": "SELECT activity_kind FROM workspace_activity WHERE team = :team", "parameters": {"team": "alpha"}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "accepted")
        blocked = self.client.post("/v1/sql/validate", headers={"x-api-key": "test-key"}, json={"sql": "DELETE FROM workspace_activity", "parameters": {}})
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(blocked.json()["code"], "sql_policy_violation")
