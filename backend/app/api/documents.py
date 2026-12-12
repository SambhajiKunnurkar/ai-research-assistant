import os
import uuid
import logging
from typing import Optional
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Query
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.database import get_db
from app.models.user import User
from app.models.document import Document
from app.schemas.document import DocumentResponse, DocumentUploadResponse
from app.api.deps import get_current_user
from app.services.document_processor import extract_text_by_page, create_document_chunks
from app.services.vector_store import add_chunks_to_faiss, delete_document_from_faiss

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["Documents"])

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Allowed: PDF, PNG, JPG, JPEG",
        )

    user_upload_dir = os.path.join(settings.UPLOAD_DIR, str(current_user.id))
    os.makedirs(user_upload_dir, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex}_{file.filename}"
    filepath = os.path.join(user_upload_dir, unique_name)

    try:
        contents = await file.read()
        with open(filepath, "wb") as f:
            f.write(contents)

        pages_data = extract_text_by_page(filepath)
        if not pages_data:
            os.remove(filepath)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No readable text could be extracted from the uploaded file.",
            )

        new_doc = Document(
            user_id=current_user.id,
            filename=file.filename,
            filepath=filepath,
        )
        db.add(new_doc)
        db.commit()
        db.refresh(new_doc)

        chunks, full_text = create_document_chunks(
            pages_data=pages_data,
            document_id=new_doc.id,
            user_id=current_user.id,
            filename=new_doc.filename,
        )

        # Store embeddings inside FAISS Vector Store
        add_chunks_to_faiss(user_id=current_user.id, chunks=chunks)

        new_doc.extracted_text = full_text
        db.commit()
        db.refresh(new_doc)

        return {
            "document": new_doc,
            "chunks_created": len(chunks),
            "message": f"Uploaded and indexed '{file.filename}' successfully.",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error uploading/processing document")
        if os.path.exists(filepath):
            os.remove(filepath)
        raise HTTPException(status_code=500, detail=f"Failed to process document: {str(e)}")


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    search: Optional[str] = Query(None, description="Filter documents by filename"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Document).filter(Document.user_id == current_user.id)
    if search:
        query = query.filter(Document.filename.ilike(f"%{search}%"))
    return query.order_by(Document.upload_date.desc()).all()


@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.filepath and os.path.exists(doc.filepath):
        os.remove(doc.filepath)

    delete_document_from_faiss(user_id=current_user.id, document_id=doc.id)

    db.delete(doc)
    db.commit()
    return {"message": f"Document '{doc.filename}' deleted successfully"}