"""Financial Evidence Mapper: normalizes read-only Neo4j nodes/edges and Bravest findings."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from app.schemas.appraisal import ExpenseCategory


def _to_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _year_month(date_str: Any) -> str | None:
    if not date_str:
        return None
    s = str(date_str).strip()
    if len(s) >= 7 and s[4] == "-":
        return s[:7]
    return None


@dataclass
class MappedRecord:
    node_id: str
    node_type: str
    amount: Decimal | None
    currency: str
    direction: str
    year_month: str | None
    transaction_date: str | None
    counterparty_id: str | None
    counterparty_name: str | None
    description: str
    document_id: str | None
    evidence_classification: str
    uncertainty_status: str
    verification_state: str  # VERIFIED | QUALIFIED | CONTRADICTED | UNVERIFIED | UNVERIFIED_POST_BRAVEST
    expense_category: ExpenseCategory | None
    properties: dict[str, Any]
    source_references: list[dict[str, Any]]


@dataclass
class FinancialEvidenceDataset:
    business_id: str
    graph_version: str
    verification_id: str | None = None
    verification_graph_version: str | None = None
    business_node: dict[str, Any] | None = None
    persons: list[dict[str, Any]] = field(default_factory=list)
    counterparties: dict[str, dict[str, Any]] = field(default_factory=dict)
    transactions: list[MappedRecord] = field(default_factory=list)
    invoices: list[MappedRecord] = field(default_factory=list)
    orders: list[MappedRecord] = field(default_factory=list)
    receipts: list[MappedRecord] = field(default_factory=list)
    documents: list[dict[str, Any]] = field(default_factory=list)
    relationships: list[dict[str, Any]] = field(default_factory=list)
    allocations: list[dict[str, Any]] = field(default_factory=list)
    bravest_findings: list[dict[str, Any]] = field(default_factory=list)
    bravest_conflicts: list[dict[str, Any]] = field(default_factory=list)
    owner_interpretations: list[dict[str, Any]] = field(default_factory=list)
    post_verification_unverified_node_ids: list[str] = field(default_factory=list)
    inventory_data: dict[str, Decimal | None] = field(default_factory=dict)
    taxes_total: Decimal | None = None
    essential_maintenance_total: Decimal | None = None
    essential_household_requirement_monthly: Decimal | None = None
    declared_liabilities: list[dict[str, Any]] = field(default_factory=list)


def classify_expense_category(props: dict[str, Any]) -> ExpenseCategory:
    """Assign exactly one canonical ExpenseCategory from structured properties or keywords."""
    explicit = str(props.get("expense_category") or "").strip().upper()
    if explicit in ExpenseCategory.__members__:
        return ExpenseCategory[explicit]

    desc = str(props.get("description") or "").lower()
    if any(k in desc for k in ("gst", "income tax", "advance tax", "tds", "municipal tax", "tax")):
        return ExpenseCategory.TAX_OUTFLOW
    if any(k in desc for k in ("repair", "maintenance", "servicing", "upkeep")):
        return ExpenseCategory.ESSENTIAL_MAINTENANCE
    if any(k in desc for k in ("household", "family", "groceries", "school fee", "personal")):
        return ExpenseCategory.ACTUAL_OWNER_WITHDRAWAL
    if any(k in desc for k in ("emi", "loan repayment", "interest", "installment")):
        return ExpenseCategory.DEBT_SERVICE_OBLIGATION
    if "chit" in desc:
        if props.get("is_drawn_obligation") is True:
            return ExpenseCategory.DEBT_SERVICE_OBLIGATION
        return ExpenseCategory.CHIT_SAVINGS_UNOBLIGATED
    if any(k in desc for k in ("raw material", "inventory", "stock purchase", "supplier", "cogs", "fabric", "goods")):
        return ExpenseCategory.DIRECT_COGS
    if any(k in desc for k in ("rent", "electricity", "salary", "wages", "utility", "internet", "transport", "freight")):
        return ExpenseCategory.GENERAL_OPERATING_EXPENSE
    if any(k in desc for k in ("machinery", "equipment purchase", "capex", "renovation")):
        return ExpenseCategory.EXPANSION_CAPEX
    return ExpenseCategory.UNCLASSIFIED_OUTFLOW


def _parse_gv_num(gv: str | None) -> int | None:
    if not gv:
        return None
    s = str(gv).strip().lower()
    if s.startswith("v") and s[1:].isdigit():
        return int(s[1:])
    return None


def _determine_verification_state(
    node: dict[str, Any],
    *,
    target_graph_version: str,
    verification_graph_version: str | None,
    contradicted_ids: set[str],
    verified_ids: set[str],
    qualified_ids: set[str],
) -> tuple[str, bool]:
    """Ensure Bravest findings never mark genuinely newer post-verification nodes as verified."""
    node_id = str(node.get("node_id") or "")
    props = node.get("properties") or {}
    node_created_gv = str(props.get("origin_graph_version") or node.get("graph_version") or target_graph_version)

    target_num = _parse_gv_num(target_graph_version)
    ver_num = _parse_gv_num(verification_graph_version)
    created_num = _parse_gv_num(node_created_gv)

    is_post_verification = False
    if verification_graph_version and target_graph_version != verification_graph_version:
        if target_num is not None and ver_num is not None and created_num is not None:
            # Only nodes created strictly after verification_graph_version are post-Bravest
            is_post_verification = target_num > ver_num and created_num > ver_num
        elif node_created_gv == target_graph_version:
            is_post_verification = True

    if is_post_verification and node_id not in verified_ids:
        return "UNVERIFIED_POST_BRAVEST", True

    if node_id in contradicted_ids or node.get("uncertainty_status") == "CONTRADICTED":
        return "CONTRADICTED", False
    if node_id in verified_ids:
        return "VERIFIED", False
    if node_id in qualified_ids:
        return "QUALIFIED", False
    if verification_graph_version:
        return "UNVERIFIED", False
    return "UNVERIFIED", False


def build_financial_evidence_dataset(
    *,
    business_id: str,
    graph_version: str,
    nodes: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
    allocations: list[dict[str, Any]],
    verification_id: str | None = None,
    verification_graph_version: str | None = None,
    bravest_findings: list[dict[str, Any]] | None = None,
    bravest_conflicts: list[dict[str, Any]] | None = None,
    owner_interpretations: list[dict[str, Any]] | None = None,
) -> FinancialEvidenceDataset:
    """Build a normalized FinancialEvidenceDataset from paginated Neo4j and PostgreSQL records."""
    findings = bravest_findings or []
    verified_ids: set[str] = set()
    qualified_ids: set[str] = set()
    contradicted_ids: set[str] = set()

    for f in findings:
        refs = [r.strip() for r in str(f.get("supporting_evidence_refs_csv") or "").split(",") if r.strip()]
        claims = [c.strip() for c in str(f.get("claim_references_csv") or "").split(",") if c.strip()]
        all_refs = set(refs + claims)
        f_status = str(f.get("finding_status") or "").upper()
        if f_status in {"VERIFIED", "SUPPORTED", "COMPLETED"}:
            verified_ids.update(all_refs)
        elif f_status in {"CONTRADICTED", "FAILED", "INVALID"}:
            contradicted_ids.update(all_refs)
        else:
            qualified_ids.update(all_refs)

    # Map INVOLVES edges for counterparty resolution
    node_to_cp: dict[str, str] = {}
    for rel in relationships:
        if rel.get("relationship_type") == "INVOLVES" and rel.get("target_node_type") in {"Counterparty", "Person"}:
            node_to_cp[str(rel["source_node_id"])] = str(rel["target_node_id"])

    dataset = FinancialEvidenceDataset(
        business_id=business_id,
        graph_version=graph_version,
        verification_id=verification_id,
        verification_graph_version=verification_graph_version,
        relationships=relationships,
        allocations=allocations,
        bravest_findings=findings,
        bravest_conflicts=bravest_conflicts or [],
        owner_interpretations=owner_interpretations or [],
    )

    for node in nodes:
        ntype = str(node.get("node_type") or "")
        props = node.get("properties") or {}
        if ntype == "Business":
            dataset.business_node = node
            decl = props.get("declared_attributes") or {}
            if "opening_inventory" in decl or "opening_inventory" in props:
                dataset.inventory_data["opening_inventory"] = _to_decimal(
                    decl.get("opening_inventory", props.get("opening_inventory"))
                )
            if "closing_inventory" in decl or "closing_inventory" in props:
                dataset.inventory_data["closing_inventory"] = _to_decimal(
                    decl.get("closing_inventory", props.get("closing_inventory"))
                )
            if "essential_household_cash_requirement" in decl or "essential_household_cash_requirement" in props:
                dataset.essential_household_requirement_monthly = _to_decimal(
                    decl.get("essential_household_cash_requirement", props.get("essential_household_cash_requirement"))
                )
            raw_liab = decl.get("existing_liabilities", props.get("existing_liabilities"))
            if isinstance(raw_liab, list):
                dataset.declared_liabilities = [item for item in raw_liab if isinstance(item, dict)]
            continue

        if ntype == "Person":
            dataset.persons.append(node)
            continue
        if ntype == "Counterparty":
            dataset.counterparties[str(node.get("node_id"))] = node
            continue
        if ntype == "Document":
            dataset.documents.append(node)
            ext = props.get("extracted_fields") or {}
            doc_type = str(props.get("document_type") or "").lower()
            if "inventory" in doc_type:
                if "opening_inventory" in ext:
                    dataset.inventory_data["opening_inventory"] = _to_decimal(ext.get("opening_inventory"))
                if "closing_inventory" in ext:
                    dataset.inventory_data["closing_inventory"] = _to_decimal(ext.get("closing_inventory"))
            if "essential_household_cash_requirement" in ext:
                dataset.essential_household_requirement_monthly = _to_decimal(
                    ext.get("essential_household_cash_requirement")
                )
            continue

        if ntype not in {"Transaction", "Invoice", "Order", "Receipt"}:
            continue

        ver_state, is_post_ver = _determine_verification_state(
            node,
            target_graph_version=graph_version,
            verification_graph_version=verification_graph_version,
            contradicted_ids=contradicted_ids,
            verified_ids=verified_ids,
            qualified_ids=qualified_ids,
        )
        if is_post_ver:
            dataset.post_verification_unverified_node_ids.append(str(node.get("node_id")))

        direction = str(props.get("direction") or "unknown").lower()
        cp_id = props.get("counterparty_entity_id") or node_to_cp.get(str(node.get("node_id")))
        exp_cat = classify_expense_category(props) if direction == "debit" else None

        rec = MappedRecord(
            node_id=str(node.get("node_id")),
            node_type=ntype,
            amount=_to_decimal(props.get("amount")),
            currency=str(props.get("currency") or "INR").upper(),
            direction=direction,
            year_month=_year_month(props.get("transaction_date") or props.get("date")),
            transaction_date=str(props.get("transaction_date") or props.get("date") or "") or None,
            counterparty_id=str(cp_id) if cp_id else None,
            counterparty_name=str(props.get("counterparty_name") or "") or None,
            description=str(props.get("description") or ""),
            document_id=str(props.get("document_id") or "") or None,
            evidence_classification=str(node.get("evidence_classification") or "REQUIRES_REVIEW"),
            uncertainty_status=str(node.get("uncertainty_status") or "SUPPORTED"),
            verification_state=ver_state,
            expense_category=exp_cat,
            properties=props,
            source_references=node.get("source_references") or [],
        )
        if ntype == "Transaction":
            dataset.transactions.append(rec)
        elif ntype == "Invoice":
            dataset.invoices.append(rec)
        elif ntype == "Order":
            dataset.orders.append(rec)
        elif ntype == "Receipt":
            dataset.receipts.append(rec)

    return dataset
