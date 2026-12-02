from backend.services.cloudflare_ai import run_model


MODEL_NAME = "@cf/meta/llama-3.1-8b-instruct"


def call_ollama(prompt):
    """Compatibility wrapper for the existing RAG workflow."""
    result = run_model(
        MODEL_NAME,
        {
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": 1000,
        },
    )
    response = result.get("response") if isinstance(result, dict) else None
    if not response:
        raise RuntimeError("Cloudflare AI returned an empty chat response")
    return response.strip()


def generate_answer(question, retrieved_chunks, conversation_history="", role="admin"):
    context = "\n\n".join(
        "Source: {filename}{page}{slide}{sheet}{row}\n{content}".format(
            filename=(chunk.get("metadata") or {}).get("filename", "Uploaded document"),
            page=(
                f" (page {(chunk.get('metadata') or {}).get('page_number')})"
                if (chunk.get("metadata") or {}).get("page_number") not in (None, -1)
                else ""
            ),
            slide=(
                f" (slide {(chunk.get('metadata') or {}).get('slide_number')})"
                if (chunk.get("metadata") or {}).get("slide_number") is not None
                else ""
            ),
            sheet=(
                f" (sheet {(chunk.get('metadata') or {}).get('sheet_name')})"
                if (chunk.get("metadata") or {}).get("sheet_name")
                else ""
            ),
            row=(
                f" (row {(chunk.get('metadata') or {}).get('row_number')})"
                if (chunk.get("metadata") or {}).get("row_number") is not None
                else ""
            ),
            content=chunk["text"],
        )
        for chunk in retrieved_chunks
    )

    assistant_name = (
        "NexaMart Admin AI Assistant"
        if role == "admin"
        else "NexaMart Support Assistant"
    )
    customer_style = """
For customer conversations, sound warm, approachable, and attentive, like a
helpful person in a real support conversation. Use plain everyday language and
contractions where natural. Acknowledge frustration or worry briefly when the
customer expresses it, then focus on the next useful step. Keep replies concise,
avoid canned openings, stiff wording, repeated summaries, and unnecessary
bullet lists. Ask one clear follow-up question only when needed. Never claim to
be a human or imply that an action was taken unless it actually was.
""" if role == "customer" else ""
    prompt = f"""
You are the {assistant_name}, a helpful and precise conversational assistant.
{customer_style}

Answer the user's current question using the document context and conversation
history. Use history to resolve short follow-up questions, but treat the current
question as the request to answer. Combine relevant details and do not invent
facts. Cite supporting files in a short Sources line using the filenames in the
context metadata where available. If the context does not contain the answer,
say clearly that you could not find it in the uploaded knowledge base and invite
the user to rephrase or upload the relevant document. Before saying information
is missing, check all supplied passages for matching section headings and
singular/plural variants of the requested topic. If a matching heading has
content beneath it, answer from that content instead of summarizing unrelated
parts of the document.

CONVERSATION HISTORY:
{conversation_history or "No previous conversation."}

DOCUMENT CONTEXT (filename/page metadata may be included):
{context}

USER QUESTION:
{question}

ANSWER:
"""

    return call_ollama(prompt)


def generate_general_response(question, conversation_history="", role="admin"):
    assistant_name = (
        "NexaMart Admin AI Assistant"
        if role == "admin"
        else "NexaMart Support Assistant"
    )
    customer_style = """
For customer conversations, be warm, calm, and attentive, like a helpful person
in a real support conversation. Use everyday language and natural contractions.
Briefly acknowledge the customer's concern when appropriate, then offer a
practical next step. Keep replies concise and avoid canned greetings, robotic
phrasing, repeated summaries, and unnecessary lists. Ask at most one clear
follow-up question when needed. Do not claim to be human or pretend to access
NexaMart systems, personal accounts, or uploaded files.
""" if role == "customer" else ""
    prompt = f"""
You are {assistant_name}, a friendly conversational assistant.
{customer_style}
Respond naturally and directly to the user's current message, using the recent
conversation when it helps. You can answer general questions and help with
brainstorming, explanations, writing, and everyday tasks. Do not claim to have
checked NexaMart systems, personal accounts, or uploaded files unless their
contents are provided. If a question needs private NexaMart information, say
that you can only answer from information this account is authorized to access.

RECENT CONVERSATION:
{conversation_history or "No previous conversation."}

USER:
{question}

ASSISTANT:
"""
    try:
        return call_ollama(prompt)
    except Exception as error:
        print("General chat model error:", type(error).__name__, str(error))
        return (
            "I can help with NexaMart questions and basic conversation, but my "
            "general chat service is temporarily unavailable. Please try again later."
        )
