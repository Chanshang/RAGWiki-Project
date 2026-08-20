from __future__ import annotations

from pathlib import Path
from contextlib import redirect_stdout
import io
import tempfile
import unittest

from ragwiki.cli import main
from ragwiki.chunking import chunk_text
from ragwiki.config import Settings
from ragwiki.documents import DocumentStore
from ragwiki.errors import DocumentNotFound, DocumentTypeUnsupported


class DocumentStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temporary_directory.name) / "data"
        self.store = DocumentStore(Settings(self.data_dir, chunk_size=80, chunk_overlap=20))

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_ingest_is_idempotent_then_creates_a_version(self) -> None:
        first = self.store.ingest_text("# Guide\n\nFirst draft.", source="guide.md", tags=("docs",))
        repeated = self.store.ingest_text("# Guide\n\nFirst draft.", source="guide.md", tags=("other",))
        updated = self.store.ingest_text("# Guide\n\nSecond draft.", source="guide.md", tags=("docs",))

        self.assertTrue(first.created)
        self.assertFalse(repeated.created)
        self.assertEqual(repeated.version, 1)
        self.assertEqual(updated.version, 2)
        self.assertEqual(len(self.store.list_versions(first.document_id)), 2)
        document = self.store.get_document(first.document_id)
        self.assertEqual(document["content"], "# Guide\n\nSecond draft.")
        self.assertEqual(document["tags"], ["docs"])

    def test_soft_delete_hides_but_preserves_versions(self) -> None:
        result = self.store.ingest_text("Reference", source="reference.txt")
        self.store.delete_document(result.document_id)
        self.assertEqual(self.store.list_documents(), [])
        with self.assertRaises(DocumentNotFound):
            self.store.get_document(result.document_id)
        self.assertEqual(len(self.store.list_versions(result.document_id)), 1)

    def test_reimport_deleted_content_reactivates_document(self) -> None:
        result = self.store.ingest_text("Reference", source="reference.txt")
        self.store.delete_document(result.document_id)
        restored = self.store.ingest_text("Reference", source="reference.txt")
        self.assertEqual(restored.document_id, result.document_id)
        self.assertFalse(restored.created)
        self.assertEqual(len(self.store.list_documents()), 1)

    def test_unsupported_type_is_rejected(self) -> None:
        with self.assertRaises(DocumentTypeUnsupported):
            self.store.ingest_text("binary", source="attachment.pdf")

    def test_directory_import_keeps_relative_sources_for_same_named_files(self) -> None:
        root = self.data_dir.parent / "knowledge"
        (root / "engineering").mkdir(parents=True)
        (root / "people").mkdir()
        (root / "engineering" / "guide.md").write_text("Engineering guide", encoding="utf-8")
        (root / "people" / "guide.md").write_text("People guide", encoding="utf-8")
        results = self.store.ingest_directory(root)
        self.assertEqual(len(results), 2)
        self.assertEqual({item["source"] for item in self.store.list_documents()}, {"engineering/guide.md", "people/guide.md"})


class ChunkingTests(unittest.TestCase):
    def test_markdown_heading_path_and_overlap(self) -> None:
        content = "# Handbook\n\n" + ("Use clear procedures. " * 20) + "\n\n## Review\n\nKeep a record."
        chunks = chunk_text(content, "text/markdown", size=80, overlap=20)
        self.assertGreater(len(chunks), 2)
        self.assertEqual(chunks[0].heading_path, "Handbook")
        self.assertTrue(any(chunk.heading_path == "Handbook > Review" for chunk in chunks))
        self.assertTrue(any(chunks[index].content[-10:] in chunks[index + 1].content for index in range(len(chunks) - 1)))


class CliTests(unittest.TestCase):
    def test_json_flag_is_accepted_after_subcommand(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["--data-dir", temporary_directory, "init", "--json"])
        self.assertEqual(code, 0)
        self.assertIn('"status": "initialized"', output.getvalue())

    def test_json_flag_is_accepted_before_subcommand(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["--data-dir", temporary_directory, "--json", "init"])
        self.assertEqual(code, 0)
        self.assertIn('"status": "initialized"', output.getvalue())


if __name__ == "__main__":
    unittest.main()
