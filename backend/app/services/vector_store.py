import os
import logging
from typing import Optional
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document as LCDocument
from app.core.config import settings

logger = logging.getLogger(__name__)

_embeddings = None


def get_embeddings() -> HuggingFaceEmbeddings:
    global _embeddings
    if _embeddings is None:
        logger.info(f"Loading Hugging Face embedding model: {settings.EMBEDDING_MODEL}")
        _embeddings = HuggingFaceEmbeddings(
            model_name=settings.EMBEDDING_MODEL,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embeddings


def _get_user_index_path(user_id: int) -> str:
    return os.path.join(settings.FAISS_DIR, f"user_{user_id}")


def add_chunks_to_faiss(user_id: int, chunks: list[dict]) -> None:
    """Converts document chunks into embeddings and stores them in the user's FAISS index."""
    if not chunks:
        return

    lc_docs = [
        LCDocument(page_content=chunk["text"], metadata=chunk["metadata"])
        for chunk in chunks
    ]
    embeddings = get_embeddings()
    index_path = _get_user_index_path(user_id)

    if os.path.exists(index_path):
        vector_store = FAISS.load_local(
            index_path, embeddings, allow_dangerous_deserialization=True
        )
        vector_store.add_documents(lc_docs)
    else:
        os.makedirs(settings.FAISS_DIR, exist_ok=True)
        vector_store = FAISS.from_documents(lc_docs, embeddings)

    vector_store.save_local(index_path)
    logger.info(f"Saved {len(lc_docs)} chunks to FAISS index for user {user_id}")


def delete_document_from_faiss(user_id: int, document_id: int) -> None:
    """Removes all vectors belonging to a deleted document from the user's FAISS index."""
    index_path = _get_user_index_path(user_id)
    if not os.path.exists(index_path):
        return

    embeddings = get_embeddings()
    vector_store = FAISS.load_local(
        index_path, embeddings, allow_dangerous_deserialization=True
    )

    ids_to_delete = [
        doc_id
        for doc_id, doc in vector_store.docstore._dict.items()
        if doc.metadata.get("document_id") == document_id
    ]

    if ids_to_delete:
        vector_store.delete(ids_to_delete)
        if len(vector_store.docstore._dict) > 0:
            vector_store.save_local(index_path)
        else:
            # Clean up empty index files
            for fname in os.listdir(index_path):
                os.remove(os.path.join(index_path, fname))
            os.rmdir(index_path)


def retrieve_relevant_chunks(
    user_id: int, query: str, document_id: Optional[int] = None, k: int = 5
) -> list[LCDocument]:
    """Runs similarity search via LangChain Retriever on the user's FAISS vector store."""
    index_path = _get_user_index_path(user_id)
    if not os.path.exists(index_path):
        return []

    embeddings = get_embeddings()
    vector_store = FAISS.load_local(
        index_path, embeddings, allow_dangerous_deserialization=True
    )

    search_kwargs: dict = {"k": k}
    if document_id is not None:
        search_kwargs["filter"] = {"document_id": document_id}

    retriever = vector_store.as_retriever(search_type="similarity", search_kwargs=search_kwargs)
    return retriever.invoke(query)