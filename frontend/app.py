import os

import streamlit as st
import requests
import html
from datetime import datetime


# ============================================================
# CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="NexaMart AI Support",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
API_TIMEOUT = 30
AI_TIMEOUT = 300
UPLOAD_TIMEOUT = 300

OUT_OF_CONTEXT_MESSAGE = (
    "I'm sorry, but I couldn't find information related to your "
    "request within the information you're authorized to access. "
    "I can only help with your own account and order-related queries."
)


# ============================================================
# STYLING
# ============================================================

st.html("""
<style>
    :root {
        --ink: #14213d;
        --muted: #64748b;
        --brand: #0f766e;
        --brand-dark: #115e59;
        --line: #e4eaf2;
        --surface: #ffffff;
    }

    .stApp {
        background:
            radial-gradient(ellipse at 80% 0%, rgba(20, 184, 166, .08), transparent 34rem),
            #f4f7fb;
        color: var(--ink);
    }

    .block-container {
        padding-top: 2.25rem;
        padding-bottom: 3rem;
        max-width: 1180px;
    }

    .hero {
        position: relative;
        overflow: hidden;
        background: linear-gradient(118deg, #10213f 0%, #173d59 56%, #0f766e 115%);
        padding: clamp(30px, 5vw, 58px);
        border-radius: 28px;
        color: white;
        margin-bottom: 34px;
        box-shadow: 0 24px 60px rgba(17, 43, 70, .18);
    }

    .hero::after {
        content: "";
        position: absolute;
        width: 330px;
        height: 330px;
        right: -95px;
        top: -155px;
        border: 1px solid rgba(255,255,255,.16);
        border-radius: 50%;
        box-shadow: 0 0 0 35px rgba(255,255,255,.035), 0 0 0 75px rgba(255,255,255,.025);
        pointer-events: none;
    }

    .hero .eyebrow {
        color: #a7f3d0;
        font-size: 12px;
        font-weight: 750;
        letter-spacing: .16em;
        text-transform: uppercase;
        margin-bottom: 14px;
    }

    .eyebrow {
        color: var(--brand);
        font-size: 12px;
        font-weight: 750;
        letter-spacing: .16em;
        text-transform: uppercase;
        margin-bottom: 8px;
    }

    .hero h1 {
        color: white;
        font-size: clamp(34px, 5vw, 52px);
        line-height: 1.08;
        letter-spacing: -.04em;
        margin: 0 0 14px;
    }

    .hero p {
        color: #d5e7ef;
        font-size: 17px;
        max-width: 650px;
        line-height: 1.65;
        margin: 0;
    }

    .hero .hero-points {
        display: flex;
        flex-wrap: wrap;
        gap: 9px;
        margin-top: 25px;
    }

    .hero .hero-points span {
        border: 1px solid rgba(255,255,255,.2);
        background: rgba(255,255,255,.08);
        color: #ecfeff;
        border-radius: 999px;
        padding: 7px 12px;
        font-size: 12px;
        font-weight: 600;
    }

    .muted {
        color: var(--muted);
        font-size: 14px;
    }

    .login-card {
        background: var(--surface);
        padding: 30px;
        border-radius: 22px;
        border: 1px solid var(--line);
        box-shadow: 0 16px 40px rgba(20, 33, 61, .07);
    }

    div.stButton > button {
        border-radius: 12px;
        font-weight: 600;
        min-height: 44px;
        border: 1px solid #dce5ed;
        transition: transform .16s ease, box-shadow .16s ease, background .16s ease;
    }

    div.stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 7px 18px rgba(20, 33, 61, .10);
        border-color: #99c7c2;
    }

    div.stButton > button[kind="primary"],
    div[data-testid="stFormSubmitButton"] > button {
        background: linear-gradient(135deg, #0f766e, #0b625c);
        border: 0;
        color: white;
    }

    div.stButton > button[kind="primary"]:hover,
    div[data-testid="stFormSubmitButton"] > button:hover {
        background: #115e59;
        color: white;
    }

    [data-testid="stVerticalBlockBorderWrapper"] {
        background: rgba(255,255,255,.9);
        border: 1px solid var(--line) !important;
        border-radius: 20px !important;
        box-shadow: 0 10px 28px rgba(20, 33, 61, .045);
    }

    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stNumberInput"] input,
    [data-testid="stSelectbox"] [data-baseweb="select"] > div {
        border-radius: 11px;
        border-color: #dbe4ec;
        background: #fff;
    }

    [data-testid="stTextInput"] input:focus,
    [data-testid="stTextArea"] textarea:focus {
        border-color: #0f766e;
        box-shadow: 0 0 0 3px rgba(15,118,110,.12);
    }

    [data-testid="stChatMessage"] {
        border: 1px solid #e5ebf1;
        border-radius: 18px;
        background: #fff;
        padding: 1rem 1.15rem;
        margin: .65rem 0;
        box-shadow: 0 7px 20px rgba(20, 33, 61, .045);
    }

    [data-testid="stChatInput"] {
        border: 1px solid #dbe4ec;
        border-radius: 18px;
        background: white;
        box-shadow: 0 12px 30px rgba(20, 33, 61, .09);
    }

    [data-testid="stChatInput"] textarea {
        padding-top: 14px;
    }

    [data-testid="stFileUploaderDropzone"] {
        background: #f6fbfb;
        border: 1px dashed #9bc9c4;
        border-radius: 16px;
    }

    [data-testid="stExpander"] {
        border: 1px solid var(--line);
        border-radius: 15px;
        background: white;
    }

    .assistant-banner {
        background: linear-gradient(100deg, #e9f7f5, #f3fafb);
        border: 1px solid #d4ebe7;
        border-radius: 16px;
        padding: 14px 18px;
        color: #315b61;
        font-size: 14px;
        margin: 14px 0 22px;
    }

    .assistant-banner strong {
        color: #115e59;
    }

    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #10213f 0%, #142d48 100%);
        border-right: 1px solid rgba(255,255,255,.08);
    }

    section[data-testid="stSidebar"] * {
        color: #e6eef7;
    }

    section[data-testid="stSidebar"] [data-testid="stRadio"] label {
        border-radius: 10px;
        padding: 5px 7px;
    }

    section[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
        background: rgba(255,255,255,.08);
    }

    section[data-testid="stSidebar"] div.stButton > button {
        background: rgba(255,255,255,.08);
        border-color: rgba(255,255,255,.18);
        color: white;
    }

    section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] {
        background: rgba(255,255,255,.07);
        border-color: rgba(255,255,255,.13) !important;
        box-shadow: none;
    }

    section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] * {
        color: #e6eef7;
    }

    [data-testid="stAlert"] {
        border-radius: 14px;
    }

    [data-testid="stForm"] {
        background: white;
        border: 1px solid var(--line);
        border-radius: 20px;
        padding: 1.4rem 1.5rem 1.1rem;
        box-shadow: 0 12px 32px rgba(20, 33, 61, .055);
    }

    h1, h2, h3 {
        color: var(--ink);
        letter-spacing: -.025em;
    }

    @media (max-width: 700px) {
        .block-container { padding: 1.1rem 1rem 2rem; }
        .hero { border-radius: 20px; }
        [data-testid="stChatMessage"] { padding: .8rem; }
    }
</style>
""")


# ============================================================
# SESSION STATE
# ============================================================

DEFAULTS = {
    "token": None,
    "user": None,
    "role": None,
    "page": "home",

    "admin_conversation_id": None,
    "admin_messages": [],

    "customer_conversation_id": None,
    "customer_messages": [],

    "uploaded_document": None,

    "last_api_error": None,
    "last_api_debug": None
}


def initialize_session():
    for key, value in DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value


initialize_session()


# ============================================================
# COMMON HELPERS
# ============================================================

def headers(token=None):
    active_token = token or st.session_state.token

    return {
        "Authorization": f"Bearer {active_token}"
    }


def api_error(response):
    try:
        data = response.json()
        detail = data.get("detail", data)
    except Exception:
        detail = response.text

    error_message = (
        f"API Error ({response.status_code}): {detail}"
    )

    st.session_state.last_api_error = error_message

    print("\n========== FRONTEND API ERROR ==========")
    print(error_message)

    st.error(error_message)


def normalize_list(data):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in [
            "items",
            "results",
            "conversations",
            "messages",
            "history",
            "data",
            "documents"
        ]:
            if isinstance(data.get(key), list):
                return data[key]

    return []


def go_to(page):
    st.session_state.page = page
    st.rerun()


def logout():
    st.session_state.clear()

    for key, value in DEFAULTS.items():
        st.session_state[key] = value


def current_user_name():
    user = st.session_state.user or {}

    return (
        user.get("full_name")
        or user.get("username")
        or user.get("email")
        or "User"
    )


# ============================================================
# AUTHENTICATION
# ============================================================

def authenticate(email, password, expected_role):
    try:
        response = requests.post(
            f"{API_URL}/auth/login",
            json={
                "email": email,
                "password": password
            },
            timeout=API_TIMEOUT
        )

        if response.status_code != 200:
            api_error(response)
            return

        token = response.json().get("access_token")

        if not token:
            st.error("Login response did not contain an access token.")
            return

        user_response = requests.get(
            f"{API_URL}/auth/me",
            headers=headers(token),
            timeout=API_TIMEOUT
        )

        if user_response.status_code != 200:
            api_error(user_response)
            return

        user = user_response.json()

        if user.get("role") != expected_role:
            st.error(
                f"This account does not have {expected_role} access."
            )
            return

        st.session_state.token = token
        st.session_state.user = user
        st.session_state.role = expected_role

        st.session_state.admin_conversation_id = None
        st.session_state.admin_messages = []

        st.session_state.customer_conversation_id = None
        st.session_state.customer_messages = []

        st.session_state.uploaded_document = None
        st.session_state.page = "dashboard"

        st.rerun()

    except requests.RequestException as error:
        st.error(f"Unable to connect to backend: {error}")


def verify_session():
    if not st.session_state.token:
        return False

    try:
        response = requests.get(
            f"{API_URL}/auth/me",
            headers=headers(),
            timeout=API_TIMEOUT
        )

        if response.status_code == 200:
            user = response.json()
            role = user.get("role")

            if role not in ["admin", "customer"]:
                return False

            st.session_state.user = user
            st.session_state.role = role

            return True

        return False

    except requests.RequestException:
        st.error("Unable to connect to the backend.")
        return False


# ============================================================
# CUSTOMER SIGNUP
# ============================================================

def show_signup():
    st.markdown('<div class="eyebrow">Welcome to NexaMart</div>', unsafe_allow_html=True)
    st.title("Create your account")
    st.caption("A few details help us personalize your customer support.")

    with st.form("signup_form"):
        full_name = st.text_input("Full Name")
        username = st.text_input("Username")
        email = st.text_input("Email Address")
        phone = st.text_input("Phone Number")
        password = st.text_input("Password", type="password")
        confirm_password = st.text_input(
            "Confirm Password",
            type="password"
        )

        submitted = st.form_submit_button(
            "Create Account",
            use_container_width=True
        )

    if submitted:
        if not all([
            full_name,
            username,
            email,
            phone,
            password,
            confirm_password
        ]):
            st.warning("Please complete all fields.")

        elif password != confirm_password:
            st.error("Passwords do not match.")

        else:
            try:
                response = requests.post(
                    f"{API_URL}/auth/signup",
                    json={
                        "username": username,
                        "full_name": full_name,
                        "email": email,
                        "phone": phone,
                        "password": password
                    },
                    timeout=API_TIMEOUT
                )

                if response.status_code in [200, 201]:
                    st.success("Account created successfully.")
                    st.info("You can now log in.")
                else:
                    api_error(response)

            except requests.RequestException as error:
                st.error(f"Signup failed: {error}")

    if st.button("Back to Home"):
        go_to("home")


# ============================================================
# LOGIN
# ============================================================

def show_login(role):
    title = "Admin sign in" if role == "admin" else "Customer sign in"

    st.markdown('<div class="eyebrow">NexaMart secure access</div>', unsafe_allow_html=True)
    st.title(title)
    st.caption("Sign in to continue to your workspace.")

    with st.form(f"{role}_login_form"):
        email = st.text_input("Email Address")
        password = st.text_input("Password", type="password")

        submitted = st.form_submit_button(
            "Sign In",
            use_container_width=True
        )

    if submitted:
        if not email or not password:
            st.warning("Enter your email and password.")
        else:
            authenticate(email, password, role)

    if st.button("Back to Home"):
        go_to("home")


# ============================================================
# DOCUMENT UPLOAD
# ============================================================

def upload_document(uploaded_file, access_scope="company_policy", target_user_id=""):
    try:
        response = requests.post(
            f"{API_URL}/documents/upload",
            headers=headers(),
            files={
                "file": (
                    uploaded_file.name,
                    uploaded_file.getvalue(),
                    uploaded_file.type or "application/octet-stream"
                )
            },
            data={
                "access_scope": access_scope,
                "target_user_id": target_user_id,
            },
            timeout=UPLOAD_TIMEOUT
        )

        if response.status_code in [200, 201]:
            return response.json()

        api_error(response)

    except requests.RequestException as error:
        st.error(f"Document upload failed: {error}")

    return None


def show_document_upload():
    st.title("Knowledge Base")
    st.caption(
        "Upload company documents and customer information "
        "for the AI assistant."
    )

    st.info(
        "Uploaded documents become available to the admin assistant. "
        "Customer access must be restricted by the backend retrieval "
        "service to the authenticated customer's own records."
    )

    uploaded_file = st.file_uploader(
        "Select a document",
        type=["pdf", "docx", "txt", "csv", "xlsx", "pptx"],
        help="Supported formats: PDF, DOCX, TXT, CSV, XLSX and PPTX."
    )

    access_scope = st.selectbox(
        "Who can use this document?",
        options=["company_policy", "shared", "user_data"],
        format_func=lambda value: {
            "company_policy": "Uploading admin only",
            "shared": "Admins and customers",
            "user_data": "One customer only",
        }[value],
        help="Choose the narrowest access scope that fits the document.",
    )
    target_user_id = ""
    if access_scope == "user_data":
        target_user_id = st.text_input(
            "Customer user ID",
            help="Find this ID in customer management. Only this customer and admins can retrieve the document.",
        ).strip()

    if uploaded_file:
        st.write(f"**Selected file:** {uploaded_file.name}")
        st.write(
            f"**File size:** {uploaded_file.size / 1024:.2f} KB"
        )

        if st.button(
            "Upload and Process Document",
            type="primary",
            use_container_width=True,
            disabled=(access_scope == "user_data" and not target_user_id),
        ):
            with st.spinner(
                "Uploading document and processing its content..."
            ):
                result = upload_document(uploaded_file, access_scope, target_user_id)

            if result is not None:
                st.session_state.uploaded_document = result
                if result.get("status") == "ready":
                    st.success(
                        f"Indexed and ready to query ({result.get('stored_chunks', 0)} chunks)."
                    )
                else:
                    st.warning("Upload completed, but indexing is not ready yet.")

                st.subheader("Processing Result")
                st.json(result)

    st.divider()

    st.subheader("How document retrieval works")

    st.markdown("""
    1. Admin uploads a document.
    2. The backend extracts the document content.
    3. Content is divided into smaller chunks.
    4. Embeddings are generated and stored in the vector database.
    5. The AI assistant retrieves relevant information when asked.
    """)


# ============================================================
# MANAGE DOCUMENTS
# ============================================================

def get_documents():
    try:
        response = requests.get(
            f"{API_URL}/documents/list",
            headers=headers(),
            timeout=API_TIMEOUT
        )

        if response.status_code == 200:
            return response.json()

        api_error(response)

    except requests.RequestException as error:
        st.error(f"Unable to retrieve documents: {error}")

    return None


def replace_document(document_id, uploaded_file):
    try:
        response = requests.put(
            f"{API_URL}/documents/update/{document_id}",
            headers=headers(),
            files={
                "file": (
                    uploaded_file.name,
                    uploaded_file.getvalue(),
                    uploaded_file.type or "application/octet-stream"
                )
            },
            timeout=UPLOAD_TIMEOUT
        )

        if response.status_code in [200, 201]:
            return True

        api_error(response)

    except requests.RequestException as error:
        st.error(f"Document replacement failed: {error}")

    return False


def remove_document(document_id):
    try:
        response = requests.delete(
            f"{API_URL}/documents/delete/{document_id}",
            headers=headers(),
            timeout=API_TIMEOUT
        )

        if response.status_code in [200, 204]:
            return True

        api_error(response)

    except requests.RequestException as error:
        st.error(f"Document deletion failed: {error}")

    return False


def show_manage_documents():
    st.title("Manage documents")

    st.caption(
        "View, replace, and delete documents uploaded to the knowledge base."
    )

    if st.button("🔄 Refresh Documents"):
        st.rerun()

    documents = get_documents()

    if documents is None:
        st.warning(
            "Unable to load documents. Check whether the backend "
            "document-list endpoint is available."
        )
        return

    payload = documents if isinstance(documents, dict) else {"documents": documents}
    document_items = payload.get("documents", [])
    unassigned_count = payload.get("unassigned_legacy_count", 0)
    if unassigned_count:
        st.warning(
            f"{unassigned_count} legacy document(s) have no uploader assigned and are not available in your private library."
        )
        if st.button("Assign legacy documents to my admin account"):
            try:
                response = requests.post(
                    f"{API_URL}/documents/claim-unowned",
                    headers=headers(),
                    timeout=API_TIMEOUT,
                )
                if response.ok:
                    st.success(response.json().get("message", "Documents assigned."))
                    st.rerun()
                api_error(response)
            except requests.RequestException as error:
                st.error(f"Legacy document assignment failed: {error}")

    if not document_items:
        st.info("No documents found in your accessible library.")
        return

    st.success(f"Accessible documents: {len(document_items)}")

    for index, document in enumerate(document_items, start=1):

        document_id = (
            document.get("id")
            or document.get("document_id")
        )

        filename = (
            document.get("filename")
            or document.get("file_name")
            or document.get("name")
            or f"Document {index}"
        )

        with st.expander(f"📄 {filename}"):

            st.write(f"**Document ID:** {document_id}")

            if document.get("upload_date") or document.get("created_at"):
                st.write(
                    f"**Uploaded:** {document.get('upload_date') or document.get('created_at')}"
                )

            status = document.get("processing_status", document.get("status", "unknown"))
            st.write(f"**Indexing status:** {status}")
            st.write(f"**Indexed chunks:** {document.get('total_chunks', 0)}")
            if document.get("indexed_at"):
                st.write(f"**Ready since:** {document.get('indexed_at')}")
            if document.get("processing_error"):
                st.error(f"Processing error: {document['processing_error']}")

            if not document_id:
                st.warning("Document ID is missing.")
                continue

            st.divider()

            if not document.get("can_manage", True):
                st.info("This shared document is readable, but only its uploading admin can replace or delete it.")
                continue

            st.markdown("**Replace Document**")

            replacement_file = st.file_uploader(
                "Select replacement document",
                type=["pdf", "docx", "txt", "csv", "xlsx", "pptx"],
                key=f"replace_file_{document_id}"
            )

            if replacement_file:
                if st.button(
                    "Replace Document",
                    key=f"replace_button_{document_id}",
                    use_container_width=True
                ):
                    with st.spinner("Replacing document..."):
                        success = replace_document(
                            document_id,
                            replacement_file
                        )

                    if success:
                        st.success("Document replaced successfully.")
                        st.rerun()

            st.divider()

            st.markdown("**Delete Document**")

            confirm_delete = st.checkbox(
                "I confirm that I want to delete this document.",
                key=f"confirm_delete_{document_id}"
            )

            if st.button(
                "🗑️ Delete Document",
                key=f"delete_button_{document_id}",
                disabled=not confirm_delete,
                use_container_width=True
            ):
                with st.spinner("Deleting document..."):
                    success = remove_document(document_id)

                if success:
                    st.success("Document deleted successfully.")
                    st.rerun()


def get_admin_customers(search=""):
    try:
        response = requests.get(
            f"{API_URL}/admin/customers/",
            headers=headers(),
            params={"search": search, "limit": 200, "offset": 0},
            timeout=API_TIMEOUT,
        )
        if response.status_code == 200:
            return response.json()
        api_error(response)
    except requests.RequestException as error:
        st.error(f"Unable to load customer accounts: {error}")
    return None


def delete_admin_customer(customer_id):
    try:
        response = requests.delete(
            f"{API_URL}/admin/customers/{customer_id}",
            headers=headers(),
            timeout=API_TIMEOUT,
        )
        if response.status_code in (200, 204):
            return response.json()
        api_error(response)
    except requests.RequestException as error:
        st.error(f"Customer deletion failed: {error}")
    return None


def show_customer_management():
    st.title("Manage customers")
    st.caption("Review customer accounts and permanently remove an account when needed.")

    search = st.text_input(
        "Search customers",
        placeholder="Name, username, email, or phone",
        key="admin_customer_search",
    ).strip()
    payload = get_admin_customers(search)
    if payload is None:
        st.warning("Unable to load customer accounts. Check the backend connection.")
        return

    customers = payload.get("customers", [])
    st.write(f"**Matching customer accounts:** {payload.get('total', len(customers))}")
    if not customers:
        st.info("No matching customer accounts.")
        return

    st.warning(
        "Deleting an account is permanent. It also removes that customer's addresses, "
        "orders, order items, payment and delivery records, support tickets, chat history, "
        "and customer-specific uploaded documents."
    )

    for customer in customers:
        customer_id = customer.get("customer_id")
        name = customer.get("full_name") or "Unnamed customer"
        username = customer.get("username") or "no username"
        with st.expander(f"{name} · {username}"):
            st.write(f"**Email:** {customer.get('email') or 'Not provided'}")
            st.write(f"**Phone:** {customer.get('phone') or 'Not provided'}")
            st.write(
                f"**Account:** {'Active' if customer.get('is_active') else 'Inactive'}"
            )
            st.write(f"**Customer ID:** {customer_id}")

            confirmed = st.checkbox(
                "I understand this permanently deletes the account and its associated records.",
                key=f"confirm_delete_customer_{customer_id}",
            )
            confirmation_text = st.text_input(
                'Type DELETE to confirm',
                key=f"confirm_delete_customer_text_{customer_id}",
            )
            if st.button(
                "Permanently delete customer",
                type="secondary",
                key=f"delete_customer_{customer_id}",
                disabled=(not confirmed or confirmation_text.strip() != "DELETE"),
            ):
                with st.spinner(f"Deleting {name}'s account and associated records..."):
                    result = delete_admin_customer(customer_id)
                if result:
                    st.success(result.get("message", "Customer account deleted."))
                    st.rerun()


# ============================================================
# AI RESPONSE HELPERS
# ============================================================

def extract_answer(data):
    if not isinstance(data, dict):
        return str(data)

    answer = (
        data.get("answer")
        or data.get("response")
        or data.get("result")
        or data.get("message")
    )

    if isinstance(answer, dict):
        answer = answer.get("answer", str(answer))

    return str(answer or "No answer was returned.")


def extract_sources(data):
    if not isinstance(data, dict):
        return []

    sources = data.get("sources", [])

    return sources if isinstance(sources, list) else []


def extract_conversation_id(data):
    if not isinstance(data, dict):
        return None

    return (
        data.get("conversation_id")
        or data.get("id")
    )


def display_sources(sources):
    if not sources:
        return

    with st.expander("Sources and references"):
        for index, source in enumerate(sources, 1):
            if not isinstance(source, dict):
                st.write(source)
                continue

            filename = source.get(
                "filename",
                source.get("source", "Unknown document")
            )

            page = source.get("page_number", "N/A")
            chunk = source.get("chunk_number", "N/A")
            row = source.get("row_number")
            sheet = source.get("sheet_name")
            slide = source.get("slide_number")

            st.markdown(f"**Source {index}**")

            st.caption(
                f"Document: {html.escape(str(filename))} | "
                f"Page: {html.escape(str(page))} | "
                f"Chunk: {html.escape(str(chunk))}"
                + (f" | Sheet: {html.escape(str(sheet))}" if sheet else "")
                + (f" | Row: {html.escape(str(row))}" if row else "")
                + (f" | Slide: {html.escape(str(slide))}" if slide else "")
            )


def display_messages(messages):
    for message in messages:
        role = message.get("role", "assistant")
        content = message.get("content", "")

        with st.chat_message(
            "user" if role == "user" else "assistant"
        ):
            st.markdown(content)

            if role == "assistant":
                display_sources(message.get("sources", []))


# ============================================================
# AI CHAT REQUESTS WITH DIAGNOSTICS
# ============================================================

def ask_admin(question):
    st.session_state.last_api_error = None
    st.session_state.last_api_debug = None

    print("\n========== STREAMLIT ADMIN REQUEST ==========")
    print("Endpoint:", f"{API_URL}/qa/search")
    print("Question:", question)
    print(
        "Conversation ID:",
        st.session_state.admin_conversation_id
    )

    try:
        response = requests.post(
            f"{API_URL}/qa/search",
            headers=headers(),
            json={
                "question": question,
                "conversation_id": (
                    st.session_state.admin_conversation_id
                )
            },
            timeout=AI_TIMEOUT
        )

        print("\n========== STREAMLIT ADMIN RESPONSE ==========")
        print("Status code:", response.status_code)
        print("Content type:", response.headers.get("content-type"))
        print("Response body:", response.text)

        st.session_state.last_api_debug = {
            "status_code": response.status_code,
            "content_type": response.headers.get("content-type"),
            "response_body": response.text
        }

        if response.status_code != 200:
            api_error(response)
            return None

        try:
            data = response.json()
        except ValueError as error:
            error_message = (
                f"Backend returned HTTP 200, but the response "
                f"was not valid JSON: {error}. "
                f"Response: {response.text[:2000]}"
            )

            st.session_state.last_api_error = error_message
            print(error_message)
            return None

        if isinstance(data, dict):
            print("Response keys:", list(data.keys()))
            print("Answer exists:", bool(data.get("answer")))
            print("Answer length:", len(str(data.get("answer", ""))))

            if data.get("answer"):
                print("Answer received successfully.")
                return data

            error_message = (
                "The backend returned HTTP 200, but its JSON response "
                "does not contain a usable 'answer' field."
            )

            st.session_state.last_api_error = error_message
            print(error_message)

            return data

        error_message = (
            f"Unexpected response format: {type(data).__name__}"
        )

        st.session_state.last_api_error = error_message
        print(error_message)

        return {
            "answer": str(data),
            "sources": []
        }

    except requests.Timeout as error:
        error_message = (
            f"AI request timed out after {AI_TIMEOUT} seconds: {error}"
        )

        st.session_state.last_api_error = error_message
        print(error_message)

    except requests.RequestException as error:
        error_message = f"AI request failed: {error}"

        st.session_state.last_api_error = error_message
        print(error_message)

    except Exception as error:
        error_message = (
            f"Unexpected frontend error: "
            f"{type(error).__name__}: {error}"
        )

        st.session_state.last_api_error = error_message
        print(error_message)

    return None


def ask_customer(question):
    st.session_state.last_api_error = None
    st.session_state.last_api_debug = None

    print("\n========== STREAMLIT CUSTOMER REQUEST ==========")
    print("Endpoint:", f"{API_URL}/qa/customer-search")
    print("Question:", question)

    try:
        response = requests.post(
            f"{API_URL}/qa/customer-search",
            headers=headers(),
            json={
                "question": question,
                "conversation_id": (
                    st.session_state.customer_conversation_id
                )
            },
            timeout=AI_TIMEOUT
        )

        print("\n========== STREAMLIT CUSTOMER RESPONSE ==========")
        print("Status code:", response.status_code)
        print("Response body:", response.text)

        st.session_state.last_api_debug = {
            "status_code": response.status_code,
            "content_type": response.headers.get("content-type"),
            "response_body": response.text
        }

        if response.status_code != 200:
            api_error(response)
            return None

        try:
            data = response.json()
        except ValueError as error:
            error_message = (
                f"Backend returned invalid JSON: {error}. "
                f"Response: {response.text[:2000]}"
            )

            st.session_state.last_api_error = error_message
            print(error_message)
            return None

        if isinstance(data, dict):
            if data.get("answer"):
                return data

            st.session_state.last_api_error = (
                "HTTP 200 received, but the response has no answer field."
            )

            return data

        return {
            "answer": str(data),
            "sources": []
        }

    except requests.Timeout as error:
        error_message = (
            f"Customer AI request timed out after "
            f"{AI_TIMEOUT} seconds: {error}"
        )

        st.session_state.last_api_error = error_message
        print(error_message)

    except requests.RequestException as error:
        error_message = f"Customer assistant request failed: {error}"

        st.session_state.last_api_error = error_message
        print(error_message)

    except Exception as error:
        error_message = (
            f"Unexpected customer frontend error: "
            f"{type(error).__name__}: {error}"
        )

        st.session_state.last_api_error = error_message
        print(error_message)

    return None


# ============================================================
# CONVERSATION HISTORY
# ============================================================

def get_conversations():
    try:
        response = requests.get(
            f"{API_URL}/qa/conversations",
            headers=headers(),
            timeout=API_TIMEOUT
        )

        if response.status_code == 200:
            return normalize_list(response.json())

        api_error(response)

    except requests.RequestException as error:
        st.error(f"Unable to load conversations: {error}")

    return []


def get_history(conversation_id):
    try:
        response = requests.get(
            f"{API_URL}/qa/history/{conversation_id}",
            headers=headers(),
            timeout=API_TIMEOUT
        )

        if response.status_code == 200:
            return response.json()

        api_error(response)

    except requests.RequestException as error:
        st.error(f"Unable to load chat history: {error}")

    return None


def delete_history(conversation_id):
    try:
        response = requests.delete(
            f"{API_URL}/qa/history/{conversation_id}",
            headers=headers(),
            timeout=API_TIMEOUT
        )

        if response.status_code in [200, 204]:
            return True

        api_error(response)

    except requests.RequestException as error:
        st.error(f"Unable to delete conversation: {error}")

    return False


def convert_history(history):
    messages = []

    for item in normalize_list(history):
        if not isinstance(item, dict):
            continue

        question = item.get("question")
        answer = item.get("answer")

        if question:
            messages.append({
                "role": "user",
                "content": str(question),
                "sources": []
            })

        if answer:
            messages.append({
                "role": "assistant",
                "content": str(answer),
                "sources": item.get("sources", [])
            })

    return messages


def show_conversation_history(role):
    st.subheader("Chat History")

    if role == "admin":
        conversation_key = "admin_conversation_id"
        messages_key = "admin_messages"
        prefix = "admin"
    else:
        conversation_key = "customer_conversation_id"
        messages_key = "customer_messages"
        prefix = "customer"

    if st.button(
        "＋ New Conversation",
        key=f"{prefix}_new_chat",
        use_container_width=True
    ):
        st.session_state[conversation_key] = None
        st.session_state[messages_key] = []
        st.rerun()

    conversations = get_conversations()

    if not conversations:
        st.caption("No previous conversations.")
        return

    for index, conversation in enumerate(conversations):
        if not isinstance(conversation, dict):
            continue

        conversation_id = conversation.get("conversation_id")

        if not conversation_id:
            continue

        label = (
            conversation.get("title")
            or conversation.get("last_question")
            or f"Conversation {index + 1}"
        )

        with st.container(border=True):
            if st.button(
                str(label)[:45],
                key=f"{prefix}_history_{conversation_id}",
                use_container_width=True
            ):
                history = get_history(conversation_id)

                if history is not None:
                    st.session_state[conversation_key] = conversation_id
                    st.session_state[messages_key] = convert_history(history)
                    st.rerun()

            if st.button(
                "Delete conversation",
                key=f"{prefix}_delete_{conversation_id}",
                use_container_width=True
            ):
                if delete_history(conversation_id):
                    if (
                        st.session_state[conversation_key]
                        == conversation_id
                    ):
                        st.session_state[conversation_key] = None
                        st.session_state[messages_key] = []

                    st.rerun()


# ============================================================
# CHAT INTERFACE
# ============================================================

def process_chat(role, question):
    if role == "admin":
        messages_key = "admin_messages"
        conversation_key = "admin_conversation_id"
        request_function = ask_admin
    else:
        messages_key = "customer_messages"
        conversation_key = "customer_conversation_id"
        request_function = ask_customer

    st.session_state[messages_key].append({
        "role": "user",
        "content": question,
        "sources": []
    })

    with st.spinner("Searching for relevant information..."):
        result = request_function(question)

    if result is not None:
        st.session_state[conversation_key] = (
            extract_conversation_id(result)
            or st.session_state[conversation_key]
        )

        answer = extract_answer(result)

        st.session_state[messages_key].append({
            "role": "assistant",
            "content": answer,
            "sources": extract_sources(result)
        })

        print("\n========== CHAT MESSAGE SAVED ==========")
        print("Role:", role)
        print("Answer length:", len(answer))

    else:
        error_message = (
            st.session_state.last_api_error
            or "No response was received from the backend."
        )

        st.session_state[messages_key].append({
            "role": "assistant",
            "content": (
                "I couldn't process your request right now. "
                "Please try again.\n\n"
                f"**Diagnostic information:** {error_message}"
            ),
            "sources": []
        })

        print("\n========== CHAT REQUEST FAILED ==========")
        print(error_message)


# ============================================================
# ADMIN CHAT
# ============================================================

def show_admin_chat():
    st.title("NexaMart Admin Assistant")

    st.caption(
        "A smarter way to explore your business data and knowledge base."
    )

    st.markdown(
        '<div class="assistant-banner"><strong>Admin workspace</strong> '
        'Ask about customer records, orders, products, company policies, and uploaded documents.</div>',
        unsafe_allow_html=True,
    )

    display_messages(st.session_state.admin_messages)

    question = st.chat_input(
        "Ask about customers, orders, products, policies, or anything else...",
        key="admin_chat_input"
    )

    if question:
        process_chat("admin", question)
        st.rerun()


# ============================================================
# CUSTOMER CHAT
# ============================================================

def show_customer_chat():
    st.title("NexaMart Support")

    st.caption(
        "Helpful answers for your account, orders, and everyday questions."
    )

    st.markdown(
        '<div class="assistant-banner"><strong>Your private support chat</strong> '
        'The assistant can help with your own account and orders, plus general questions.</div>',
        unsafe_allow_html=True,
    )

    display_messages(st.session_state.customer_messages)

    question = st.chat_input(
        "Ask about your account, orders, or anything else...",
        key="customer_chat_input"
    )

    if question:
        process_chat("customer", question)
        st.rerun()


def get_customer_tickets():
    try:
        response = requests.get(
            f"{API_URL}/customer/support/tickets",
            headers=headers(), timeout=API_TIMEOUT
        )
        if response.status_code == 200:
            return response.json().get("tickets", [])
        api_error(response)
    except requests.RequestException as error:
        st.error(f"Unable to load your support requests: {error}")
    return []


def show_customer_support_center():
    st.title("Help")
    st.caption("Find a quick answer or raise a support request.")

    topics = {
        "Orders and delivery": "Check your order status in chat by asking about your recent order. If tracking looks delayed, include the order number when you contact us.",
        "Payments and refunds": "Check the payment status on your order first. For a charge or refund question, share the order number and a short description in chat or your support request.",
        "Account access": "Make sure you are using the email linked to your account. If you still cannot sign in, use the support request form below.",
        "Product or other issue": "Describe what happened and what you expected. Add the relevant order number if your question is about a purchase."
    }
    topic = st.selectbox("Choose an issue", list(topics), key="support_topic")
    with st.container(border=True):
        st.subheader("Try this first")
        st.write(topics[topic])

    left, right = st.columns([1.15, 0.85])
    with left:
        st.subheader("Raise a support request")
        with st.form("customer_ticket_form", clear_on_submit=True):
            subject = st.text_input("What do you need help with?", max_chars=200)
            description = st.text_area("Tell us a little more", max_chars=5000, height=130)
            priority = st.selectbox("How urgent is it?", ["normal", "high", "low"], format_func=lambda value: value.title())
            submitted = st.form_submit_button("Send support request", type="primary", use_container_width=True)
        if submitted:
            if len(subject.strip()) < 3 or len(description.strip()) < 10:
                st.warning("Please add a short subject and at least 10 characters of detail.")
            else:
                try:
                    response = requests.post(
                        f"{API_URL}/customer/support/tickets",
                        json={"subject": subject.strip(), "description": description.strip(), "priority": priority},
                        headers=headers(), timeout=API_TIMEOUT
                    )
                    if response.status_code == 201:
                        ticket = response.json()
                        st.success(f"Request {ticket['ticket_number']} was sent. You can follow its status here.")
                        st.rerun()
                    else:
                        api_error(response)
                except requests.RequestException as error:
                    st.error(f"Unable to send your support request: {error}")

    with right:
        st.subheader("Your support requests")
        tickets = get_customer_tickets()
        if not tickets:
            st.caption("No support requests yet.")
        for ticket in tickets:
            with st.container(border=True):
                st.markdown(f"**{ticket['ticket_number']} · {ticket['subject']}**")
                st.caption(f"Status: {ticket['status'].replace('_', ' ').title()} · {ticket['priority'].title()}")
                if ticket.get("created_at"):
                    st.caption(f"Submitted {ticket['created_at'][:10]}")


# ============================================================
# HOME PAGE
# ============================================================

def show_home():
    st.markdown("""
    <div class="hero">
        <div class="eyebrow">A better way to get help</div>
        <h1>Welcome to NexaMart</h1>
        <p>
            Find clear answers, explore your business knowledge, and get personal support
            through one friendly AI assistant.
        </p>
        <div class="hero-points">
            <span>Personal support</span>
            <span>Secure by account</span>
            <span>Answers with sources</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.subheader("Choose your workspace")
    st.caption("Sign in to continue to the right NexaMart experience.")

    admin_col, customer_col = st.columns(2)

    with admin_col:
        with st.container(border=True):
            st.subheader("Admin workspace")

            st.write(
                "Manage your knowledge base and get a clear view of customers, orders, products, and policies."
            )

            if st.button(
                "Admin Sign In",
                type="primary",
                use_container_width=True
            ):
                go_to("admin_login")

    with customer_col:
        with st.container(border=True):
            st.subheader("Customer support")

            st.write(
                "Get friendly help with your account and orders, and ask general questions along the way."
            )

            if st.button(
                "Customer Sign In",
                type="primary",
                use_container_width=True
            ):
                go_to("customer_login")

            if st.button(
                "Create Customer Account",
                use_container_width=True
            ):
                go_to("signup")


# ============================================================
# ADMIN PORTAL
# ============================================================

def show_admin_portal():
    with st.sidebar:
        st.title("Admin workspace")

        st.caption(current_user_name())

        st.divider()

        selected = st.radio(
            "Navigation",
            [
                "AI Assistant",
                "Upload Documents",
                "Manage Documents",
                "Manage Customers",
            ],
            key="admin_navigation"
        )

        st.divider()

        show_conversation_history("admin")

        st.divider()

        st.button(
            "Logout",
            key="admin_logout",
            use_container_width=True,
            on_click=logout
        )

    if selected == "AI Assistant":
        show_admin_chat()

    elif selected == "Upload Documents":
        show_document_upload()

    elif selected == "Manage Documents":
        show_manage_documents()

    elif selected == "Manage Customers":
        show_customer_management()


# ============================================================
# CUSTOMER PORTAL
# ============================================================

def show_customer_portal():
    with st.sidebar:
        st.title("Customer support")

        st.caption(current_user_name())

        st.divider()

        if st.session_state.get("customer_page", "chat") == "help":
            if st.button("← Back to support chat", key="customer_back_to_chat", use_container_width=True):
                st.session_state.customer_page = "chat"
                st.rerun()
        elif st.button("Help", key="customer_help_button", use_container_width=True):
            st.session_state.customer_page = "help"
            st.rerun()

        st.divider()

        show_conversation_history("customer")

        st.divider()

        st.button(
            "Logout",
            key="customer_logout",
            use_container_width=True,
            on_click=logout
        )

    if st.session_state.get("customer_page", "chat") == "help":
        show_customer_support_center()
    else:
        show_customer_chat()


# ============================================================
# APPLICATION ROUTER
# ============================================================

def main():
    page = st.session_state.page

    if page == "home":
        show_home()

    elif page == "signup":
        show_signup()

    elif page == "admin_login":
        show_login("admin")

    elif page == "customer_login":
        show_login("customer")

    elif page == "dashboard":
        if not st.session_state.token:
            go_to("home")
            return

        if not verify_session():
            logout()
            st.rerun()
            return

        if st.session_state.role == "admin":
            show_admin_portal()

        elif st.session_state.role == "customer":
            show_customer_portal()

        else:
            logout()
            st.rerun()

    else:
        go_to("home")


if __name__ == "__main__":
    main()
