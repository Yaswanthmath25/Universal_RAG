import os
import tempfile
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
    CustomerAddress,
    Delivery,
    Document,
    DocumentVersion,
    Order,
    OrderItem,
    Payment,
    Product,
    SupportTicket,
    User,
)
from backend.routes import customer_management
from backend.routes import qa
from backend.services.agentic_rag import graph
from backend.services.role_based_qa_service import (
    answer_admin_question,
    detect_admin_database_intent,
)
from backend.services.customer_data_service import detect_customer_intents
from backend.services import customer_data_service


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

    def test_customer_details_intent_corrects_common_typo(self):
        self.assertEqual(
            detect_admin_database_intent("give me all cutomer details"),
            "customer_details",
        )

    def test_admin_customer_summary_and_activity_accept_paraphrases_and_typos(self):
        self.assertEqual(
            detect_admin_database_intent("show me the cutomer summery"),
            "customer_details",
        )
        self.assertEqual(
            detect_admin_database_intent("give me customer info with order summery"),
            "customer_details_with_activity",
        )
        self.assertEqual(
            detect_admin_database_intent("what are the customer records and payment details"),
            "customer_details_with_activity",
        )

    def test_customer_order_and_account_summaries_accept_paraphrases_and_typos(self):
        self.assertIn("orders", detect_customer_intents("show my order summery"))
        self.assertIn("profile", detect_customer_intents("show my detials"))
        self.assertEqual(
            set(detect_customer_intents("summarize my account")),
            {"profile", "addresses", "orders", "payments", "deliveries", "support"},
        )

    def test_customer_amount_due_query_uses_order_balances_not_payment_guidance(self):
        user = User(
            id="amount-user", username="amount-user", email="amount@example.test",
            hashed_password="unused-test-hash", role="customer",
        )
        customer = Customer(
            id="amount-customer", user_id=user.id, full_name="Jamie Rivera",
            phone="9000000008",
        )
        orders = [
            Order(
                id="amount-order-1", order_number="ORD-AMOUNT-1",
                customer_id=customer.id, total_amount=4499,
            ),
            Order(
                id="amount-order-2", order_number="ORD-AMOUNT-2",
                customer_id=customer.id, total_amount=18000,
            ),
        ]
        self.session.add_all([user, customer, *orders])
        self.session.commit()

        self.assertIn("amount_due", detect_customer_intents("how much i have to pay"))
        self.assertIn("amount_due", detect_customer_intents("total how much amount i have to pay"))
        with patch.object(customer_data_service, "SessionLocal", return_value=self.session):
            result = customer_data_service.answer_customer_question(
                user.id, "total how much amount i have to pay"
            )
        self.assertIn("Total amount due: ₹22499.00", result["answer"])
        self.assertIn("ORD-AMOUNT-1", result["answer"])

    def test_admin_document_questions_reach_rag_instead_of_customer_lookup(self):
        rag_payload = {
            "answer": "The policy covers workplace safety.",
            "sources": [{"filename": "Nexmart_Company_Policy.docx"}],
        }
        with patch(
            "backend.services.role_based_qa_service.run_agentic_rag",
            return_value=rag_payload,
        ) as rag:
            policy_answer = answer_admin_question(
                "what are the company policies", db=self.session,
                admin_user_id="admin-1",
            )
            person_answer = answer_admin_question(
                "who is Yaswanth", db=self.session,
                admin_user_id="admin-1",
            )

        self.assertEqual(rag.call_count, 2)
        self.assertEqual(policy_answer["answer"], rag_payload["answer"])
        self.assertEqual(person_answer["answer"], rag_payload["answer"])

    def test_admin_who_is_customer_query_checks_customer_records(self):
        user = User(
            id="lookup-user", username="abhi", email="abhi@example.test",
            hashed_password="unused-test-hash", role="customer",
        )
        customer = Customer(
            id="lookup-customer", user_id=user.id, full_name="Abhishek Rao",
            phone="9000000009",
        )
        self.session.add_all([user, customer])
        self.session.commit()

        result = answer_admin_question(
            "who is Abhishek", db=self.session, admin_user_id="admin-1"
        )
        self.assertIn("Abhishek Rao", result["answer"])

    def test_admin_chat_resolves_order_followup_from_customer_details(self):
        user = User(
            id="order-followup-user",
            username="abhi",
            email="abhi@example.test",
            hashed_password="unused-test-hash",
            role="customer",
        )
        customer = Customer(
            id="order-followup-customer",
            user_id=user.id,
            full_name="Abhishek",
            phone="9000000004",
        )
        product = Product(
            id="order-followup-product",
            sku="ORDER-FOLLOWUP-1",
            name="Wireless Headphones",
            price=2500,
            stock_quantity=4,
        )
        order = Order(
            id="order-followup-order",
            order_number="ORD-FOLLOWUP-1",
            customer_id=customer.id,
            total_amount=2500,
        )
        item = OrderItem(
            id="order-followup-item",
            order_id=order.id,
            product_id=product.id,
            product_name=product.name,
            quantity=1,
            unit_price=2500,
            subtotal=2500,
        )
        self.session.add_all([user, customer, product, order, item])
        self.session.commit()

        details = qa.admin_search(
            qa.QuestionRequest(question="give me all cutomer details"),
            current_user={"id": "admin-1", "role": "admin"},
            db=self.session,
        )
        order_followup = qa.admin_search(
            qa.QuestionRequest(
                question="what he orderd",
                conversation_id=details["conversation_id"],
            ),
            current_user={"id": "admin-1", "role": "admin"},
            db=self.session,
        )

        self.assertIn("Abhishek", details["answer"])
        self.assertIn("Wireless Headphones x 1", order_followup["answer"])
        self.assertIn("ORD-FOLLOWUP-1", order_followup["answer"])

    def test_admin_delete_removes_customer_and_associated_records(self):
        user = User(
            id="delete-user",
            username="delete-me",
            email="delete-me@example.test",
            hashed_password="unused-test-hash",
            role="customer",
        )
        customer = Customer(
            id="delete-customer",
            user_id=user.id,
            full_name="Delete Me",
            phone="9000000003",
        )
        address = CustomerAddress(
            id="delete-address",
            customer_id=customer.id,
            address_line1="1 Test Street",
            city="Test City",
            state="Test State",
            postal_code="000001",
        )
        product = Product(
            id="delete-product",
            sku="DELETE-1",
            name="Test Product",
            price=100,
            stock_quantity=1,
        )
        order = Order(
            id="delete-order",
            order_number="ORD-DELETE-1",
            customer_id=customer.id,
            shipping_address_id=address.id,
            total_amount=100,
        )
        order_item = OrderItem(
            id="delete-item",
            order_id=order.id,
            product_id=product.id,
            product_name=product.name,
            quantity=1,
            unit_price=100,
            subtotal=100,
        )
        payment = Payment(
            id="delete-payment",
            order_id=order.id,
            amount=100,
            payment_method="test",
        )
        delivery = Delivery(id="delete-delivery", order_id=order.id)
        ticket = SupportTicket(
            id="delete-ticket",
            ticket_number="TICKET-DELETE-1",
            customer_id=customer.id,
            order_id=order.id,
            subject="Test ticket",
            description="Test description",
        )
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        current_doc = os.path.join(self.temp_dir.name, "customer.txt")
        old_doc = os.path.join(self.temp_dir.name, "customer-old.txt")
        open(current_doc, "w", encoding="utf-8").close()
        open(old_doc, "w", encoding="utf-8").close()
        document = Document(
            id="delete-document",
            filename="customer.txt",
            file_type=".txt",
            file_path=current_doc,
            access_scope="user_data",
            target_user_id=user.id,
            uploaded_by_user_id="admin-1",
        )
        version = DocumentVersion(
            id="delete-document-version",
            document_id=document.id,
            version_number=1,
            filename="customer-old.txt",
            file_type=".txt",
            file_path=old_doc,
        )
        history = ChatHistory(
            id="delete-chat",
            conversation_id="delete-conversation",
            user_id=user.id,
            question="hello",
            answer="hi",
        )
        self.session.add_all([
            user, customer, address, product, order, order_item, payment,
            delivery, ticket, document, version, history,
        ])
        user_id = user.id
        customer_id = customer.id
        order_id = order.id
        payment_id = payment.id
        ticket_id = ticket.id
        history_id = history.id
        document_id = document.id
        self.session.commit()

        with patch.object(
            customer_management,
            "delete_document_vectors",
            return_value=1,
        ) as delete_vectors:
            result = customer_management.delete_customer(
                customer_id,
                db=self.session,
                admin={"id": "admin-1", "role": "admin"},
            )

        self.assertEqual(result["deleted_orders"], 1)
        self.assertEqual(result["deleted_customer_documents"], 1)
        self.assertEqual(delete_vectors.call_args.args[0], document_id)
        self.assertEqual(self.session.query(User).filter_by(id=user_id).count(), 0)
        self.assertEqual(self.session.query(Customer).filter_by(id=customer_id).count(), 0)
        self.assertEqual(self.session.query(Order).filter_by(id=order_id).count(), 0)
        self.assertEqual(self.session.query(Payment).filter_by(id=payment_id).count(), 0)
        self.assertEqual(self.session.query(SupportTicket).filter_by(id=ticket_id).count(), 0)
        self.assertEqual(self.session.query(ChatHistory).filter_by(id=history_id).count(), 0)
        self.assertFalse(os.path.exists(current_doc))
        self.assertFalse(os.path.exists(old_doc))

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
