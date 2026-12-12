from typing import Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    document_id: Optional[int] = Field(
        None, description="Optional: restrict search to a specific uploaded document ID"
    )


class StructuredAnswer(BaseModel):
    answer: str = Field(description="Detailed, accurate answer grounded in the retrieved document context.")
    summary: str = Field(description="Concise 1-2 sentence summary of the answer.")
    confidence: int = Field(
        ge=0, le=100, description="Confidence score from 0 to 100 based on how well the context supports the answer."
    )
    source_pages: list[int] = Field(
        default_factory=list, description="Sorted list of page numbers from which the answer was derived."
    )
    keywords: list[str] = Field(
        default_factory=list, description="3 to 6 key technical or topical terms from the answer."
    )


class ChatResponse(StructuredAnswer):
    question: str
    sources: list[str] = Field(
        default_factory=list, description="Filenames referenced in generating the answer."
    )