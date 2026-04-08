from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile

from app.config import settings
from app.schemas.document import ProcessResponse, ProcessTextRequest
from app.services.ai_validation_service import AIValidationService
from app.services.document_service import DocumentService
from app.services.openai_service import OpenAIConfigurationError, OpenAIService
from app.services.pipeline_service import PipelineService
from app.services.summary_service import SummaryService
from app.services.validation_service import ValidationService
from app.utils.file_utils import build_file_documents, build_text_documents


router = APIRouter(tags=["documents"])

openai_service = OpenAIService()
pipeline_service = PipelineService(
    document_service=DocumentService(openai_service),
    validation_service=ValidationService(),
    ai_validation_service=AIValidationService(openai_service),
    summary_service=SummaryService(openai_service),
)


@router.post("/process-text", response_model=ProcessResponse)
def process_text(
    payload: ProcessTextRequest,
    x_openai_api_key: Annotated[str | None, Header()] = None,
    x_llm_provider: Annotated[str | None, Header()] = None,
    x_llm_model: Annotated[str | None, Header()] = None,
    x_llm_base_url: Annotated[str | None, Header()] = None,
) -> ProcessResponse:
    documents = build_text_documents(payload.documents)
    try:
        return pipeline_service.process_documents(
            documents,
            api_key=x_openai_api_key,
            provider=x_llm_provider,
            model=x_llm_model,
            base_url=x_llm_base_url,
        )
    except OpenAIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/process", response_model=ProcessResponse)
async def process_documents(
    texts_json: Annotated[str | None, Form()] = None,
    files: Annotated[list[UploadFile] | None, File()] = None,
    x_openai_api_key: Annotated[str | None, Header()] = None,
    x_llm_provider: Annotated[str | None, Header()] = None,
    x_llm_model: Annotated[str | None, Header()] = None,
    x_llm_base_url: Annotated[str | None, Header()] = None,
) -> ProcessResponse:
    texts: list[str] = []
    if texts_json:
        try:
            parsed = json.loads(texts_json)
            texts = [str(item).strip() for item in parsed if str(item).strip()]
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid texts_json: {exc}") from exc

    upload_files = files or []
    total_documents = len(texts) + len(upload_files)
    if total_documents == 0:
        raise HTTPException(status_code=400, detail="Provide at least one text or file document.")
    if total_documents > settings.max_documents:
        raise HTTPException(status_code=400, detail=f"Maximum {settings.max_documents} documents are allowed.")

    documents = build_text_documents(texts)
    try:
        documents.extend(await build_file_documents(upload_files, start_index=len(documents) + 1))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        return pipeline_service.process_documents(
            documents,
            api_key=x_openai_api_key,
            provider=x_llm_provider,
            model=x_llm_model,
            base_url=x_llm_base_url,
        )
    except OpenAIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
