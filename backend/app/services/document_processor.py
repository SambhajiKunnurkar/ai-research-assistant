import os
import logging
import pdfplumber
import easyocr
from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)

# Lazy-load EasyOCR reader so startup stays fast and only loads when an image is uploaded
_ocr_reader = None


def get_ocr_reader() -> easyocr.Reader:
    global _ocr_reader
    if _ocr_reader is None:
        logger.info("Initializing EasyOCR reader...")
        _ocr_reader = easyocr.Reader(["en"], gpu=False)
    return _ocr_reader


def extract_text_by_page(filepath: str) -> list[dict]:
    """
    Extracts text from a PDF or image file.
    Returns a list of dicts: [{"page": 1, "text": "..."}]
    """
    ext = os.path.splitext(filepath)[1].lower()
    pages_data = []

    if ext == ".pdf":
        with pdfplumber.open(filepath) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                if text.strip():
                    pages_data.append({"page": idx, "text": text.strip()})
    elif ext in {".png", ".jpg", ".jpeg"}:
        reader = get_ocr_reader()
        results = reader.readtext(filepath, detail=0)
        extracted_text = "\n".join(results).strip()
        if extracted_text:
            pages_data.append({"page": 1, "text": extracted_text})
    else:
        raise ValueError(f"Unsupported file format: {ext}")

    return pages_data


def create_document_chunks(
    pages_data: list[dict],
    document_id: int,
    user_id: int,
    filename: str,
) -> tuple[list[dict], str]:
    """
    Splits extracted page text into overlapping chunks while preserving page metadata.
    Returns (chunks_list, full_combined_text).
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks = []
    full_text_parts = []

    for item in pages_data:
        page_num = item["page"]
        page_text = item["text"]
        full_text_parts.append(f"[Page {page_num}]\n{page_text}")

        split_texts = splitter.split_text(page_text)
        for chunk_text in split_texts:
            chunks.append(
                {
                    "text": chunk_text,
                    "metadata": {
                        "document_id": document_id,
                        "user_id": user_id,
                        "filename": filename,
                        "page": page_num,
                    },
                }
            )

    return chunks, "\n\n".join(full_text_parts)