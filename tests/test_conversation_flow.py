import os
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models import (
    ChatHistory,
    Customer,
    Order,
    OrderItem,
    Product,
    User,
)
from backend.routes import qa
from backend.services.agentic_rag import graph
from backend.services.role_based_qa_service import answer_admin_question


class ConversationRouteFlowTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_followup_receives_recent_turn_and_history_keeps_sources(self):
        seen_context = []

        def answer_stub(**kwargs):
            seen_context.append(kwargs["conversation_history"])
            return {
                "answer": "One customer bought the HP Laptop.",
                "sources": [{
                    "filename": "orders.xlsx",
                    "row_number": 7,
                    "text": "Customer ordered HP Laptop",
                }],
            }

        with patch.object(qa, "answer_admin_question", side_effect=answer_stub):
            first = qa.admin_search(
                qa.QuestionRequest(question="How many bought HP Laptop?"),
                current_user={"id": "admin-1", "role": "admin"},
                db=self.session,
            )
            second = qa.admin_search(
                qa.QuestionRequest(
                    question="give me that customer's details",
                    conversation_id=first["conversation_id"],
                ),
                current_user={"id": "admin-1", "role": "admin"},
                db=self.session,
            )

        self.assertEqual(seen_context[0], "")
        self.assertIn("How many bought HP Laptop?", seen_context[1])
        self.assertIn("One customer bought the HP Laptop.", seen_context[1])

        history = qa.get_conversation_history(
            first["conversation_id"],
            current_user={"id": "admin-1", "role": "admin"},
            db=self.session,
        )
        self.assertEqual(history["total_messages"], 2)
        self.assertEqual(history["messages"][0]["sources"][0]["filename"], "orders.xlsx")
        self.assertEqual(second["conversation_id"], first["conversation_id"])

    def test_conversation_context_is_private_to_its_owner(self):
        self.session.add(ChatHistory(
            id="chat-1",
            conversation_id="conversation-1",
            user_id="admin-1",
            question="private question",
            answer="private answer",
        ))
        self.session.commit()

        with self.assertRaises(Exception) as raised:
            qa.check_conversation_access(self.session, "conversation-1", "admin-2")
        self.assertEqual(getattr(raised.exception, "status_code", None), 404)

    def test_admin_purchase_followup_returns_only_the_referenced_buyers(self):
        user = User(
            id="buyer-user-1",
            username="rohan19",
            email="rohan@example.test",
            hashed_password="unused-test-hash",
            role="customer",
        )
        customer = Customer(
            id="buyer-1",
            user_id=user.id,
            full_name="Rohan Mishra",
            phone="9000000001",
        )
        product = Product(
            id="hp-laptop",
            sku="HP-1",
            name="HP Laptop",
            price=48000,
            stock_quantity=2,
        )
        order = Order(
            id="order-1",
            order_number="ORD-TEST-1",
            customer_id=customer.id,
            total_amount=48000,
        )
        item = OrderItem(
            id="item-1",
            order_id=order.id,
            product_id=product.id,
            product_name=product.name,
            quantity=1,
            unit_price=48000,
            subtotal=48000,
        )
        self.session.add_all([user, customer, product, order, item])
        self.session.commit()

        first = answer_admin_question(
            "how many customers have bought HP laptop",
            db=self.session,
            admin_user_id="admin-1",
        )
        history = (
            "User: how many customers have bought HP laptop\n"
            f"Assistant: {first['answer']}\n"
        )
        followup = answer_admin_question(
            "give me that customer's details",
            db=self.session,
            conversation_history=history,
            admin_user_id="admin-1",
        )

        self.assertIn("Unique customers who ordered this product: 1", first["answer"])
        self.assertIn("Rohan Mishra", followup["answer"])
        self.assertIn("HP Laptop", followup["answer"])
        self.assertNotIn("Complete Customer Details", followup["answer"])

    def test_customer_count_followup_resolves_his_details_for_single_customer(self):
        user = User(
            id="only-user",
            username="rohan19",
            email="rohan@example.test",
            hashed_password="unused-test-hash",
            role="customer",
        )
        customer = Customer(
            id="only-customer",
            user_id=user.id,
            full_name="Rohan Mishra",
            phone="9000000001",
        )
        self.session.add_all([user, customer])
        self.session.commit()

        count = answer_admin_question(
            "how many customers we have",
            db=self.session,
            admin_user_id="admin-1",
        )
        history = (
            "User: how many customers we have\n"
            f"Assistant: {count['answer']}\n"
        )
        followup = answer_admin_question(
            "give me his details",
            db=self.session,
            conversation_history=history,
            admin_user_id="admin-1",
        )

        self.assertIn("Total customers: 1", count["answer"])
        self.assertIn("Rohan Mishra", followup["answer"])
        self.assertIn("Customer Details (1 matching customer(s))", followup["answer"])
        self.assertNotIn("that's you", followup["answer"].lower())

    def test_customer_count_followup_works_through_admin_chat_route(self):
        user = User(
            id="route-user",
            username="routecustomer",
            email="routecustomer@example.test",
            hashed_password="unused-test-hash",
            role="customer",
        )
        customer = Customer(
            id="route-customer",
            user_id=user.id,
            full_name="Jamie Rivera",
            phone="9000000002",
        )
        self.session.add_all([user, customer])
        self.session.commit()

        first = qa.admin_search(
            qa.QuestionRequest(question="how many customers we have"),
            current_user={"id": "admin-1", "role": "admin"},
            db=self.session,
        )
        followup = qa.admin_search(
            qa.QuestionRequest(
                question="give me his details",
                conversation_id=first["conversation_id"],
            ),
            current_user={"id": "admin-1", "role": "admin"},
            db=self.session,
        )

        self.assertIn("Total customers: 1", first["answer"])
        self.assertIn("Jamie Rivera", followup["answer"])
        self.assertNotIn("that's you", followup["answer"].lower())

    def test_customer_count_followup_asks_who_when_multiple_match(self):
        first_user = User(
            id="first-user",
            username="customer1",
            email="customer1@example.test",
            hashed_password="unused-test-hash",
            role="customer",
        )
        second_user = User(
            id="second-user",
            username="customer2",
            email="customer2@example.test",
            hashed_password="unused-test-hash",
            role="customer",
        )
        first_customer = Customer(
            id="first-customer", user_id=first_user.id, full_name="Alex One"
        )
        second_customer = Customer(
            id="second-customer", user_id=second_user.id, full_name="Sam Two"
        )
        self.session.add_all([
            first_user, second_user, first_customer, second_customer,
        ])
        self.session.commit()

        count = answer_admin_question(
            "how many customers we have",
            db=self.session,
            admin_user_id="admin-1",
        )
        history = (
            "User: how many customers we have\n"
            f"Assistant: {count['answer']}\n"
        )
        followup = answer_admin_question(
            "give me his details",
            db=self.session,
            conversation_history=history,
            admin_user_id="admin-1",
        )

        self.assertIn("Which customer do you mean?", followup["answer"])
        self.assertNotIn("Alex One", followup["answer"])
        self.assertNotIn("Sam Two", followup["answer"])


class AgenticFollowupTests(unittest.TestCase):
    def test_followup_is_rewritten_using_history_before_retrieval(self):
        history = "User: How many customers bought HP Laptop?\nAssistant: One customer."
        chunks = [{
            "text": "Rohan Mishra ordered HP Laptop.",
            "metadata": {"filename": "orders.xlsx", "row_number": 7},
        }]

        with (
            patch.object(graph, "call_ollama", return_value="Who bought HP Laptop?") as rewrite,
            patch.object(graph, "multi_query_search", return_value=chunks) as search,
            patch.object(graph, "rerank_documents", side_effect=lambda **kwargs: kwargs["chunks"]),
            patch.object(graph, "generate_answer", return_value="Rohan Mishra bought the HP Laptop."),
            patch.object(graph, "validate_answer_claims", return_value={"is_grounded": True}),
            patch.object(graph, "attribute_answer_sources", return_value={"sources": []}),
        ):
            result = graph.run_agentic_rag(
                question="give me that customer's details",
                conversation_history=history,
                role="admin",
                user_id="admin-1",
            )

        self.assertEqual(result["answer"], "Rohan Mishra bought the HP Laptop.")
        self.assertEqual(search.call_args.kwargs["question"], "Who bought HP Laptop?")
        self.assertIn("How many customers bought HP Laptop?", rewrite.call_args.args[0])
        self.assertIn("give me that customer's details", rewrite.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
