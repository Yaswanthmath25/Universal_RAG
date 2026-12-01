import os
import unittest

# Importing the application database module should never point this test at
# a developer's configured database.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from sqlalchemy import create_engine, inspect, text

from backend.migrate import run
from backend.services.chunking import chunk_document, split_text
from backend.services.retrieval_service import build_access_filter
from backend.services.role_based_qa_service import (
    answer_basic_conversation,
    requires_knowledge_base,
)


class MigrationTests(unittest.TestCase):
    def test_adds_new_columns_and_indexes_to_legacy_tables(self):
        engine = create_engine("sqlite:///:memory:")
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE documents (id VARCHAR PRIMARY KEY, filename VARCHAR)"
            ))
            connection.execute(text(
                "CREATE TABLE chat_history (id VARCHAR PRIMARY KEY, question TEXT)"
            ))

        run(engine)

        inspector = inspect(engine)
        document_columns = {c["name"] for c in inspector.get_columns("documents")}
        chat_columns = {c["name"] for c in inspector.get_columns("chat_history")}
        index_names = {i["name"] for i in inspector.get_indexes("documents")}

        self.assertTrue({
            "access_scope", "uploaded_by_user_id", "processing_status",
            "processing_error", "indexed_at",
        }.issubset(document_columns))
        self.assertIn("sources_json", chat_columns)
        self.assertIn("ix_documents_uploaded_by_user_id", index_names)
        engine.dispose()


class ChunkingTests(unittest.TestCase):
    def test_split_text_preserves_text_across_chunks(self):
        text = "one two three four five six seven eight nine ten"
        chunks = split_text(text, chunk_size=18, overlap=5)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(" ".join(chunks).replace("  ", " ").count("one"), 1)
        self.assertTrue(all(chunks))

    def test_chunk_document_carries_source_location_fields(self):
        chunks = chunk_document([{
            "page_number": None,
            "slide_number": 4,
            "text": "Quarterly sales overview",
        }], "sales.pptx")
        self.assertEqual(chunks[0]["filename"], "sales.pptx")
        self.assertEqual(chunks[0]["slide_number"], 4)


class RetrievalAccessTests(unittest.TestCase):
    def test_admin_search_is_limited_to_own_and_shared_documents(self):
        self.assertEqual(build_access_filter("admin", "admin-a"), {
            "$or": [
                {"uploaded_by_user_id": "admin-a"},
                {"access_scope": "shared"},
            ]
        })

    def test_customer_search_is_limited_to_own_records_and_shared_docs(self):
        access_filter = build_access_filter("customer", "customer-a")
        self.assertEqual(access_filter, {
            "$or": [{"$and": [
                {"access_scope": "user_data"},
                {"target_user_id": "customer-a"},
            ]}, {"access_scope": "shared"}]
        })

    def test_retrieval_requires_identity(self):
        with self.assertRaises(ValueError):
            build_access_filter("admin", None)
        with self.assertRaises(ValueError):
            build_access_filter("customer", None)


class ConversationRoutingTests(unittest.TestCase):
    def test_common_chat_is_answered_without_document_retrieval(self):
        self.assertIn("NexaMart Admin AI Assistant", answer_basic_conversation("hi"))
        self.assertIn("NexaMart Admin AI Assistant", answer_basic_conversation("what is your name?"))
        self.assertIn("doing well", answer_basic_conversation("how are you?"))

    def test_capability_variations_are_recognized(self):
        for question in ("How can you help me?", "what services you can provide", "what you can offer"):
            with self.subTest(question=question):
                answer = answer_basic_conversation(question)
                self.assertIsNotNone(answer)
                self.assertIn("uploaded internal documents", answer)

    def test_domain_questions_route_to_knowledge_base_with_spelling_variation(self):
        self.assertTrue(requires_knowledge_base("tell me about NexaMart"))
        self.assertTrue(requires_knowledge_base("tell me about nexmart"))


if __name__ == "__main__":
    unittest.main()
