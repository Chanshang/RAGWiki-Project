from pathlib import Path
import tempfile
import unittest

from ragwiki.indexer import build_manifest
from ragwiki.sql_guard import QueryPolicy, SqlPolicyError, validate_readonly_sql


class RAGWikiTests(unittest.TestCase):
    def test_manifest_is_stable_and_has_no_document_body(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "guide.md").write_text("# Guide\n\nExample content.", encoding="utf-8")
            manifest = build_manifest(root)
        self.assertEqual(manifest[0]["title"], "Guide")
        self.assertNotIn("content", manifest[0])

    def test_allow_list_accepts_read_only_query(self) -> None:
        policy = QueryPolicy(frozenset({"workspace_activity"}))
        result = validate_readonly_sql(
            "SELECT activity_kind FROM workspace_activity WHERE team = :team",
            {"team": "alpha"},
            policy,
        )
        self.assertTrue(result.startswith("SELECT"))

    def test_guard_rejects_write_statement(self) -> None:
        policy = QueryPolicy(frozenset({"workspace_activity"}))
        with self.assertRaises(SqlPolicyError):
            validate_readonly_sql("DELETE FROM workspace_activity", {}, policy)


if __name__ == "__main__":
    unittest.main()
