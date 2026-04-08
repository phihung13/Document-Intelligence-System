from __future__ import annotations

from app.config import settings
from app.schemas.document import ExtractedDocument, ExtractedField, ExtractionLLMResult, InputDocument
from app.services.openai_service import OpenAIService
from app.services.prompt_service import EXTRACTION_SCHEMA, build_extraction_messages


class DocumentService:
    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service

    def extract_document(
        self,
        document: InputDocument,
        api_key: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> ExtractedDocument:
        llm_result = self.openai_service.structured_completion(
            messages=build_extraction_messages(document.source_name, document.text),
            schema_name="document_extraction",
            schema=EXTRACTION_SCHEMA,
            response_model=ExtractionLLMResult,
            api_key=api_key,
            provider=provider,
            model=model,
            base_url=base_url,
        )
        fields, structured_data = self._build_output_fields(llm_result)
        return ExtractedDocument(
            document_id=document.document_id,
            source_name=document.source_name,
            document_type=llm_result.document_type,
            confidence=llm_result.confidence,
            fields=fields,
            structured_data=structured_data,
            raw_text_preview=document.text[: settings.raw_text_preview_chars],
        )

    def _build_output_fields(
        self,
        llm_result: ExtractionLLMResult,
    ) -> tuple[list[ExtractedField], dict]:
        fields: list[ExtractedField] = []
        structured_data: dict = {}

        if llm_result.financial_fields is not None:
            financial_data: dict[str, dict[str, str | float]] = {}
            for field_name in ["company_name", "date", "total_amount", "currency"]:
                field_value = getattr(llm_result.financial_fields, field_name)
                if field_value is not None and field_value.value.strip():
                    fields.append(
                        ExtractedField(
                            name=field_name,
                            value=field_value.value.strip(),
                            confidence=field_value.confidence,
                        )
                    )
                    financial_data[field_name] = {
                        "value": field_value.value.strip(),
                        "confidence": field_value.confidence,
                    }
            if financial_data:
                structured_data["financial_fields"] = financial_data

        if llm_result.contract_fields is not None:
            contract_data: dict[str, object] = {}

            parties = []
            for party in llm_result.contract_fields.parties_involved:
                clean_name = party.name.strip()
                if clean_name:
                    parties.append({"name": clean_name, "confidence": party.confidence})
            if parties:
                fields.append(
                    ExtractedField(
                        name="parties_involved",
                        value=" | ".join(party["name"] for party in parties),
                        confidence=min(party["confidence"] for party in parties),
                    )
                )
                contract_data["parties_involved"] = parties

            effective_date = llm_result.contract_fields.effective_date
            if effective_date is not None and effective_date.value.strip():
                fields.append(
                    ExtractedField(
                        name="effective_date",
                        value=effective_date.value.strip(),
                        confidence=effective_date.confidence,
                    )
                )
                contract_data["effective_date"] = {
                    "value": effective_date.value.strip(),
                    "confidence": effective_date.confidence,
                }

            obligations = []
            for obligation in llm_result.contract_fields.key_obligations:
                clean_value = obligation.value.strip()
                if clean_value:
                    obligations.append({"value": clean_value, "confidence": obligation.confidence})
            if obligations:
                fields.append(
                    ExtractedField(
                        name="key_obligations",
                        value=" | ".join(item["value"] for item in obligations),
                        confidence=min(item["confidence"] for item in obligations),
                    )
                )
                contract_data["key_obligations"] = obligations

            if contract_data:
                structured_data["contract_fields"] = contract_data

        for field in llm_result.additional_fields:
            if field.value.strip():
                fields.append(
                    ExtractedField(
                        name=field.name,
                        value=field.value.strip(),
                        confidence=field.confidence,
                    )
                )

        deduped_fields: list[ExtractedField] = []
        seen_names: set[str] = set()
        for field in fields:
            if field.name not in seen_names:
                seen_names.add(field.name)
                deduped_fields.append(field)

        return deduped_fields, structured_data
