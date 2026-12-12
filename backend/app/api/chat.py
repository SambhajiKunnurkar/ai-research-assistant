import logging
from fastapi import APIRouter, Depends, HTTPException
from app.models.user import User
from app.schemas.chat import ChatRequest, ChatResponse
from app.api.deps import get_current_user
from app.services.rag_pipeline import ask_question_rag

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["AI Chat & RAG"])


@router.post("", response_model=ChatResponse)
def chat_with_documents(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        return ask_question_rag(
            user_id=current_user.id,
            question=payload.question,
            document_id=payload.document_id,
        )
    except Exception as e:
        logger.exception("RAG pipeline error")
        raise HTTPException(status_code=500, detail=f"AI generation failed: {str(e)}")