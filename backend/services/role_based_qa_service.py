import re
from difflib import SequenceMatcher

from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from backend.models import (
    User,
    Customer,
    CustomerAddress,
    Order,
    OrderItem,
    Product,
    Payment,
    Delivery,
    SupportTicket,
)

from backend.services.agentic_rag.graph import run_agentic_rag

from backend.services.customer_data_service import (
    answer_customer_question as answer_customer_from_database,
)
from backend.services.llm_service import generate_general_response


def answer_basic_conversation(question: str, role="admin"):
    """Answer common small-talk and assistant-capability questions directly."""
    normalized = re.sub(r"[^a-z0-9 ]", " ", question.lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()

    if re.fullmatch(
        r"(hi|hello|hey|good morning|good afternoon|good evening|hi there|hello there|what s up)",
        normalized,
    ):
        name = "NexaMart Admin AI Assistant" if role == "admin" else "NexaMart Customer Support Assistant"
        return f"Hi! I'm the {name}. What would you like to know?"

    if re.search(
        r"\b(who are you|what are you|introduce yourself|what is your name|"
        r"what s your name|tell me your name|may i know your name)\b",
        normalized,
    ):
        if role == "admin":
            return "I'm the NexaMart Admin AI Assistant. I can help you find information in authorized company documents and answer questions about NexaMart records, orders, and products."
        return "I'm the NexaMart Customer Support Assistant. I can help with your account, orders, payments, deliveries, and support requests."

    if re.search(r"\b(how are you|how s it going|how are things)\b", normalized):
        return "I'm doing well and ready to help! What would you like to do?"

    if normalized in {
        "thanks", "thank you", "thx", "ok thank you", "okay thank you",
        "ok thanks", "okay thanks", "thank you so much",
    }:
        return "You're welcome! Let me know if there's anything else I can help with."

    payment_guidance = re.search(
        r"\b(payment options?|payment methods?|ways to pay|accepted payments?|"
        r"forms of payment|payment choices?)\b|"
        r"\b(how can i pay|how do i pay|where can i pay|how to make a payment)\b",
        normalized,
    )
    if role == "customer" and payment_guidance:
        return (
            "Common payment methods include:\n"
            "- UPI\n"
            "- Debit or credit card\n"
            "- Net banking\n"
            "- Digital wallets\n"
            "- Cash on delivery (COD)\n\n"
            "Which options NexaMart accepts depends on checkout. This app doesn’t "
            "currently show or process checkout payments, so please confirm with "
            "NexaMart before paying. Never share your card PIN, UPI PIN, or OTP in chat."
        )

    capability_question = re.search(
        r"\b(how can you help|what can you do|your capabilities|what do you help with|what can i ask you)\b",
        normalized,
    ) or re.search(
        r"\b(what|which)\b.*\b(can|could|do|would)\b.*"
        r"\b(offer|provide|deliver|handle|help with)\b",
        normalized,
    ) or re.search(
        r"\b(what|which)\b.*\b(services?|support|help|tasks?|things)\b.*"
        r"\b(can|could|do|would)\b.*\b(provide|offer|deliver|handle)\b",
        normalized,
    ) or re.search(
        r"\b(services?|support)\b.*\b(provide|offer|deliver|handle)\b",
        normalized,
    )

    if capability_question:
        if role == "admin":
            return ("I can answer questions about customer records, orders, products, company policies, "
                    "and uploaded internal documents. I use the information available to your admin account, "
                    "include document sources when possible, and tell you when the knowledge base does not have an answer.")
        return ("I can help you check your own account, orders, payments, deliveries, and support requests, "
                "and answer questions using documents shared with customers. I can only access information "
                "your account is authorized to see.")

    return None


def requires_knowledge_base(question: str) -> bool:
    """Keep NexaMart, account, and uploaded-document questions on RAG."""
    return bool(re.search(
        r"\b(nexamart|nexmart|customer|customers|order|orders|product|products|"
        r"policy|policies|company|business|uploaded|upload|document|documents|"
        r"internal|record|records|delivery|deliveries|payment|payments|"
        r"support ticket|support tickets|inventory|employee|employees|"
        r"my account|my order|my orders|my payment|my delivery)\b",
        question.lower(),
    )) or bool(re.search(
        r"\b(who is|who are|tell me about|details (?:for|of)|information about)\s+"
        r"[a-z][a-z .'-]{1,60}",
        question.lower(),
    ))


# ============================================================
# ADMIN DATABASE QUESTION DETECTION
# ============================================================

def detect_admin_database_intent(question: str):
    q = question.lower().strip()
    q = re.sub(r"\b(hoe|hwo)\b", "how", q)
    q = re.sub(r"\b(baught|baughted)\b", "bought", q)
    q = re.sub(r"\bpurchsed\b", "purchased", q)
    q = re.sub(r"\b(cutomer|custmer|custumer|costumer)\b", "customer", q)
    # Correct likely misspellings only when they closely match a database
    # intent word. Product names and customer names are not normalized.
    intent_words = (
        "customer customers client clients detail details information info record records "
        "order orders ordered purchase purchases bought buy payment payments paid "
        "transaction transactions summary summarize overview count total product products "
        "active inactive delivery deliveries shipment shipments ticket tickets"
    ).split()
    normalized_tokens = []
    for token in re.findall(r"[a-z0-9]+|[^a-z0-9]+", q):
        if not token.isalpha() or len(token) < 5:
            normalized_tokens.append(token)
            continue
        best = max(
            ((SequenceMatcher(None, token, word).ratio(), word) for word in intent_words),
            default=(0.0, token),
        )
        normalized_tokens.append(best[1] if best[0] >= 0.84 else token)
    q = "".join(normalized_tokens)

    # --------------------------------------------------------
    # CUSTOMERS WHO ORDERED A SPECIFIC PRODUCT
    # --------------------------------------------------------

    customer_order_patterns = [
        r"\bhow many customers\b.*\b(order|ordered|bought|purchased)\b",
        r"\bhow many\b.*\b(have|has|did)\b.*\b(order|ordered|buy|bought|purchase|purchased)\b",
        r"\bhow many\b.*\b(people|users|customers)\b.*\b(order|ordered|buy|bought|purchase|purchased)\b",
        r"\bnumber of customers\b.*\b(order|ordered|bought|purchased)\b",
        r"\bcustomers who\b.*\b(order|ordered|bought|purchased)\b",
        r"\bcustomers that\b.*\b(order|ordered|bought|purchased)\b",
    ]

    if any(
        re.search(pattern, q)
        for pattern in customer_order_patterns
    ):
        return "customers_ordered_product"

    if re.search(
        r"\bhow many\b.*\b(have|has|made|paid|completed|successfully)\b.*"
        r"\bpayments?\b",
        q,
    ) or re.search(
        r"\bhow many\b.*\bcustomers?\b.*\b(with|have)\b.*\bpayments?\b",
        q,
    ):
        return "customers_with_payments"

    if re.search(
        r"\b(?:who is|tell me about|details (?:for|of)|information about)\s+"
        r"([a-z][a-z .'-]{1,60})\s*[?.!]*$",
        q,
    ):
        return "customer_lookup"

    # --------------------------------------------------------
    # CUSTOMER DETAILS QUESTIONS
    # --------------------------------------------------------

    customer_detail_patterns = [
        r"\bcustomer details\b",
        r"\bcustomer information\b",
        r"\bcustomer info\b",
        r"\bcustomer records\b",
        r"\bcustomer (?:summary|overview)\b",
        r"\b(?:summary|overview|details|information|info) of (?:all )?customers?\b",
        r"\ball customers\b",
        r"\ball (?:the )?customer (?:details|information|info|records|summary|overview)\b",
        r"\bevery customer\b",
        r"\blist customers\b",
        r"\blist (?:all )?customer records\b",
        r"\bshow customers\b",
        r"\bshow (?:me )?(?:all )?customer (?:details|information|info|records|summary|overview)\b",
        r"\bdisplay customers\b",
        r"\bget customers\b",
        r"\bgive me .*customers?\b",
        r"\b(?:give|show|fetch|get|provide|share) me .*\bcustomer\b.*\b(?:details|information|info|records|summary|overview)\b",
        r"\bfetch .*customers?\b",
        r"\bdetails of .*customers?\b",
        r"\binformation about .*customers?\b",
        r"\b(?:customer|customers)\b.*\b(?:details|information|info|records|summary|overview)\b",
    ]

    asks_for_customer_details = any(
        re.search(pattern, q) for pattern in customer_detail_patterns
    )
    asks_for_product_buyers = bool(re.search(
        r"\b(bought|buy|ordered|purchased|buyers? of|who (?:has|have) bought)\b",
        q,
    ))
    if asks_for_customer_details and asks_for_product_buyers:
        return "customer_product_details"

    if (
        asks_for_customer_details
        and re.search(r"\b(that|this|those|these)\s+customers?\b", q)
    ):
        return "customer_details_followup"

    asks_for_customer_activity = bool(re.search(
        r"\b(orders?|ordered|purchases?|payments?|transactions?|paid|payment status|"
        r"order summary|purchase summary|payment summary)\b",
        q,
    ))

    if asks_for_customer_details and asks_for_customer_activity:
        return "customer_details_with_activity"

    if asks_for_customer_details:
        return "customer_details"

    # --------------------------------------------------------
    # COUNT QUESTIONS
    # --------------------------------------------------------

    count_patterns = [
        r"\bhow many\b",
        r"\bcount\b",
        r"\bnumber of\b",
        r"\btotal count\b",
        r"\btotal number\b",
        r"\btotal\s+(customers?|clients?|orders?|purchases?|products?|items?|payments?|transactions?|deliveries?|shipments?|tickets?)\b",
        r"\b(count|number)\s+of\b",
        r"\b(how many|count|number)\b",
    ]

    is_count_question = any(
        re.search(pattern, q)
        for pattern in count_patterns
    )

    if not is_count_question:
        if re.search(
            r"\b(active|inactive)\s+(customers?|products?)\b",
            q
        ):
            is_count_question = True

    if not is_count_question:
        return None

    entities = {
        "customers": [
            r"\bcustomers?\b",
            r"\bclients?\b",
        ],
        "orders": [
            r"\borders?\b",
            r"\bpurchases?\b",
        ],
        "products": [
            r"\bproducts?\b",
            r"\bitems?\b",
        ],
        "payments": [
            r"\bpayments?\b",
            r"\btransactions?\b",
        ],
        "deliveries": [
            r"\bdeliveries\b",
            r"\bdelivery\b",
            r"\bshipments?\b",
        ],
        "support_tickets": [
            r"\bsupport tickets?\b",
            r"\btickets?\b",
        ],
    }

    for intent, patterns in entities.items():
        if any(re.search(pattern, q) for pattern in patterns):
            return intent

    return None


# ============================================================
# ADMIN CUSTOMER DETAILS
# ============================================================

def answer_admin_customer_lookup(db: Session, question: str):
    match = re.search(
        r"\b(?:who is|tell me about|details (?:for|of)|information about)\s+"
        r"([a-z][a-z .'-]{1,60})\s*[?.!]*$",
        question.lower().strip(),
    )
    if not match:
        return None

    lookup = match.group(1).strip(" .'-")
    if not lookup:
        return None

    pattern = f"%{lookup}%"
    matches = (
        db.query(Customer, User)
        .join(User, Customer.user_id == User.id)
        .filter(or_(
            Customer.full_name.ilike(pattern),
            User.username.ilike(pattern),
            User.email.ilike(pattern),
        ))
        .order_by(Customer.created_at.desc())
        .limit(10)
        .all()
    )
    if not matches:
        return None

    lines = [f"I found {len(matches)} customer profile(s) matching **{lookup}**:"]
    for customer, user in matches:
        lines.append(
            f"- **{customer.full_name}** (username: {user.username}); "
            f"account: {'active' if customer.is_active else 'inactive'}."
        )
    if len(matches) == 10:
        lines.append("Showing the first 10 matches. Add a full name to narrow the search.")
    return "\n".join(lines)

def answer_admin_purchase_customer_followup(
    db: Session,
    question: str,
    conversation_history: str,
):
    asks_for_referenced_customer = bool(re.search(
        r"\b(that|those|them|these)\b.*\b(customer|customers|buyer|buyers)\b|"
        r"\b(customer|customers|buyer|buyers)\b.*\b(that|those|them|these)\b|"
        r"\b(their|them|those|these|his|her|him)\b",
        question.lower(),
    ))
    asks_for_details = bool(re.search(
        r"\b(details?|information|profiles?|names?|contact|who)\b",
        question.lower(),
    ))
    if not (asks_for_referenced_customer and asks_for_details):
        return None

    history_lower = (conversation_history or "").lower()
    products_mentioned = [
        product for product in db.query(Product).all()
        if product.name.lower() in history_lower
    ]
    if not products_mentioned:
        return None

    product = max(
        products_mentioned,
        key=lambda item: history_lower.rfind(item.name.lower()),
    )
    return answer_admin_customer_details_for_product(db, product)


def answer_admin_customer_count_followup(
    db: Session,
    question: str,
    conversation_history: str,
):
    """Resolve a customer-details follow-up after a customer count answer."""
    question_lower = question.lower()
    refers_to_customer = bool(re.search(
        r"\b(that|this|those|these|their|them|his|her|him|he|she)\b",
        question_lower,
    ))
    asks_for_details = bool(re.search(
        r"\b(details?|information|profiles?|names?|contact|address|who)\b",
        question_lower,
    ))
    if not (refers_to_customer and asks_for_details):
        return None

    turns = get_conversation_turns(conversation_history)
    if not turns:
        return None

    previous_question, _previous_answer = turns[-1]
    if detect_admin_database_intent(previous_question) != "customers":
        return None

    customer_query = db.query(Customer)
    previous_question_lower = previous_question.lower()
    if re.search(r"\binactive\b", previous_question_lower):
        customer_query = customer_query.filter(Customer.is_active.is_(False))
    elif re.search(r"\bactive\b", previous_question_lower):
        customer_query = customer_query.filter(Customer.is_active.is_(True))

    customers = customer_query.order_by(Customer.created_at.desc()).all()
    if not customers:
        return "There are no customers matching the previous count question."
    if len(customers) > 1:
        return (
            f"The previous question matched {len(customers)} customers. "
            "Which customer do you mean? Please provide a name or username."
        )

    return answer_admin_customer_details(
        db,
        include_activity=True,
        customer_ids=[customers[0].id],
    )


def get_conversation_turns(conversation_history):
    return re.findall(
        r"(?:^|\n)User:\s*(.*?)\nAssistant:\s*(.*?)(?=\nUser:|$)",
        conversation_history or "",
        flags=re.IGNORECASE | re.DOTALL,
    )


def answer_admin_customer_order_followup(
    db: Session,
    question: str,
    conversation_history: str,
):
    question_lower = re.sub(
        r"\b(orderd|ordred|ordreded)\b", "ordered", question.lower()
    )
    refers_to_customer = bool(re.search(
        r"\b(he|him|his|she|her|they|them|their|that customer|this customer)\b",
        question_lower,
    ))
    asks_about_orders = bool(re.search(
        r"\b(order|orders|ordered|buy|bought|purchase|purchased)\b",
        question_lower,
    ))
    if not (refers_to_customer and asks_about_orders):
        return None

    turns = get_conversation_turns(conversation_history)
    if not turns:
        return None

    _previous_question, previous_answer = turns[-1]
    customer_ids = list(dict.fromkeys(re.findall(
        r"\bCustomer ID:\s*([A-Za-z0-9-]+)", previous_answer, re.IGNORECASE
    )))
    if not customer_ids:
        return None
    if len(customer_ids) > 1:
        return "Which customer do you mean? Please provide their name or username."

    result = (
        db.query(Customer, User)
        .join(User, User.id == Customer.user_id)
        .filter(Customer.id == customer_ids[0])
        .first()
    )
    if not result:
        return "I couldn't find that customer record in the database."

    customer, _user = result
    orders = (
        db.query(Order)
        .filter(Order.customer_id == customer.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    if not orders:
        return f"No orders are recorded for {customer.full_name}."

    order_ids = [order.id for order in orders]
    items_by_order = {}
    for item in db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).all():
        items_by_order.setdefault(item.order_id, []).append(item)

    lines = [f"**Orders for {customer.full_name}**"]
    for order in orders:
        lines.append(
            f"- {order.order_number} | Status: {order.status} | "
            f"Total: INR {order.total_amount}"
        )
        items = items_by_order.get(order.id, [])
        if items:
            summary = "; ".join(
                f"{item.product_name} x {item.quantity}" for item in items
            )
            lines.append(f"  - Items: {summary}")
        else:
            lines.append("  - Items: No item details recorded")
    return "\n".join(lines)


def answer_admin_customer_details_for_product(
    db: Session,
    product: Product | None,
):
    if product is None:
        return "Which product should I use to find the customer details?"

    matching_customers = (
        db.query(Customer.id)
        .join(Order, Order.customer_id == Customer.id)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .filter(or_(
            OrderItem.product_id == product.id,
            OrderItem.product_name.ilike(product.name),
        ))
        .distinct()
        .all()
    )
    customer_ids = [row[0] for row in matching_customers]
    if not customer_ids:
        return f"I couldn't find any customers who bought {product.name}."

    return answer_admin_customer_details(
        db,
        include_activity=True,
        customer_ids=customer_ids,
    )


def get_product_mentioned_in_question(db: Session, question: str):
    product, _alternatives = find_product_from_question(db, question)
    return product


def answer_admin_customer_details(
    db: Session,
    include_activity=False,
    customer_ids=None,
):

    query = (
        db.query(Customer, User)
        .join(User, Customer.user_id == User.id)
    )
    if customer_ids is not None:
        query = query.filter(Customer.id.in_(customer_ids))
    customers = query.order_by(Customer.created_at.desc()).all()

    if not customers:
        return "There are no customer records in the database."

    orders_by_customer = {}
    items_by_order = {}
    payments_by_order = {}
    if include_activity:
        customer_ids = [customer.id for customer, _user in customers]
        orders = (
            db.query(Order)
            .filter(Order.customer_id.in_(customer_ids))
            .order_by(Order.created_at.desc())
            .all()
        )
        order_ids = [order.id for order in orders]
        for order in orders:
            orders_by_customer.setdefault(order.customer_id, []).append(order)

        if order_ids:
            for item in db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).all():
                items_by_order.setdefault(item.order_id, []).append(item)
            for payment in (
                db.query(Payment)
                .filter(Payment.order_id.in_(order_ids))
                .order_by(Payment.created_at.desc())
                .all()
            ):
                payments_by_order.setdefault(payment.order_id, []).append(payment)

    title = (
        f"Customer Details ({len(customers)} matching customer(s))"
        if customer_ids is not None
        else f"Complete Customer Details ({len(customers)} customers)"
    )
    lines = [f"**{title}**\n"]

    for index, (customer, user) in enumerate(customers, start=1):

        addresses = (
            db.query(CustomerAddress)
            .filter(
                CustomerAddress.customer_id == customer.id
            )
            .order_by(CustomerAddress.is_default.desc())
            .all()
        )

        lines.append(
            f"### Customer {index}\n"
            f"- Customer ID: {customer.id}\n"
            f"- Name: {customer.full_name or 'Not available'}\n"
            f"- Username: {user.username or 'Not available'}\n"
            f"- Email: {user.email or 'Not available'}\n"
            f"- Phone: {customer.phone or 'Not available'}\n"
            f"- Account status: {'Active' if customer.is_active else 'Inactive'}\n"
            f"- Registered: {customer.created_at or 'Not available'}"
        )

        if addresses:
            lines.append("**Saved Addresses:**")

            for address_index, address in enumerate(addresses, start=1):

                address_parts = [
                    address.address_line1,
                    address.address_line2,
                    address.city,
                    address.state,
                    address.postal_code,
                    address.country,
                ]

                formatted_address = ", ".join(
                    str(part).strip()
                    for part in address_parts
                    if part and str(part).strip()
                )

                lines.append(
                    f"- Address {address_index}: {formatted_address}"
                    f" ({address.address_type or 'Address'})"
                    f"{' [Default]' if address.is_default else ''}"
                )

        else:
            lines.append("- Saved Addresses: No addresses available")

        if include_activity:
            customer_orders = orders_by_customer.get(customer.id, [])
            lines.append("**Orders and payment details:**")
            if not customer_orders:
                lines.append("- No orders recorded")
            for order in customer_orders:
                lines.append(
                    f"- Order {order.order_number} | Status: {order.status} | "
                    f"Total: INR {order.total_amount} | Date: {order.created_at or 'Not available'}"
                )
                order_items = items_by_order.get(order.id, [])
                if order_items:
                    item_summary = "; ".join(
                        f"{item.product_name} x {item.quantity}"
                        for item in order_items
                    )
                    lines.append(f"  - Items: {item_summary}")

                order_payments = payments_by_order.get(order.id, [])
                if order_payments:
                    for payment in order_payments:
                        lines.append(
                            f"  - Payment: {payment.status} | "
                            f"Method: {payment.payment_method or 'Not specified'} | "
                            f"Amount: INR {payment.amount}"
                        )
                else:
                    lines.append("  - Payment: No payment record")

        lines.append("\n---\n")

    return "\n".join(lines)


# ============================================================
# CUSTOMERS WHO ORDERED A SPECIFIC PRODUCT
# ============================================================

def answer_customers_ordered_product(
    db: Session,
    question: str,
):
    matched_product, alternatives = find_product_from_question(db, question)

    if matched_product is None and alternatives:
        choices = ", ".join(product.name for product in alternatives[:5])
        return f"I found multiple possible products: {choices}. Which one do you mean?"

    if not matched_product:
        return (
            "I couldn't identify the product in your question. "
            "Please include its brand or model, for example, 'Realme 14 Pro'."
        )

    customer_count = (
        db.query(Order.customer_id)
        .join(
            OrderItem,
            OrderItem.order_id == Order.id
        )
        .filter(
            or_(
                OrderItem.product_id == matched_product.id,
                OrderItem.product_name.ilike(matched_product.name)
            )
        )
        .distinct()
        .count()
    )

    return (
        f"**Customer Purchase Report**\n\n"
        f"- Product: {matched_product.name}\n"
        f"- Unique customers who ordered this product: {customer_count}"
    )


PRODUCT_QUERY_STOP_WORDS = {
    "a", "an", "and", "are", "bought", "buy", "buyer", "buyers", "by",
    "customer", "customers", "did", "do", "does", "for", "have", "has",
    "how", "i", "many", "me", "of", "order", "ordered", "orders", "people",
    "please", "product", "products", "purchase", "purchased", "the", "them",
    "their", "user", "users", "who", "with",
}


def find_product_from_question(db: Session, question: str):
    products = db.query(Product).all()
    normalized_question = question.lower()
    normalized_question = re.sub(r"\b(hoe|hwo)\b", "how", normalized_question)
    normalized_question = re.sub(r"\b(baught|baughted)\b", "bought", normalized_question)

    exact_matches = [
        product for product in products
        if product.name.lower() in normalized_question
    ]
    if exact_matches:
        return max(exact_matches, key=lambda product: len(product.name)), []

    query_tokens = [
        token for token in re.findall(r"[a-z0-9]+", normalized_question)
        if token not in PRODUCT_QUERY_STOP_WORDS
    ]
    if not query_tokens:
        return None, []

    scored_products = []
    for product in products:
        product_tokens = [
            token for token in re.findall(r"[a-z0-9]+", product.name.lower())
            if token not in PRODUCT_QUERY_STOP_WORDS
        ]
        if not product_tokens:
            continue

        matched_query_tokens = set()
        matched_product_tokens = set()
        for query_token in query_tokens:
            best_match = max(
                (
                    (SequenceMatcher(None, query_token, product_token).ratio(), product_token)
                    for product_token in product_tokens
                ),
                default=(0.0, ""),
            )
            similarity, product_token = best_match
            if query_token == product_token or (
                min(len(query_token), len(product_token)) >= 4
                and similarity >= 0.82
            ):
                matched_query_tokens.add(query_token)
                matched_product_tokens.add(product_token)

        if not matched_query_tokens:
            continue

        query_coverage = len(matched_query_tokens) / len(set(query_tokens))
        product_coverage = len(matched_product_tokens) / len(set(product_tokens))
        score = 0.65 * query_coverage + 0.35 * product_coverage
        if score >= 0.35:
            scored_products.append((score, product))

    if not scored_products:
        return None, []

    scored_products.sort(key=lambda item: item[0], reverse=True)
    best_score = scored_products[0][0]
    best_products = [
        product for score, product in scored_products
        if best_score - score <= 0.04
    ]
    if len(best_products) > 1:
        return None, best_products
    return best_products[0], []


# ============================================================
# ADMIN DATABASE ANSWER SERVICE
# ============================================================

def answer_admin_database_question(
    db: Session,
    question: str,
):

    intent = detect_admin_database_intent(question)

    if not intent:
        return None

    q = question.lower()

    # --------------------------------------------------------
    # CUSTOMERS WHO ORDERED A PRODUCT
    # --------------------------------------------------------

    if intent == "customers_ordered_product":

        answer = answer_customers_ordered_product(
            db,
            question
        )

    elif intent == "customers_with_payments":
        successfully_paid_statuses = (
            "paid", "success", "successful", "succeeded", "completed"
        )
        paid_customer_count = (
            db.query(func.count(func.distinct(Order.customer_id)))
            .join(Payment, Payment.order_id == Order.id)
            .filter(func.lower(Payment.status).in_(successfully_paid_statuses))
            .scalar()
            or 0
        )
        total_customer_count = db.query(Customer).count()
        answer = (
            f"**{paid_customer_count} of {total_customer_count} customers** "
            "have payment records marked as successfully paid."
        )

    elif intent == "customer_lookup":
        answer = answer_admin_customer_lookup(db, question)
        if answer is None:
            return None

    # --------------------------------------------------------
    # COMPLETE CUSTOMER DETAILS
    # --------------------------------------------------------

    elif intent == "customer_details":

        answer = answer_admin_customer_details(db)

    elif intent == "customer_details_with_activity":

        answer = answer_admin_customer_details(db, include_activity=True)

    elif intent == "customer_product_details":
        answer = answer_admin_customer_details_for_product(
            db,
            get_product_mentioned_in_question(db, question),
        )

    elif intent == "customer_details_followup":
        answer = (
            "I couldn't identify which customer you mean from this turn. "
            "Please give me a customer name or ask about a product they purchased."
        )

    # --------------------------------------------------------
    # CUSTOMER COUNTS
    # --------------------------------------------------------

    elif intent == "customers":

        total = db.query(Customer).count()

        active = (
            db.query(Customer)
            .filter(Customer.is_active.is_(True))
            .count()
        )

        inactive = (
            db.query(Customer)
            .filter(Customer.is_active.is_(False))
            .count()
        )

        if re.search(r"\binactive\b", q):
            answer = f"There are **{inactive} inactive customers**."

        elif re.search(r"\bactive\b", q):
            answer = f"There are **{active} active customers**."

        else:
            answer = (
                f"**Customer Summary**\n\n"
                f"- Total customers: {total}\n"
                f"- Active customers: {active}\n"
                f"- Inactive customers: {inactive}"
            )

    # --------------------------------------------------------
    # ORDERS
    # --------------------------------------------------------

    elif intent == "orders":

        total = db.query(Order).count()

        answer = (
            f"There are **{total} orders** in the database."
        )

    # --------------------------------------------------------
    # PRODUCTS
    # --------------------------------------------------------

    elif intent == "products":

        total = db.query(Product).count()

        active = (
            db.query(Product)
            .filter(Product.is_active.is_(True))
            .count()
        )

        inactive = (
            db.query(Product)
            .filter(Product.is_active.is_(False))
            .count()
        )

        if re.search(r"\binactive\b", q):
            answer = f"There are **{inactive} inactive products**."

        elif re.search(r"\bactive\b", q):
            answer = f"There are **{active} active products**."

        else:
            answer = (
                f"**Product Summary**\n\n"
                f"- Total products: {total}\n"
                f"- Active products: {active}\n"
                f"- Inactive products: {inactive}"
            )

    # --------------------------------------------------------
    # PAYMENTS
    # --------------------------------------------------------

    elif intent == "payments":

        total = db.query(Payment).count()

        answer = (
            f"There are **{total} payment records** in the database."
        )

    # --------------------------------------------------------
    # DELIVERIES
    # --------------------------------------------------------

    elif intent == "deliveries":

        total = db.query(Delivery).count()

        answer = (
            f"There are **{total} delivery records** in the database."
        )

    # --------------------------------------------------------
    # SUPPORT TICKETS
    # --------------------------------------------------------

    elif intent == "support_tickets":

        total = db.query(SupportTicket).count()

        answer = (
            f"There are **{total} support tickets** in the database."
        )

    else:
        return None

    return {
        "answer": answer,
        "sources": [],
        "intent": intent,
        "source_type": "postgresql",
    }


# ============================================================
# ADMIN QUESTION SERVICE
# ============================================================

def answer_admin_question(
    question: str,
    db: Session,
    top_k: int = 5,
    document_id: str | None = None,
    conversation_history: str = "",
    admin_user_id: str | None = None,
):
    """
    Admin-only AI service.

    PostgreSQL:
    - Complete customer details
    - Customers who ordered a particular product
    - Customer counts
    - Order counts
    - Product counts
    - Payment counts
    - Delivery counts
    - Support ticket counts

    Agentic RAG / ChromaDB:
    - Company policies
    - Uploaded documents
    - Knowledge base questions

    Access must be protected by require_admin in the API route.
    """

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    question = question.strip()

    conversational_answer = answer_basic_conversation(question, role="admin")
    if conversational_answer:
        return {
            "answer": conversational_answer,
            "sources": [],
            "source_type": "conversation",
        }

    contextual_customer_answer = answer_admin_purchase_customer_followup(
        db=db,
        question=question,
        conversation_history=conversation_history,
    )
    if contextual_customer_answer:
        return {
            "answer": contextual_customer_answer,
            "sources": [],
            "intent": "customer_purchase_followup",
            "source_type": "postgresql",
        }

    contextual_count_answer = answer_admin_customer_count_followup(
        db=db,
        question=question,
        conversation_history=conversation_history,
    )
    if contextual_count_answer:
        return {
            "answer": contextual_count_answer,
            "sources": [],
            "intent": "customer_count_followup",
            "source_type": "postgresql",
        }

    contextual_order_answer = answer_admin_customer_order_followup(
        db=db,
        question=question,
        conversation_history=conversation_history,
    )
    if contextual_order_answer:
        return {
            "answer": contextual_order_answer,
            "sources": [],
            "intent": "customer_order_followup",
            "source_type": "postgresql",
        }

    database_result = answer_admin_database_question(
        db=db,
        question=question,
    )

    if database_result is not None:
        return database_result

    if not requires_knowledge_base(question):
        return {
            "answer": generate_general_response(
                question=question,
                conversation_history=conversation_history,
                role="admin",
            ),
            "sources": [],
            "source_type": "conversation",
        }

    return run_agentic_rag(
        question=question,
        top_k=top_k,
        document_id=document_id,
        conversation_history=conversation_history,
        role="admin",
        user_id=admin_user_id,
    )


# ============================================================
# CUSTOMER QUESTION SERVICE
# ============================================================

def answer_customer_question(
    user_id: str,
    question: str,
):
    """
    Customer-only AI service.

    Uses PostgreSQL customer records only.
    Does not access ChromaDB or admin documents.
    The user_id must come from the authenticated JWT user.
    """

    if not user_id:
        raise ValueError("Authenticated user ID is required.")

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    return answer_customer_from_database(
        user_id=user_id,
        question=question.strip(),
    )
