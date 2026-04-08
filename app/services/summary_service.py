from __future__ import annotations

import re

from app.schemas.document import ExtractedDocument, SummaryLLMResult, ValidationIssue
from app.services.openai_service import OpenAIService
from app.services.prompt_service import SUMMARY_SCHEMA, build_summary_messages


class SummaryService:
    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service

    def generate_summary(
        self,
        documents: list[ExtractedDocument],
        issues: list[ValidationIssue],
        api_key: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> str:
        result = self.openai_service.structured_completion(
            messages=build_summary_messages(documents, issues),
            schema_name="document_summary",
            schema=SUMMARY_SCHEMA,
            response_model=SummaryLLMResult,
            api_key=api_key,
            provider=provider,
            model=model,
            base_url=base_url,
        )
        return self._normalize_summary(result.summary)

    def _normalize_summary(self, summary: str) -> str:
        lines = [line.strip("- ").strip() for line in summary.splitlines() if line.strip()]
        if len(lines) < 3:
            sentence_parts = [part.strip() for part in summary.replace("\n", " ").split(".") if part.strip()]
            lines = sentence_parts

        if not lines:
            return "Documents were processed, but the summary could not be generated clearly."

        normalized_lines = lines[:5]
        if len(normalized_lines) < 3:
            while len(normalized_lines) < 3:
                normalized_lines.append(normalized_lines[-1])

        normalized_lines = [self._soften_partial_payment_language(line) for line in normalized_lines]
        normalized_lines = [self._repair_currency_format(line) for line in normalized_lines]
        return "\n".join(f"- {line}" for line in normalized_lines)

    def _soften_partial_payment_language(self, line: str) -> str:
        lowered = line.lower()
        if "partial receipt" in lowered or "partial payment" in lowered or "staged payment" in lowered:
            line = line.replace("High-priority alerts", "Payment schedule note")
            line = line.replace("high-priority alerts", "payment schedule note")
            line = line.replace("mismatch", "difference")
            line = line.replace("mismatches", "differences")
        return line

    def _repair_currency_format(self, line: str) -> str:
        line = re.sub(r"(\d{1,3}(?:,\d{3})*)\s+(\d{2})\s*(USD|EUR|GBP|VND)", r"\1.\2 \3", line)
        line = re.sub(r"(\d{1,3}(?:,\d{3})*)\s+(\d{2})\b", r"\1.\2", line)
        line = re.sub(r"\$\s+(\d)", r"$\1", line)
        return line
