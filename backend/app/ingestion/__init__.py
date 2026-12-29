
"""Document ingestion and processing module."""

import logging
import re
from datetime import datetime
from pathlib import Path

import docx
import pandas as pd
import PyPDF2
from sqlalchemy import delete

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Chunk, Document

logger = logging.getLogger(__name__)


def extract_text_from_pdf(file_path: str) -> tuple[str, int]:
    """Extract text from a PDF and return its page count."""

    text_parts = []

    with open(file_path, "rb") as file:
        reader = PyPDF2.PdfReader(file)
        page_count = len(reader.pages)

        for page_number, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
            except Exception:
                logger.exception(
                    "Error extracting PDF page %s from %s",
                    page_number,
                    file_path,
                )

    return "\n".join(text_parts), page_count


def extract_text_from_docx(file_path: str) -> tuple[str, int]:
    """Extract text from a DOCX document."""

    document = docx.Document(file_path)

    paragraphs = [
        paragraph.text
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    ]

    # Include table contents as well as paragraphs.
    for table in document.tables:
        for row in table.rows:
            paragraphs.append(
                " | ".join(cell.text for cell in row.cells)
            )

    return "\n".join(paragraphs), max(1, len(paragraphs))


def extract_text_from_txt(file_path: str) -> tuple[str, int]:
    """Extract text from a TXT file."""

    with open(file_path, "r", encoding="utf-8-sig") as file:
        content = file.read()

    lines = content.splitlines()
    page_count = max(1, (len(lines) + 49) // 50)

    return content, page_count


def extract_text_from_csv(file_path: str) -> tuple[str, int]:
    """Extract CSV contents as text."""

    dataframe = pd.read_csv(file_path)

    return dataframe.to_string(index=False), 1


def extract_text(file_path: str, file_type: str) -> tuple[str, int]:
    """Extract text from supported file types."""

    file_type = file_type.lower().lstrip(".")

    extractors = {
        "pdf": extract_text_from_pdf,
        "docx": extract_text_from_docx,
        "txt": extract_text_from_txt,
        "csv": extract_text_from_csv,
    }

    extractor = extractors.get(file_type)

    if extractor is None:
        raise ValueError(f"Unsupported file type: {file_type}")

    return extractor(file_path)


def clean_text(text: str) -> str:
    """Normalize whitespace while preserving Unicode characters."""

    if not text:
        return ""

    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)

    return text.strip()


def chunk_text(
    text: str,
    chunk_size: int = settings.chunk_size,
    chunk_overlap: int = settings.chunk_overlap,
    document_id: int | None = None,
    page_number: int | None = None,
) -> list[dict]:
    """Split text into overlapping character-based chunks."""

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")

    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError(
            "chunk_overlap must be non-negative and smaller than chunk_size."
        )

    if not text or not text.strip():
        return []

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        # Prefer ending at a word boundary when practical.
        if end < len(text):
            boundary = text.rfind(" ", start, end)

            if boundary > start + chunk_size // 2:
                end = boundary

        content = text[start:end].strip()

        if content:
            chunks.append(
                {
                    "text": content,
                    "start": start,
                    "end": end,
                    "document_id": document_id,
                    "page_number": page_number,
                }
            )

        if end >= len(text):
            break

        next_start = end - chunk_overlap

        if next_start <= start:
            raise RuntimeError("Chunking did not advance.")

        start = next_start

    return chunks


async def process_document(
    document_id: int,
    file_path: str,
    file_type: str,
) -> dict:
    """Extract, chunk, persist, embed, and index a document."""

    logger.info(
        "Starting document processing: document_id=%s",
        document_id,
    )

    db = SessionLocal()

    try:
        document = db.get(Document, document_id)

        if document is None:
            logger.error("Document %s not found", document_id)
            return {
                "status": "failed",
                "error": "Document not found",
            }

        document.status = "Processing"
        db.commit()

        # Validate the uploaded file.
        path = Path(file_path)

        if not path.is_file():
            raise FileNotFoundError(
                f"Uploaded document does not exist: {file_path}"
            )

        # Extract and normalize text.
        extracted_text, page_count = extract_text(
            str(path),
            file_type,
        )

        cleaned_text = clean_text(extracted_text)

        if not cleaned_text:
            raise ValueError(
                "No extractable text found in the uploaded document."
            )

        # Create chunks.
        chunks_data = chunk_text(
            text=cleaned_text,
            document_id=document_id,
            page_number=None,
        )

        if not chunks_data:
            raise ValueError("Document produced no text chunks.")

        # Remove previous chunks for this document before rebuilding.
        # This makes database chunk creation repeatable on retries.
        db.execute(
            delete(Chunk).where(
                Chunk.document_id == document_id
            )
        )

        document.page_count = page_count
        document.doc_metadata = {
            **(document.doc_metadata or {}),
            "extracted_at": datetime.now().astimezone().isoformat(),
            "extraction_file_type": file_type.lower(),
            "chunk_count": len(chunks_data),
            "embedding_model": settings.embedding_model,
        }

        for index, chunk_data in enumerate(chunks_data):
            chunk = Chunk(
                document_id=document_id,
                content=chunk_data["text"],
                chunk_index=index,
                char_start=chunk_data["start"],
                char_end=chunk_data["end"],
                page_number=chunk_data["page_number"],
                doc_metadata={
                    "chunk_size": len(chunk_data["text"]),
                    "char_start": chunk_data["start"],
                    "char_end": chunk_data["end"],
                },
            )

            db.add(chunk)

        # Persist chunks before indexing so Qdrant indexing can retrieve them.
        db.commit()

        logger.info(
            "Persisted %s chunks for document %s",
            len(chunks_data),
            document_id,
        )

        # Import here to avoid unnecessary pipeline initialization
        # when the ingestion module is imported by unrelated API routes.
        from app.rag.pipeline import RAGPipeline

        pipeline = RAGPipeline(db)

        try:
            indexing_result = await pipeline.process_and_store(document_id)
        finally:
            pipeline.close()

        if indexing_result.get("status") != "completed":
            raise RuntimeError(
                "Document indexing did not complete successfully: "
                f"{indexing_result}"
            )

        # Mark completed only after successful Qdrant indexing.
        document = db.get(Document, document_id)

        if document is None:
            raise RuntimeError(
                "Document disappeared after indexing."
            )

        document.status = "Completed"
        db.commit()

        logger.info(
            "Document %s completed successfully: %s chunks",
            document_id,
            len(chunks_data),
        )

        return {
            "status": "completed",
            "chunks_created": len(chunks_data),
            "chunks_indexed": indexing_result["chunks_processed"],
            "page_count": page_count,
            "collection_name": indexing_result["collection_name"],
        }

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Error processing document %s",
            document_id,
        )

        try:
            document = db.get(Document, document_id)

            if document is not None:
                document.status = "Failed"
                db.commit()

        except Exception:
            db.rollback()
            logger.exception(
                "Could not update failure status for document %s",
                document_id,
            )

        return {
            "status": "failed",
            "error": str(exc),
        }

    finally:
        db.close()
