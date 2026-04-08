from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


DocumentType = Literal["invoice", "receipt", "contract", "unknown"]
SeverityType = Literal["low", "medium", "high"]


class InputDocument(BaseModel):
    document_id: str
    source_name: str
    text: str = Field(min_length=1)


class ExtractedField(BaseModel):
    name: str
    value: str
    confidence: float = Field(ge=0.0, le=1.0)


class ExtractedDocument(BaseModel):
    document_id: str
    source_name: str
    document_type: DocumentType
    confidence: float = Field(ge=0.0, le=1.0)
    fields: list[ExtractedField]
    structured_data: dict[str, Any] = Field(default_factory=dict)
    raw_text_preview: str


class ValidationIssue(BaseModel):
    issue_type: str
    severity: SeverityType
    message: str
    documents: list[str]
    details: dict[str, Any] = Field(default_factory=dict)


class ProcessResponse(BaseModel):
    documents: list[ExtractedDocument]
    issues: list[ValidationIssue]
    summary: str


class StructuredValue(BaseModel):
    value: str = ""
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)


class ContractParty(BaseModel):
    name: str
    confidence: float = Field(ge=0.0, le=1.0)


class FinancialFields(BaseModel):
    company_name: StructuredValue | None = None
    date: StructuredValue | None = None
    total_amount: StructuredValue | None = None
    currency: StructuredValue | None = None


class ContractFields(BaseModel):
    parties_involved: list[ContractParty] = Field(default_factory=list)
    effective_date: StructuredValue | None = None
    key_obligations: list[StructuredValue] = Field(default_factory=list)


class ExtractionLLMResult(BaseModel):
    document_type: DocumentType
    confidence: float = Field(ge=0.0, le=1.0)
    financial_fields: FinancialFields | None = None
    contract_fields: ContractFields | None = None
    additional_fields: list[ExtractedField] = Field(default_factory=list)

    @field_validator("additional_fields")
    @classmethod
    def normalize_field_names(cls, fields: list[ExtractedField]) -> list[ExtractedField]:
        normalized: list[ExtractedField] = []
        for field in fields:
            normalized.append(
                ExtractedField(
                    name=field.name.strip().lower().replace(" ", "_"),
                    value=field.value.strip(),
                    confidence=field.confidence,
                )
            )
        return normalized


class SummaryLLMResult(BaseModel):
    summary: str = Field(min_length=1)


class ValidationLLMResult(BaseModel):
    issues: list[ValidationIssue] = Field(default_factory=list)


class ProcessTextRequest(BaseModel):
    documents: list[str] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def validate_documents(self) -> "ProcessTextRequest":
        cleaned = [item.strip() for item in self.documents if item.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty document is required.")
        self.documents = cleaned[:3]
        return self
