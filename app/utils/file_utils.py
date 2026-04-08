from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from pypdf import PdfReader

from app.schemas.document import InputDocument


def build_text_documents(texts: list[str]) -> list[InputDocument]:
    documents: list[InputDocument] = []
    for index, text in enumerate(texts, start=1):
        documents.append(
            InputDocument(
                document_id=f"doc_{index}",
                source_name=f"text_input_{index}.txt",
                text=text.strip(),
            )
        )
    return documents


async def build_file_documents(files: list[UploadFile], start_index: int = 1) -> list[InputDocument]:
    documents: list[InputDocument] = []
    for offset, file in enumerate(files, start=start_index):
        text = await extract_text_from_upload(file)
        documents.append(
            InputDocument(
                document_id=f"doc_{offset}",
                source_name=file.filename or f"upload_{offset}",
                text=text,
            )
        )
    return documents


async def extract_text_from_upload(file: UploadFile) -> str:
    suffix = Path(file.filename or "").suffix.lower()
    data = await file.read()

    if suffix == ".pdf":
        return extract_text_from_pdf_bytes(data)
    if suffix == ".docx":
        return extract_text_from_docx_bytes(data)
    if suffix == ".doc":
        raise ValueError("Legacy .doc files are not supported yet. Please upload .docx, .pdf, or .txt.")

    try:
        return data.decode("utf-8").strip()
    except UnicodeDecodeError:
        return data.decode("latin-1", errors="ignore").strip()


def extract_text_from_pdf_bytes(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()


def extract_text_from_docx_bytes(data: bytes) -> str:
    try:
        from docx import Document as DocxDocument
    except ImportError as exc:
        raise ValueError(
            "DOCX support requires python-docx. Install dependencies from requirements.txt and try again."
        ) from exc

    document = DocxDocument(BytesIO(data))
    paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    return "\n".join(paragraphs).strip()
