from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.schemas.document import ExtractedDocument, ValidationIssue


class ValidationService:
    def detect_issues(self, documents: list[ExtractedDocument]) -> list[ValidationIssue]:
        comparable_documents = [document for document in documents if document.document_type != "unknown"]
        issues: list[ValidationIssue] = []

        issues.extend(self._compare_amount_fields(comparable_documents))
        issues.extend(
            self._compare_date_fields(comparable_documents)
        )
        issues.extend(
            self._compare_field(
                comparable_documents,
                ["company_name", "vendor_name", "customer_name", "parties_involved"],
                "company_mismatch",
                "Company or party names differ across documents.",
            )
        )

        return issues

    def _compare_amount_fields(self, documents: list[ExtractedDocument]) -> list[ValidationIssue]:
        values: list[tuple[str, str, str, str]] = []

        for document in documents:
            for field in document.fields:
                if field.name in ["amount", "total_amount"] and field.value:
                    values.append((document.document_id, document.document_type, field.name, field.value))
                    break

        distinct_values = {self._normalize_amount(item[3]) for item in values if item[3].strip()}
        if len(distinct_values) <= 1:
            return []

        partial_payment_issue = self._detect_partial_payment(documents, values)
        if partial_payment_issue is not None:
            return [partial_payment_issue]

        return [
            ValidationIssue(
                issue_type="amount_mismatch",
                severity="high",
                message="Amounts differ across documents.",
                documents=[item[0] for item in values],
                details={
                    item[0]: {
                        "field": item[2],
                        "value": item[3],
                        "normalized": self._normalize_amount(item[3]),
                    }
                    for item in values
                },
            )
        ]

    def _compare_date_fields(self, documents: list[ExtractedDocument]) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        invoice_documents = [document for document in documents if document.document_type == "invoice"]
        receipt_documents = [document for document in documents if document.document_type == "receipt"]
        contract_documents = [document for document in documents if document.document_type == "contract"]

        issues.extend(
            self._compare_field(
                invoice_documents,
                ["date", "issue_date"],
                "invoice_date_mismatch",
                "Invoice dates differ across documents.",
            )
        )
        issues.extend(
            self._compare_field(
                receipt_documents,
                ["date", "payment_date"],
                "receipt_date_mismatch",
                "Receipt dates differ across documents.",
            )
        )
        issues.extend(
            self._compare_field(
                contract_documents,
                ["effective_date", "start_date", "date"],
                "contract_date_mismatch",
                "Contract effective dates differ across documents.",
            )
        )
        return issues

    def _compare_field(
        self,
        documents: list[ExtractedDocument],
        candidate_names: list[str],
        issue_type: str,
        default_message: str,
    ) -> list[ValidationIssue]:
        values: list[tuple[str, str, str]] = []

        for document in documents:
            for field in document.fields:
                if field.name in candidate_names and field.value:
                    values.append((document.document_id, field.name, field.value))
                    break

        if issue_type == "company_mismatch":
            return self._compare_company_entities(values, default_message)

        distinct_values = self._distinct_values(issue_type, values)
        if len(distinct_values) <= 1:
            return []

        return [
            ValidationIssue(
                issue_type=issue_type,
                severity="high" if issue_type == "amount_mismatch" else "medium",
                message=default_message,
                documents=[item[0] for item in values],
                details={
                    item[0]: {
                        "field": item[1],
                        "value": item[2],
                        "normalized": self._distinct_normalized_value(issue_type, item[2]),
                    }
                    for item in values
                },
            )
        ]

    def _detect_partial_payment(
        self,
        documents: list[ExtractedDocument],
        values: list[tuple[str, str, str, str]],
    ) -> ValidationIssue | None:
        invoice_or_contract_amounts: dict[str, str] = {}
        receipt_amounts: dict[str, str] = {}

        for document_id, document_type, _, raw_value in values:
            normalized = self._normalize_amount(raw_value)
            if document_type in {"invoice", "contract"}:
                invoice_or_contract_amounts[document_id] = normalized
            elif document_type == "receipt":
                receipt_amounts[document_id] = normalized

        if not invoice_or_contract_amounts or not receipt_amounts:
            return None

        major_amounts = set(invoice_or_contract_amounts.values())
        if len(major_amounts) != 1:
            return None

        payment_keywords = (
            "partial payment",
            "installment",
            "stage 1",
            "stage 2",
            "remaining balance",
            "balance",
            "first installment",
            "first payment",
            "second payment",
            "tranche",
            "advance payment",
        )
        combined_preview = " ".join(document.raw_text_preview.lower() for document in documents)
        if not any(keyword in combined_preview for keyword in payment_keywords):
            return None

        expected_total = next(iter(major_amounts))
        if all(amount != expected_total for amount in receipt_amounts.values()):
            return ValidationIssue(
                issue_type="partial_payment_detected",
                severity="low",
                message="Receipt amount appears to reflect a partial or staged payment rather than a full mismatch.",
                documents=[item[0] for item in values],
                details={
                    "expected_total": expected_total,
                    "receipt_amounts": receipt_amounts,
                    "supporting_signal": "payment schedule keywords detected in document text",
                },
            )

        return None

    def _compare_company_entities(
        self,
        values: list[tuple[str, str, str]],
        default_message: str,
    ) -> list[ValidationIssue]:
        if len(values) <= 1:
            return []

        entities_by_doc: dict[str, set[str]] = {}
        details: dict[str, dict[str, str | list[str]]] = {}
        for document_id, field_name, raw_value in values:
            entity_set = self._extract_company_entities(raw_value)
            if not entity_set:
                entity_set = {self._normalize_company(raw_value)}
            entities_by_doc[document_id] = entity_set
            details[document_id] = {
                "field": field_name,
                "value": raw_value,
                "normalized_entities": sorted(entity_set),
            }

        document_ids = list(entities_by_doc.keys())
        if self._entities_are_alias_consistent(list(entities_by_doc.values())):
            return []

        visited = set()
        stack = [document_ids[0]]
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            current_entities = entities_by_doc[current]
            for other_id in document_ids:
                if other_id in visited:
                    continue
                if current_entities & entities_by_doc[other_id]:
                    stack.append(other_id)

        if len(visited) == len(document_ids):
            return []

        return [
            ValidationIssue(
                issue_type="company_mismatch",
                severity="medium",
                message=default_message,
                documents=document_ids,
                details=details,
            )
        ]

    def _distinct_values(self, issue_type: str, values: list[tuple[str, str, str]]) -> set[str]:
        if issue_type == "amount_mismatch":
            normalize = self._normalize_amount
        elif "date" in issue_type:
            normalize = self._normalize_date
        elif issue_type == "company_mismatch":
            normalize = self._normalize_company
        else:
            normalize = lambda raw_value: raw_value.strip().lower()
        return {normalize(raw_value) for _, _, raw_value in values if raw_value.strip()}

    def _distinct_normalized_value(self, issue_type: str, raw_value: str) -> str:
        if issue_type == "amount_mismatch":
            normalize = self._normalize_amount
        elif "date" in issue_type:
            normalize = self._normalize_date
        elif issue_type == "company_mismatch":
            normalize = self._normalize_company
        else:
            normalize = lambda value: value.strip().lower()
        return normalize(raw_value)

    def _normalize_amount(self, raw_value: str) -> str:
        try:
            cleaned = re.sub(r"[^\d,.\-]", "", raw_value).strip()
            if not cleaned:
                return raw_value.strip().lower()

            negative = cleaned.startswith("-")
            cleaned = cleaned.lstrip("-")

            if "," in cleaned and "." in cleaned:
                if cleaned.rfind(",") > cleaned.rfind("."):
                    cleaned = cleaned.replace(".", "")
                    cleaned = cleaned.replace(",", ".")
                else:
                    cleaned = cleaned.replace(",", "")
            elif "," in cleaned:
                parts = cleaned.split(",")
                if len(parts[-1]) == 3 and len(parts) > 1:
                    cleaned = "".join(parts)
                else:
                    cleaned = cleaned.replace(",", ".")
            elif "." in cleaned:
                parts = cleaned.split(".")
                if len(parts[-1]) == 3 and len(parts) > 1:
                    cleaned = "".join(parts)

            normalized = Decimal(f"-{cleaned}" if negative else cleaned).quantize(Decimal("0.01"))
            return format(normalized, "f")
        except (InvalidOperation, ValueError):
            return raw_value.strip().lower()

    def _normalize_date(self, raw_value: str) -> str:
        cleaned = raw_value.strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%B %d, %Y", "%d %B %Y"):
            try:
                return datetime.strptime(cleaned, fmt).date().isoformat()
            except ValueError:
                continue
        return re.sub(r"\s+", " ", cleaned).lower()

    def _normalize_company(self, raw_value: str) -> str:
        cleaned = raw_value.strip().lower()
        replacements = {
            "joint stock company": "jsc",
            "joint stock co": "jsc",
            "joint stock corporation": "jsc",
            "company limited": "ltd",
            "limited liability company": "llc",
            "company": "co",
            "corporation": "corp",
            "incorporated": "inc",
            " ind ": " industrial ",
            " ind. ": " industrial ",
            " intl ": " international ",
            " tech ": " technology ",
            " svc ": " service ",
            " svcs ": " services ",
            " soln ": " solution ",
            " solns ": " solutions ",
        }
        cleaned = f" {cleaned} "
        for source, target in replacements.items():
            cleaned = cleaned.replace(source, target)
        cleaned = cleaned.strip()

        cleaned = re.sub(r"[^\w\s]", " ", cleaned)
        cleaned = re.sub(
            r"\b(company|co|co ltd|corp|limited|ltd|llc|inc|jsc)\b",
            " ",
            cleaned,
        )
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def _extract_company_entities(self, raw_value: str) -> set[str]:
        parts = re.split(r"\||;|\n|, and | and ", raw_value, flags=re.IGNORECASE)
        normalized = {self._normalize_company(part) for part in parts if self._normalize_company(part)}
        return normalized

    def _entities_are_alias_consistent(self, entity_sets: list[set[str]]) -> bool:
        non_empty_sets = [entity_set for entity_set in entity_sets if entity_set]
        if not non_empty_sets:
            return True

        canonical_entities = [self._canonicalize_entity_set(entity_set) for entity_set in non_empty_sets]
        base = canonical_entities[0]
        return all(entity == base for entity in canonical_entities[1:])

    def _canonicalize_entity_set(self, entity_set: set[str]) -> tuple[str, ...]:
        canonical_items = []
        for entity in entity_set:
            tokens = [token for token in entity.split() if token]
            canonical_items.append(" ".join(tokens))
        return tuple(sorted(canonical_items))
