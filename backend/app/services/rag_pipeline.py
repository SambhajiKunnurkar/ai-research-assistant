import logging
from typing import Optional
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from app.core.config import settings
from app.services.vector_store import retrieve_relevant_chunks
from app.schemas.chat import StructuredAnswer, ChatResponse

logger = logging.getLogger(__name__)

RAG_SYSTEM_PROMPT = """You are an expert AI Research Assistant.
Answer the user's question strictly using the provided document context.

Rules:
1. Base your answer ONLY on the retrieved context below. If the context does not contain enough information, clearly state that in "answer" and set "confidence" below 30.
2. Cite the exact page numbers from the context metadata in "source_pages" (as unique integers).
3. Provide a crisp 1-2 sentence takeaway in "summary".
4. Extract 3 to 6 relevant keywords in "keywords".
5. Return valid structured output matching the schema."""

RAG_HUMAN_PROMPT = """Retrieved Document Context:
{context}

User Question:
{question}"""


def ask_question_rag(
    user_id: int, question: str, document_id: Optional[int] = None
) -> ChatResponse:
    docs = retrieve_relevant_chunks(
        user_id=user_id, query=question, document_id=document_id, k=5
    )

    if not docs:
        return ChatResponse(
            question=question,
            answer="No relevant document context was found. Please upload a PDF or image document first, or try rephrasing your question.",
            summary="No matching context found in uploaded documents.",
            confidence=0,
            source_pages=[],
            keywords=[],
            sources=[],
        )

    # Format retrieved chunks with filename and page metadata
    context_blocks = []
    source_filenames = set()
    for idx, doc in enumerate(docs, start=1):
        fname = doc.metadata.get("filename", "Unknown")
        page = doc.metadata.get("page", 1)
        source_filenames.add(fname)
        context_blocks.append(f"[Excerpt {idx} | File: {fname} | Page: {page}]\n{doc.page_content}")

    formatted_context = "\n\n---\n\n".join(context_blocks)

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", RAG_SYSTEM_PROMPT),
            ("human", RAG_HUMAN_PROMPT),
        ]
    )

    llm = ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.2,
    )

    # Enforce structured JSON matching StructuredAnswer
    structured_llm = llm.with_structured_output(StructuredAnswer)
    chain = prompt | structured_llm

    result: StructuredAnswer = chain.invoke(
        {"context": formatted_context, "question": question}
    )

    return ChatResponse(
        question=question,
        answer=result.answer,
        summary=result.summary,
        confidence=result.confidence,
        source_pages=sorted(list(set(result.source_pages))),
        keywords=result.keywords,
        sources=sorted(list(source_filenames)),
    )