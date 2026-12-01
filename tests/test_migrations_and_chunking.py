import os
import unittest
from unittest.mock import patch

# Importing the application database module should never point this test at
# a developer's configured database.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.migrate import run
from backend.services.chunking import chunk_document, split_text
from backend.services.retrieval_service import build_access_filter, search_documents
from backend.services import retrieval_service
from backend.services import vector_store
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

    def test_document_retrieval_uses_persistent_sql_chunks_with_access_scope(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine)
        sample_chunks = [
            {
                "chunk_number": 1, "chunk_id": "policy_chunk_1",
                "filename": "company_policy.docx",
                "text": "Company policies include workplace safety and anti-harassment.",
            },
            {
                "chunk_number": 2, "chunk_id": "policy_chunk_2",
                "filename": "yaswanth (1).pdf",
                "text": "PUBLICATIONS: Artificial Intelligence & Precision Strategies in Various Aspects of Agriculture.",
            },
        ]
        with patch.object(vector_store, "SessionLocal", sessions):
            self.assertEqual(vector_store.store_chunks(
                sample_chunks, [[1.0, 0.0], [1.0, 0.0]], "policy",
                access_scope="company_policy", uploaded_by_user_id="admin-a",
            ), 2)
            vector_store.store_chunks(
                [{
                    "chunk_number": 1, "chunk_id": "private_chunk_1",
                    "filename": "private.docx",
                    "text": "Private policy text that belongs to another admin.",
                }],
                [[1.0, 0.0]], "private",
                access_scope="company_policy", uploaded_by_user_id="admin-b",
            )

        with patch.object(retrieval_service, "SessionLocal", sessions), patch.object(
            retrieval_service, "generate_query_embedding", return_value=[1.0, 0.0]
        ):
            allowed = search_documents(
                "what are company policies", role="admin", user_id="admin-a"
            )
            publication = search_documents(
                "what publication he did", top_k=1,
                role="admin", user_id="admin-a",
            )
            denied = search_documents(
                "private policy text", role="admin", user_id="admin-a"
            )

        self.assertTrue(allowed)
        self.assertEqual(allowed[0]["metadata"]["filename"], "company_policy.docx")
        self.assertEqual(publication[0]["metadata"]["filename"], "yaswanth (1).pdf")
        self.assertIn("Artificial Intelligence", publication[0]["text"])
        self.assertNotIn("private", " ".join(item["text"] for item in denied))
        engine.dispose()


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
