import re
import math
import json
from difflib import get_close_matches
from collections import Counter
from sqlalchemy import or_

from backend.services.embedding_service import generate_query_embedding
from backend.database import SessionLocal
from backend.models import DocumentChunk


SEMANTIC_WEIGHT = 0.60
TFIDF_WEIGHT = 0.40

DEFAULT_TOP_K = 5
MAX_CANDIDATES = 30
NEIGHBOR_SCORE_FACTOR = 0.75
QUERY_STOP_WORDS = {
    "about", "after", "again", "also", "and", "are", "because", "before",
    "being", "between", "could", "does", "from", "have", "here", "into",
    "just", "more", "most", "much", "please", "should", "some", "such",
    "tell", "than", "that", "their", "there", "these", "they", "this",
    "those", "through", "under", "very", "what", "when", "where", "which",
    "while", "with", "would", "your", "he", "she", "it", "his", "her",
    "him", "them", "who", "did", "does", "do", "is", "was", "were",
    "are", "the", "a", "an", "i", "me", "my",
}


def build_access_filter(role, user_id, document_id=None):

    clauses = []

    if role == "customer":
        if not user_id:
            raise ValueError("user_id is required for customer access")

        clauses.append({
            "$or": [
                {"$and": [
                    {"access_scope": "user_data"},
                    {"target_user_id": user_id},
                ]},
                {"access_scope": "shared"},
            ]
        })

    elif role == "admin":
        if not user_id:
            raise ValueError("user_id is required for admin document access")

        clauses.append({
            "$or": [
                {"uploaded_by_user_id": user_id},
                {"access_scope": "shared"},
            ]
        })

    else:
        raise ValueError(f"Unknown role: {role}")

    if document_id:
        clauses.append({"document_id": document_id})

    if not clauses:
        return None

    if len(clauses) == 1:
        return clauses[0]

    return {"$and": clauses}


def normalize_text(text):
    text = text.lower()
    text = re.sub(r"[^a-z0-9+#.\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_term(term):
    """Normalize simple singular/plural variants for keyword scoring."""
    if len(term) > 5 and term.endswith("ies"):
        return term[:-3] + "y"
    if len(term) > 4 and term.endswith("s") and not term.endswith("ss"):
        return term[:-1]
    return term


def calculate_tfidf_scores(question, documents):
    if not documents:
        return []

    def terms(text):
        words = [
            normalize_term(word)
            for word in re.findall(r"\b[a-z0-9+#.]+\b", normalize_text(text))
        ]
        unigrams = words
        bigrams = [f"{left} {right}" for left, right in zip(words, words[1:])]
        return unigrams + bigrams

    document_terms = [terms(document) for document in documents]
    question_counts = Counter(terms(question))
    if not question_counts:
        return [0.0] * len(documents)

    document_frequencies = Counter()
    for tokens in document_terms:
        document_frequencies.update(set(tokens))

    document_count = len(documents)
    idf = {
        term: math.log((1 + document_count) / (1 + frequency)) + 1.0
        for term, frequency in document_frequencies.items()
    }
    question_weights = {
        term: (1.0 + math.log(count)) * idf.get(term, 0.0)
        for term, count in question_counts.items()
    }
    question_norm = math.sqrt(sum(weight * weight for weight in question_weights.values()))
    if not question_norm:
        return [0.0] * len(documents)

    scores = []
    for tokens in document_terms:
        term_counts = Counter(tokens)
        document_weights = {
            term: (1.0 + math.log(term_counts[term])) * idf[term]
            for term in set(tokens)
            if term in idf
        }
        document_norm = math.sqrt(
            sum(weight * weight for weight in document_weights.values())
        )
        dot_product = sum(
            question_weights.get(term, 0.0) * weight
            for term, weight in document_weights.items()
        )
        scores.append(
            dot_product / (question_norm * document_norm)
            if document_norm
            else 0.0
        )
    return scores


def calculate_semantic_scores(distances):
    if len(distances) == 0:
        return []
    return [1.0 / (1.0 + max(float(distance), 0.0)) for distance in distances]


def search_documents(
    question,
    top_k=DEFAULT_TOP_K,
    document_id=None,
    role="admin",
    user_id=None,
):

    if top_k <= 0:
        return []

    build_access_filter(role, user_id, document_id)  # validates identity/scope
    db = SessionLocal()
    try:
        query = db.query(DocumentChunk)
        if role == "admin":
            query = query.filter(or_(
                DocumentChunk.uploaded_by_user_id == str(user_id),
                DocumentChunk.access_scope == "shared",
            ))
        elif role == "customer":
            query = query.filter(or_(
                DocumentChunk.access_scope == "shared",
                (
                    (DocumentChunk.access_scope == "user_data")
                    & (DocumentChunk.target_user_id == str(user_id))
                ),
            ))
        else:
            raise ValueError(f"Unknown role: {role}")
        if document_id:
            query = query.filter(DocumentChunk.document_id == document_id)
        rows = query.all()
    finally:
        db.close()

    if not rows:
        print(f"[RETRIEVAL] No persistent chunks for role={role} user_id={user_id}")
        return []

    total_vectors = len(rows)
    document_texts = [row.text for row in rows]

    # Correct a likely one-character spelling error when a strong match exists
    # in the authorized corpus (for example, "nexmart" -> "nexamart").
    vocabulary = set()
    for text in document_texts:
        vocabulary.update(re.findall(r"[a-z0-9]+", text.lower()))
    corrected_words = []
    for word in re.findall(r"[a-z0-9]+|[^a-z0-9]+", question.lower()):
        if (
            word.isalnum()
            and len(word) >= 5
            and word not in QUERY_STOP_WORDS
            and word not in vocabulary
        ):
            matches = get_close_matches(word, vocabulary, n=1, cutoff=0.90)
            corrected_words.append(matches[0] if matches else word)
        else:
            corrected_words.append(word)
    search_question = "".join(corrected_words)

    try:
        query_embedding = generate_query_embedding(search_question)
    except Exception as error:
        print("Query embedding unavailable; using keyword retrieval:", error)
        query_embedding = None

    tfidf_scores = calculate_tfidf_scores(search_question, document_texts)

    candidates = {}

    for i, row in enumerate(rows):
        chunk_id = row.id
        try:
            metadata = json.loads(row.metadata_json or "{}")
        except (TypeError, json.JSONDecodeError):
            metadata = {}
        distance = None
        semantic_score = 0.0
        if query_embedding is not None and row.embedding_json:
            try:
                stored_embedding = json.loads(row.embedding_json)
                distance = sum(
                    (float(left) - float(right)) ** 2
                    for left, right in zip(query_embedding, stored_embedding)
                )
                if len(query_embedding) == len(stored_embedding):
                    semantic_score = 1.0 / (1.0 + max(distance, 0.0))
            except (TypeError, ValueError, json.JSONDecodeError):
                distance = None
        tfidf_score = float(tfidf_scores[i])
        candidates[chunk_id] = {
            "text": row.text,
            "metadata": metadata,
            "distance": distance,
            "semantic_score": semantic_score,
            "tfidf_score": tfidf_score,
            "relevance_score": (
                SEMANTIC_WEIGHT * semantic_score
                + TFIDF_WEIGHT * tfidf_score
            ),
        }

    ranked = sorted(
        candidates.values(),
        key=lambda x: x["relevance_score"],
        reverse=True,
    )

    selected = ranked[: min(total_vectors, max(top_k * 2, 10))]

    chunk_by_position = {
        (row.document_id, row.chunk_number): row
        for row in rows
    }
    row_by_id = {row.id: row for row in rows}
    neighbor_scores = {}
    for item in selected:
        metadata = item["metadata"]
        doc_id = metadata.get("document_id")
        chunk_number = metadata.get("chunk_number")
        if doc_id is None or chunk_number is None:
            continue
        for nearby in (chunk_number - 1, chunk_number + 1):
            if nearby <= 0:
                continue
            neighbor_row = chunk_by_position.get((doc_id, nearby))
            if neighbor_row is None:
                continue
            neighbor_id = neighbor_row.id
            propagated = item["relevance_score"] * NEIGHBOR_SCORE_FACTOR
            neighbor_scores[neighbor_id] = max(
                neighbor_scores.get(neighbor_id, 0.0),
                propagated,
            )

    for chunk_id, score in neighbor_scores.items():
        if chunk_id not in candidates:
            row = row_by_id.get(chunk_id)
            if row is None:
                continue
            try:
                metadata = json.loads(row.metadata_json or "{}")
            except (TypeError, json.JSONDecodeError):
                metadata = {}
            candidates[chunk_id] = {
                "text": row.text,
                "metadata": metadata,
                "distance": None,
                "semantic_score": 0.0,
                "tfidf_score": 0.0,
                "relevance_score": score,
            }

    final = sorted(
        candidates.values(),
        key=lambda x: x["relevance_score"],
        reverse=True,
    )

    print(
        f"[RETRIEVAL] role={role} user_id={user_id} "
        f"total={total_vectors} "
        f"final={len(final[:top_k])}"
    )

    return [
        {
            "text": item["text"],
            "metadata": item["metadata"],
            "distance": item["distance"],
            "relevance_score": item["relevance_score"],
        }
        for item in final[:top_k]
    ]
