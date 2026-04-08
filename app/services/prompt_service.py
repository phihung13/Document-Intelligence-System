from __future__ import annotations

from app.config import settings
from app.schemas.document import ExtractedDocument, ValidationIssue


STRUCTURED_VALUE_SCHEMA = {
    "anyOf": [
        {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "value": {"type": "string"},
                "confidence": {"type": "number"},
            },
            "required": ["value", "confidence"],
        },
        {"type": "null"},
    ]
}

EXTRACTION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "document_type": {
            "type": "string",
            "enum": ["invoice", "receipt", "contract", "unknown"],
        },
        "confidence": {"type": "number"},
        "financial_fields": {
            "anyOf": [
                {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "company_name": STRUCTURED_VALUE_SCHEMA,
                        "date": STRUCTURED_VALUE_SCHEMA,
                        "total_amount": STRUCTURED_VALUE_SCHEMA,
                        "currency": STRUCTURED_VALUE_SCHEMA,
                    },
                    "required": ["company_name", "date", "total_amount", "currency"],
                },
                {"type": "null"},
            ]
        },
        "contract_fields": {
            "anyOf": [
                {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "parties_involved": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "name": {"type": "string"},
                                    "confidence": {"type": "number"},
                                },
                                "required": ["name", "confidence"],
                            },
                        },
                        "effective_date": STRUCTURED_VALUE_SCHEMA,
                        "key_obligations": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "value": {"type": "string"},
                                    "confidence": {"type": "number"},
                                },
                                "required": ["value", "confidence"],
                            },
                        },
                    },
                    "required": ["parties_involved", "effective_date", "key_obligations"],
                },
                {"type": "null"},
            ]
        },
        "additional_fields": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {"type": "string"},
                    "value": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["name", "value", "confidence"],
            },
        },
    },
    "required": [
        "document_type",
        "confidence",
        "financial_fields",
        "contract_fields",
        "additional_fields",
    ],
}


SUMMARY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
    },
    "required": ["summary"],
}

VALIDATION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "issue_type": {"type": "string"},
                    "severity": {"type": "string", "enum": ["low", "medium", "high"]},
                    "message": {"type": "string"},
                    "documents": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "details": {
                        "type": "object",
                        "additionalProperties": True,
                    },
                },
                "required": ["issue_type", "severity", "message", "documents", "details"],
            },
        }
    },
    "required": ["issues"],
}


def _compress_text_for_llm(text: str) -> str:
    normalized = " ".join(text.split())
    max_chars = settings.extraction_max_chars
    if len(normalized) <= max_chars:
        return normalized

    head_chars = int(max_chars * 0.65)
    tail_chars = max_chars - head_chars - len("\n...\n")
    return f"{normalized[:head_chars]}\n...\n{normalized[-tail_chars:]}"


def build_extraction_messages(source_name: str, text: str) -> list[dict]:
    compact_text = _compress_text_for_llm(text)
    return [
        {
            "role": "system",
            "content": (
                "You are a document intelligence engine. "
                "Classify the document as invoice, receipt, contract, or unknown. "
                "Classify adjustment memos, commercial memos, credit notes, rebate notes, and non-primary supporting notes as unknown "
                "unless they are clearly standard invoices, receipts, or contracts. "
                "For invoices and receipts, extract company_name, date, total_amount, and currency when present. "
                "For contracts, extract parties_involved, effective_date, and key_obligations when present. "
                "Put any additional useful business fields into additional_fields using normalized snake_case keys. "
                "If a single-value field is missing, return null. "
                "If a list field is missing, return an empty list. "
                "Keep key_obligations short, concrete, and business-meaningful. "
                "Return only the requested JSON schema."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Source name: {source_name}\n"
                f"Document text:\n{compact_text}"
            ),
        },
    ]


def build_summary_messages(
    documents: list[ExtractedDocument],
    issues: list[ValidationIssue],
) -> list[dict]:
    document_lines: list[str] = []
    for doc in documents:
        pairs = ", ".join(f"{field.name}={field.value}" for field in doc.fields[:8])
        document_lines.append(
            f"{doc.document_id} ({doc.document_type}, confidence={doc.confidence:.2f}): {pairs}"
        )

    issue_lines = [
        f"{issue.issue_type} ({issue.severity}): {issue.message}"
        for issue in issues
    ] or ["No cross-document mismatches detected."]

    return [
        {
            "role": "system",
            "content": (
                "You summarize document processing results for business users. "
                "Write a short summary in exactly 3 to 5 lines. "
                "Mention document types, key extracted facts, and any mismatches or data quality concerns. "
                "If the issues mention partial_payment_detected, explain it as a staged or partial payment signal, "
                "not as a severe inconsistency by default. "
                "Do not describe low-severity staged payments as high-priority mismatches. "
                "Do not mention company-name variations unless there is an explicit company_mismatch issue. "
                "Do not mention date discrepancies unless there is an explicit date-related mismatch issue. "
                "Return only JSON."
            ),
        },
        {
            "role": "user",
            "content": (
                "Documents:\n"
                + "\n".join(document_lines)
                + "\n\nIssues:\n"
                + "\n".join(issue_lines)
            ),
        },
    ]


def build_ai_validation_messages(documents: list[ExtractedDocument]) -> list[dict]:
    compact_docs = []
    for doc in documents:
        compact_docs.append(
            {
                "document_id": doc.document_id,
                "document_type": doc.document_type,
                "structured_data": doc.structured_data,
                "fields": [
                    {
                        "name": field.name,
                        "value": field.value,
                        "confidence": round(field.confidence, 2),
                    }
                    for field in doc.fields[:10]
                ],
            }
        )

    return [
        {
            "role": "system",
            "content": (
                "You review extracted document data for cross-document inconsistencies. "
                "Only report issues that are clearly supported by the structured data. "
                "Focus on amount mismatch, company mismatch, date mismatch, and obvious party conflicts. "
                "If no extra issues are needed, return an empty issues array. "
                "Keep output concise and return only JSON."
            ),
        },
        {
            "role": "user",
            "content": f"Extracted documents: {compact_docs}",
        },
    ]
