import json

from backend.database import SessionLocal
from backend.models import DocumentChunk


# --------------------------------------------------
# METADATA BUILDER
# --------------------------------------------------

def _build_metadatas(
    chunks,
    document_id,
    access_scope,
    target_user_id,
    uploaded_by_user_id,
):

    metadatas = []

    for chunk in chunks:
        metadatas.append({
            "document_id": document_id,
            "chunk_number": int(chunk["chunk_number"]),
            "chunk_id": chunk["chunk_id"],
            "filename": chunk["filename"],
            "page_number": (
                int(chunk["page_number"])
                if chunk.get("page_number") is not None
                else -1
            ),
            **({"row_number": int(chunk["row_number"])} if chunk.get("row_number") is not None else {}),
            **({"sheet_name": chunk["sheet_name"]} if chunk.get("sheet_name") else {}),
            **({"slide_number": int(chunk["slide_number"])} if chunk.get("slide_number") is not None else {}),
            "access_scope": access_scope,
            "uploaded_by_user_id": uploaded_by_user_id or "",
            # Chroma rejects None in metadata — use "" for company_policy
            "target_user_id": target_user_id if target_user_id else "",
        })

    return metadatas


# --------------------------------------------------
# STORE
# --------------------------------------------------

def store_chunks(
    chunks,
    embeddings,
    document_id,
    access_scope="company_policy",
    target_user_id=None,
    uploaded_by_user_id=None,
):

    if not chunks:
        return 0

    metadatas = _build_metadatas(
        chunks,
        document_id,
        access_scope,
        target_user_id,
        uploaded_by_user_id,
    )

    embedding_list = [
        embedding.tolist() if hasattr(embedding, "tolist") else list(embedding)
        for embedding in embeddings
    ]
    # SQL is the durable source of truth. Render's free filesystem is
    # ephemeral, so document content and vectors must live in the database.
    db = SessionLocal()
    try:
        db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).delete(synchronize_session=False)
        records = []
        for index, chunk in enumerate(chunks):
            records.append(DocumentChunk(
                id=f"{document_id}_chunk_{chunk['chunk_number']}",
                document_id=document_id,
                chunk_number=int(chunk["chunk_number"]),
                text=chunk["text"],
                metadata_json=json.dumps(metadatas[index]),
                embedding_json=json.dumps(embedding_list[index]),
                access_scope=access_scope,
                target_user_id=target_user_id,
                uploaded_by_user_id=str(uploaded_by_user_id) if uploaded_by_user_id else None,
            ))
        db.add_all(records)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return len(chunks)


def replace_document_vectors(
    chunks,
    embeddings,
    document_id,
    access_scope="company_policy",
    target_user_id=None,
    uploaded_by_user_id=None,
):

    delete_document_vectors(document_id)

    return store_chunks(
        chunks,
        embeddings,
        document_id,
        access_scope=access_scope,
        target_user_id=target_user_id,
        uploaded_by_user_id=uploaded_by_user_id,
    )


def delete_document_vectors(document_id):
    db = SessionLocal()
    try:
        deleted = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).delete(synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return deleted


def update_document_owner_metadata(document_id, uploaded_by_user_id):
    db = SessionLocal()
    try:
        records = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).all()
        for record in records:
            metadata = json.loads(record.metadata_json or "{}")
            metadata["uploaded_by_user_id"] = uploaded_by_user_id
            record.uploaded_by_user_id = uploaded_by_user_id
            record.metadata_json = json.dumps(metadata)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return len(records)


def get_collection_count():
    db = SessionLocal()
    try:
        return db.query(DocumentChunk).count()
    finally:
        db.close()
