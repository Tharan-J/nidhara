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
    # Handle DD-MM-YYYY or DD/MM/YYYY if raw date string reached graph
    for sep in ("-", "/"):
        parts = s.split("T")[0].split(sep)
        if len(parts) == 3 and len(parts[2]) == 4 and parts[2].isdigit() and parts[1].isdigit():
            return f"{parts[2]}-{parts[1].zfill(2)}"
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
    bravest_classification_conflicts: list[dict[str, Any]] = field(default_factory=list)
    owner_interpretations: list[dict[str, Any]] = field(default_factory=list)
    capex_or_purchase_node_ids: set[str] = field(default_factory=set)
    confirmed_customer_names: set[str] = field(default_factory=set)
    confirmed_supplier_names: set[str] = field(default_factory=set)
    unresolved_counterparty_names: set[str] = field(default_factory=set)
    reconciled_settlements: list[dict[str, Any]] = field(default_factory=list)
    explicit_zero_liabilities: bool = False
    declared_assets: list[dict[str, Any]] = field(default_factory=list)
    supported_assets: list[dict[str, Any]] = field(default_factory=list)
    post_verification_unverified_node_ids: list[str] = field(default_factory=list)
    inventory_data: dict[str, Decimal | None] = field(default_factory=dict)
    taxes_total: Decimal | None = None
    essential_maintenance_total: Decimal | None = None
    essential_household_requirement_monthly: Decimal | None = None
    declared_liabilities: list[dict[str, Any]] = field(default_factory=list)


_BRAVEST_SPECIFICITY_RANK: dict[str, int] = {
    "CAPEX": 3,
    "CAPITAL_EXPENDITURE": 3,
    "ASSET": 3,
    "PURCHASE": 3,
    "OWNER_TRANSFER": 3,
    "DIRECT_COGS": 3,
    "ESSENTIAL_MAINTENANCE": 3,
    "TAX_OUTFLOW": 3,
    "LOAN": 3,
    "OPERATING_EXPENSE": 1,
    "OPERATING_REVENUE": 1,
}


def classify_expense_category(
    props: dict[str, Any],
    *,
    bravest_category: str | None = None,
    verified_entity_role: str | None = None,
) -> ExpenseCategory:
    """Assign exactly one canonical ExpenseCategory from structured properties, Bravest findings, or generic context."""
    # 1. Explicit transaction / invoice attribute
    explicit = str(props.get("expense_category") or "").strip().upper()
    if explicit in ExpenseCategory.__members__:
        return ExpenseCategory[explicit]

    # 2. Structured Bravest classification
    if bravest_category:
        bcat = bravest_category.strip().upper()
        if bcat in {"CAPEX", "CAPITAL_EXPENDITURE", "ASSET", "PURCHASE"}:
            return ExpenseCategory.EXPANSION_CAPEX
        if bcat == "OWNER_TRANSFER":
            return ExpenseCategory.ACTUAL_OWNER_WITHDRAWAL
        if bcat == "DIRECT_COGS":
            return ExpenseCategory.DIRECT_COGS
        if bcat == "ESSENTIAL_MAINTENANCE":
            return ExpenseCategory.ESSENTIAL_MAINTENANCE
        if bcat == "TAX_OUTFLOW":
            return ExpenseCategory.TAX_OUTFLOW
        if bcat == "OPERATING_EXPENSE":
            return ExpenseCategory.GENERAL_OPERATING_EXPENSE
        if bcat == "LOAN":
            return ExpenseCategory.DEBT_SERVICE_OBLIGATION

    # 3. Explicit asset / invoice / obligation attributes and verified entity roles
    inv_role = str(props.get("invoice_role") or props.get("classification") or "").strip().upper()
    if inv_role in {"CAPEX", "CAPITAL_EXPENDITURE", "ASSET"} or props.get("asset_category"):
        return ExpenseCategory.EXPANSION_CAPEX
    if inv_role in {"DIRECT_COGS", "COGS", "RAW_MATERIAL"}:
        return ExpenseCategory.DIRECT_COGS

    desc = str(props.get("description") or "").lower()
    cp = str(props.get("counterparty_name") or "").lower()
    combined = f"{desc} {cp}".strip()

    # 4. Specific contextual evidence (never broad single-word supplier suffixes)
    # Never classify ATM / cash withdrawals as operating expenses automatically.
    if any(k in combined for k in ("atm cash", "atm wdl", "cash wdl", "cash withdrawal", "atm/")):
        return ExpenseCategory.UNCLASSIFIED_OUTFLOW
    if any(k in desc for k in ("gst payment", "gst tax", "income tax", "advance tax", "tds payment", "municipal tax", "property tax")):
        return ExpenseCategory.TAX_OUTFLOW
    if any(k in desc for k in ("emi", "loan repayment", "loan installment")):
        return ExpenseCategory.DEBT_SERVICE_OBLIGATION
    if "chit" in desc:
        if props.get("is_drawn_obligation") is True:
            return ExpenseCategory.DEBT_SERVICE_OBLIGATION
        return ExpenseCategory.CHIT_SAVINGS_UNOBLIGATED
    if any(k in desc for k in ("capital expenditure", "capital asset", "machinery purchase", "equipment purchase")):
        return ExpenseCategory.EXPANSION_CAPEX
    if any(k in desc for k in ("repair", "maintenance", "servicing", "upkeep")):
        return ExpenseCategory.ESSENTIAL_MAINTENANCE
    if any(k in desc for k in ("household expense", "family expense", "school fee", "personal transfer")):
        return ExpenseCategory.ACTUAL_OWNER_WITHDRAWAL
    if any(k in desc for k in ("raw material", "stock purchase", "inventory purchase", "direct material")):
        return ExpenseCategory.DIRECT_COGS
    if any(
        k in desc
        for k in (
            "shop rent",
            "office rent",
            "electricity bill",
            "power bill",
            "water bill",
            "internet bill",
            "salary",
            "salaries",
            "wages",
            "utility bill",
            "freight",
            "service charge",
            "bank charge",
            "sms charge",
        )
    ):
        return ExpenseCategory.GENERAL_OPERATING_EXPENSE

    # Verified entity role as fallback only when explicit supplier/asset role is established
    role_upper = str(verified_entity_role or "").strip().upper()
    if role_upper == "OWNER":
        return ExpenseCategory.ACTUAL_OWNER_WITHDRAWAL

    # 5. Conservative unresolved classification when evidence is insufficient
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
    from app.services.structured_findings import extract_structured_classification

    findings = bravest_findings or []
    verified_ids: set[str] = set()
    qualified_ids: set[str] = set()
    contradicted_ids: set[str] = set()
    capex_or_purchase_ids: set[str] = set()
    confirmed_customers: set[str] = set()
    confirmed_suppliers: set[str] = set()
    unresolved_cps: set[str] = set()
    customer_best_rank: dict[str, int] = {}
    supplier_best_rank: dict[str, int] = {}
    unresolved_cp_best_rank: dict[str, int] = {}
    owner_transfer_cps: set[str] = set()
    bravest_candidates_by_ref: dict[str, list[tuple[int, int, int, str, str]]] = {}
    bravest_classification_conflicts: list[dict[str, Any]] = []
    bravest_co_refs: list[set[str]] = []

    for idx, f in enumerate(findings):
        refs = [r.strip() for r in str(f.get("supporting_evidence_refs_csv") or "").split(",") if r.strip()]
        claims = [c.strip() for c in str(f.get("claim_references_csv") or "").split(",") if c.strip()]
        all_refs = set(refs + claims)

        structured = extract_structured_classification(f)
        f_status = str(f.get("finding_status") or "").upper()
        ev_strength = str(f.get("evidence_strength") or "").upper()
        v_status = str(structured.get("verification_status") or "").upper()

        is_contradicted = f_status in {"CONTRADICTED", "FAILED", "INVALID"} or v_status == "CONTRADICTED"
        is_unverified = (
            is_contradicted
            or f_status in {"UNRESOLVED", "OWNER_DECLARED_ONLY"}
            or ev_strength in {"UNSUPPORTED", "CONFLICTING", "OWNER_DECLARED"}
            or v_status == "UNVERIFIED"
        )
        is_verified = (not is_unverified) and (
            f_status in {"VERIFIED", "SUPPORTED", "COMPLETED"} or v_status == "VERIFIED"
        )
        v_rank = 3 if is_verified else (2 if not is_unverified else 1)

        # Free-text reasoning_summary is for explanation only; never use it for machine decisions.
        reclassified_cat = str(structured.get("reclassified_category") or "").upper()
        entity_cls = str(structured.get("target_entity_classification") or "").upper()
        if reclassified_cat and not is_contradicted:
            s_rank = _BRAVEST_SPECIFICITY_RANK.get(reclassified_cat, 2)
            fid = str(f.get("finding_id") or f"idx_{idx}")
            for ref in all_refs:
                bravest_candidates_by_ref.setdefault(ref, []).append((v_rank, s_rank, idx, reclassified_cat, fid))
        if (reclassified_cat in {"CAPEX", "CAPITAL_EXPENDITURE"} or entity_cls == "ASSET") and not is_contradicted:
            capex_or_purchase_ids.update(all_refs)

        cp_status = str(structured.get("counterparty_status") or "").upper()
        cp_names = [
            str(n).strip().lower()
            for n in (structured.get("target_counterparty_names") or [])
            if str(n).strip()
        ]
        if (reclassified_cat == "OWNER_TRANSFER" or entity_cls == "OWNER") and not is_contradicted:
            owner_transfer_cps.update(cp_names)
        if cp_status == "CONFIRMED_CUSTOMER" and not is_unverified:
            for cp_n in cp_names:
                customer_best_rank[cp_n] = max(customer_best_rank.get(cp_n, 0), v_rank)
        elif cp_status == "CONFIRMED_SUPPLIER" and not is_unverified:
            for cp_n in cp_names:
                supplier_best_rank[cp_n] = max(supplier_best_rank.get(cp_n, 0), v_rank)
        elif cp_status in {"UNRESOLVED", "DISPUTED"}:
            for cp_n in cp_names:
                unresolved_cp_best_rank[cp_n] = max(unresolved_cp_best_rank.get(cp_n, 0), v_rank)

        if is_verified:
            verified_ids.update(all_refs)
            if len(all_refs) >= 2:
                bravest_co_refs.append(all_refs)
        elif is_contradicted:
            contradicted_ids.update(all_refs)
        else:
            qualified_ids.update(all_refs)

    # Resolve per-ref Bravest classifications deterministically by (verification_rank, specificity_rank).
    # Preserve conflicts if distinct categories tie at the highest (v_rank, s_rank).
    bravest_category_by_ref: dict[str, str] = {}
    for ref, cands in bravest_candidates_by_ref.items():
        best_vs = max((c[0], c[1]) for c in cands)
        top_cands = [c for c in cands if (c[0], c[1]) == best_vs]
        distinct_cats = sorted({c[3] for c in top_cands})
        if len(distinct_cats) == 1:
            bravest_category_by_ref[ref] = distinct_cats[0]
        else:
            bravest_classification_conflicts.append(
                {
                    "ref": ref,
                    "conflicting_categories": distinct_cats,
                    "finding_ids": [c[4] for c in top_cands],
                    "verification_rank": best_vs[0],
                    "specificity_rank": best_vs[1],
                }
            )

    # Resolve counterparty sets deterministically:
    # - A VERIFIED customer confirmation overrides an earlier QUALIFIED UNRESOLVED status.
    # - An OWNER_TRANSFER entity cannot remain a confirmed supplier.
    for cp_n, c_rank in customer_best_rank.items():
        if c_rank >= unresolved_cp_best_rank.get(cp_n, 0):
            confirmed_customers.add(cp_n)
    for cp_n, u_rank in unresolved_cp_best_rank.items():
        if cp_n not in confirmed_customers or u_rank > customer_best_rank.get(cp_n, 0):
            unresolved_cps.add(cp_n)
    for cp_n in supplier_best_rank:
        if cp_n not in owner_transfer_cps:
            confirmed_suppliers.add(cp_n)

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
        bravest_classification_conflicts=bravest_classification_conflicts,
        owner_interpretations=owner_interpretations or [],
        capex_or_purchase_node_ids=capex_or_purchase_ids,
        confirmed_customer_names=confirmed_customers,
        confirmed_supplier_names=confirmed_suppliers,
        unresolved_counterparty_names=unresolved_cps,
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
            active_loans_decl = decl.get("existing_loans.active_loans")
            if isinstance(active_loans_decl, dict):
                active_loans_val = active_loans_decl.get("value")
            else:
                active_loans_val = active_loans_decl
            if str(active_loans_val or "").strip().upper() in {"NONE", "NO", "NIL", "ZERO", "0", "NO EXISTING LOANS"}:
                dataset.explicit_zero_liabilities = True
            mach_decl = decl.get("assets_liabilities.machinery_equipment")
            if isinstance(mach_decl, dict):
                mach_val = mach_decl.get("value")
            else:
                mach_val = mach_decl
            if mach_val not in (None, "", []):
                dataset.declared_assets.append(
                    {
                        "name": str(mach_val),
                        "category": "MACHINERY_EQUIPMENT",
                        "provenance": "OWNER_DECLARED",
                        "source_refs": [str(node.get("node_id") or "")],
                    }
                )
            continue

        if ntype in {"Asset", "Machinery"}:
            dataset.supported_assets.append(
                {
                    "node_id": str(node.get("node_id") or ""),
                    "name": str(props.get("description") or props.get("name") or ntype),
                    "amount": str(_to_decimal(props.get("amount"))) if props.get("amount") is not None else None,
                    "provenance": str(node.get("evidence_classification") or "T3"),
                    "source_refs": [str(node.get("node_id") or "")],
                }
            )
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
        node_id_str = str(node.get("node_id"))
        exp_cat = (
            classify_expense_category(props, bravest_category=bravest_category_by_ref.get(node_id_str))
            if direction == "debit"
            else None
        )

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

    _reconcile_invoices_and_transactions(dataset, bravest_co_refs=bravest_co_refs)
    return dataset


def _norm_tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    cleaned = "".join(ch if ch.isalnum() else " " for ch in text.lower())
    return {t for t in cleaned.split() if len(t) >= 3 and t not in {"ltd", "pvt", "and", "the", "bank", "neft", "imps", "upi"}}


def _parse_iso_date(val: str | None) -> Any:
    if not val:
        return None
    from datetime import date

    s = str(val).strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _reconcile_invoices_and_transactions(
    dataset: FinancialEvidenceDataset,
    *,
    bravest_co_refs: list[set[str]] | None = None,
) -> None:
    """Conservatively reconcile sales invoices with bank credits without matching on amount alone."""
    inv_map = {i.node_id: i for i in dataset.invoices}
    tx_map = {t.node_id: t for t in dataset.transactions}
    already_settled_invs: set[str] = set()
    already_settled_txs: set[str] = set()

    for alloc in dataset.allocations:
        if str(alloc.get("status") or "").upper() in {"REJECTED", "CONTRADICTED"}:
            continue
        inv_id = str(alloc.get("invoice_id") or "")
        tx_id = str(alloc.get("transaction_id") or "")
        if inv_id and tx_id:
            already_settled_invs.add(inv_id)
            already_settled_txs.add(tx_id)
            inv_obj = inv_map.get(inv_id)
            dataset.reconciled_settlements.append(
                {
                    "invoice_id": inv_id,
                    "transaction_id": tx_id,
                    "invoice_amount": str(inv_obj.amount) if (inv_obj and inv_obj.amount is not None) else None,
                    "payment_amount": str(alloc.get("allocated_amount") or "0"),
                    "match_basis": "ALLOCATION_RECORD",
                    "source": "UPSTREAM_ALLOCATION",
                }
            )

    for rel in dataset.relationships:
        if rel.get("relationship_type") in {"SETTLES", "PAYS"} and rel.get("uncertainty_status") != "CONTRADICTED":
            if rel.get("source_node_type") == "Transaction" and rel.get("target_node_type") == "Invoice":
                tx_id = str(rel["source_node_id"])
                inv_id = str(rel["target_node_id"])
                if not any(s.get("transaction_id") == tx_id and s.get("invoice_id") == inv_id for s in dataset.reconciled_settlements):
                    tx_obj = tx_map.get(tx_id)
                    inv_obj = inv_map.get(inv_id)
                    amt = (rel.get("properties") or {}).get("amount") or (tx_obj.amount if tx_obj else None)
                    dataset.reconciled_settlements.append(
                        {
                            "invoice_id": inv_id,
                            "transaction_id": tx_id,
                            "invoice_amount": str(inv_obj.amount) if (inv_obj and inv_obj.amount is not None) else None,
                            "payment_amount": str(amt) if amt is not None else "0",
                            "match_basis": "GRAPH_SETTLES_EDGE",
                            "source": "GRAPH_EDGE",
                        }
                    )
                already_settled_txs.add(tx_id)
                already_settled_invs.add(inv_id)

    co_ref_sets = bravest_co_refs or []
    credit_txs = [t for t in dataset.transactions if t.direction == "credit" and t.amount is not None and t.verification_state != "CONTRADICTED"]

    for inv in dataset.invoices:
        if inv.direction != "credit" or inv.amount is None or inv.verification_state == "CONTRADICTED":
            continue
        if inv.node_id in already_settled_invs or inv.node_id in dataset.capex_or_purchase_node_ids:
            continue

        inv_num = str(inv.properties.get("invoice_number") or "").strip().lower()
        inv_cp_tokens = _norm_tokens(inv.counterparty_name)
        inv_date = _parse_iso_date(inv.transaction_date)

        candidates: list[tuple[MappedRecord, str]] = []
        for tx in credit_txs:
            if tx.node_id in already_settled_txs or tx.amount is None:
                continue
            if abs(inv.amount - tx.amount) > Decimal("0.01"):
                continue

            tx_ref = str(tx.properties.get("reference_number") or "").lower()
            tx_desc = f"{tx.description} {tx_ref}".lower()
            tx_cp_tokens = _norm_tokens(tx.counterparty_name) | _norm_tokens(tx.description)
            tx_date = _parse_iso_date(tx.transaction_date)

            has_inv_num = bool(inv_num and len(inv_num) >= 4 and inv_num in tx_desc)
            has_cp_overlap = bool(inv_cp_tokens and tx_cp_tokens and len(inv_cp_tokens & tx_cp_tokens) >= 1)
            date_delta_ok = (
                inv_date is not None
                and tx_date is not None
                and -2 <= (tx_date - inv_date).days <= 30
            )
            has_bravest_pair = any(inv.node_id in s and tx.node_id in s for s in co_ref_sets)

            if has_inv_num:
                candidates.append((tx, "AMOUNT_AND_INVOICE_REF"))
            elif has_bravest_pair:
                candidates.append((tx, "AMOUNT_AND_BRAVEST_VERIFICATION"))
            elif has_cp_overlap and date_delta_ok:
                candidates.append((tx, "AMOUNT_COUNTERPARTY_AND_DATE_WINDOW"))

        # Only accept unambiguous 1:1 corroborated matches; leave ambiguous ties unresolved.
        if len(candidates) == 1:
            matched_tx, basis = candidates[0]
            already_settled_invs.add(inv.node_id)
            already_settled_txs.add(matched_tx.node_id)
            dataset.reconciled_settlements.append(
                {
                    "invoice_id": inv.node_id,
                    "transaction_id": matched_tx.node_id,
                    "invoice_amount": str(inv.amount),
                    "payment_amount": str(matched_tx.amount),
                    "match_basis": basis,
                }
            )
