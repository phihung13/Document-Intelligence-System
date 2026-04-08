from __future__ import annotations

from app.schemas.document import ExtractedDocument, ValidationIssue, ValidationLLMResult
from app.services.openai_service import OpenAIService
from app.services.prompt_service import VALIDATION_SCHEMA, build_ai_validation_messages


class AIValidationService:
    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service

    def detect_issues(
        self,
        documents: list[ExtractedDocument],
        api_key: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> list[ValidationIssue]:
        if len(documents) < 2:
            return []

        result = self.openai_service.structured_completion(
            messages=build_ai_validation_messages(documents),
            schema_name="document_validation",
            schema=VALIDATION_SCHEMA,
            response_model=ValidationLLMResult,
            api_key=api_key,
            provider=provider,
            model=model,
            base_url=base_url,
        )
        allowed_issue_types = {"amount_mismatch"}
        return [issue for issue in result.issues if issue.issue_type in allowed_issue_types]
