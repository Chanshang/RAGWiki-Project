from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from ragwiki.config import Settings
from ragwiki.documents import DocumentStore
from ragwiki.retrieval import RetrievalService


class FakeEmbeddingProvider:
    provider_name = "fake"
    model_name = "fixed-v1"

    def embed(self, texts):
        vectors = []
        for text in texts:
            normalized = text.lower()
            vectors.append([1.0 if "incident" in normalized else 0.0, 1.0 if "onboarding" in normalized else 0.0])
        return vectors


class RetrievalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        settings = Settings(Path(self.temporary_directory.name) / "data")
        self.store = DocumentStore(settings)
        self.store.ingest_text("# Incident guide\n\nEscalate an incident with an owner and timeline.", source="incident.md")
        self.store.ingest_text("# Welcome\n\nOnboarding starts with an account request.", source="welcome.md")
        self.settings = settings

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_bm25_returns_active_document_citations(self) -> None:
        mode, results = RetrievalService(self.settings).search("incident timeline")
        self.assertEqual(mode, "bm25")
        self.assertEqual(results[0].title, "incident")
        self.assertIn("v1", results[0].citation)

    def test_deleted_document_is_excluded_from_search(self) -> None:
        result = self.store.list_documents()[0]
        if result["source"] != "incident.md":
            result = next(item for item in self.store.list_documents() if item["source"] == "incident.md")
        self.store.delete_document(result["id"])
        _, results = RetrievalService(self.settings).search("incident")
        self.assertEqual(results, [])

    def test_vectors_are_stored_and_enable_hybrid_retrieval(self) -> None:
        retrieval = RetrievalService(self.settings, FakeEmbeddingProvider())
        self.assertEqual(retrieval.rebuild(), 2)
        mode, results = retrieval.search("incident")
        self.assertEqual(mode, "hybrid")
        self.assertEqual(results[0].title, "incident")
