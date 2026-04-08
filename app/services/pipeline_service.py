from __future__ import annotations

from app.schemas.document import InputDocument, ProcessResponse
from app.services.ai_validation_service import AIValidationService
from app.services.document_service import DocumentService
from app.services.summary_service import SummaryService
from app.services.validation_service import ValidationService


class PipelineService:
    def __init__(
        self,
        document_service: DocumentService,
        validation_service: ValidationService,
        ai_validation_service: AIValidationService,
        summary_service: SummaryService,
    ) -> None:
        self.document_service = document_service
        self.validation_service = validation_service
        self.ai_validation_service = ai_validation_service
        self.summary_service = summary_service

    def process_documents(
        self,
        documents: list[InputDocument],
        api_key: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> ProcessResponse:
        extracted_documents = [
            self.document_service.extract_document(
                document,
                api_key=api_key,
                provider=provider,
                model=model,
                base_url=base_url,
            )
            for document in documents
        ]
        issues = self.validation_service.detect_issues(extracted_documents)
        issues.extend(
            self._merge_unique_issues(
                issues,
                self.ai_validation_service.detect_issues(
                    extracted_documents,
                    api_key=api_key,
                    provider=provider,
                    model=model,
                    base_url=base_url,
                ),
            )
        )
        summary = self.summary_service.generate_summary(
            extracted_documents,
            issues,
            api_key=api_key,
            provider=provider,
            model=model,
            base_url=base_url,
        )
        return ProcessResponse(documents=extracted_documents, issues=issues, summary=summary)

    def _merge_unique_issues(self, existing: list, new_items: list) -> list:
        seen = {
            (issue.issue_type, tuple(sorted(issue.documents)), issue.message.strip().lower())
            for issue in existing
        }
        merged = []
        for issue in new_items:
            key = (issue.issue_type, tuple(sorted(issue.documents)), issue.message.strip().lower())
            if key not in seen:
                seen.add(key)
                merged.append(issue)
        return merged
