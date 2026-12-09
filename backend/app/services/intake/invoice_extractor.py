"""Multi-page invoice boundary detection, page-level extraction, and financial consistency validation."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any
import uuid


def _to_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        cleaned = str(val).replace(",", "").replace("₹", "").strip()
        return Decimal(cleaned)
    except (InvalidOperation, ValueError, TypeError):
        return None


def _norm_str(val: Any) -> str:
    return " ".join(str(val or "").strip().lower().split())


def split_pdf_into_pages(pdf_bytes: bytes) -> list[bytes]:
    """Split a PDF into individual 1-page PDF byte blobs using pdfseparate if available.

    Falls back to returning [pdf_bytes] when pdfseparate is unavailable or single-page.
    """
    if not pdf_bytes or not shutil.which("pdfseparate"):
        return [pdf_bytes]
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        src = tmp / "input.pdf"
        src.write_bytes(pdf_bytes)
        pattern = str(tmp / "page_%d.pdf")
        proc = subprocess.run(
            ["pdfseparate", str(src), pattern],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return [pdf_bytes]
        page_files = sorted(
            tmp.glob("page_*.pdf"),
            key=lambda p: int(p.stem.split("_")[1]),
        )
        if not page_files:
            return [pdf_bytes]
        return [p.read_bytes() for p in page_files]


@dataclass
class PageExtraction:
    """Extraction result for a single physical page."""

    page_number: int
    raw_text: str = ""
    fields: dict[str, Any] = field(default_factory=dict)
    field_confidences: dict[str, float] = field(default_factory=dict)


def validate_invoice_consistency(invoice: dict[str, Any]) -> dict[str, Any]:
    """Validate arithmetic & tax consistency without modifying source-reported values."""
    tol = Decimal("0.05")
    checks: dict[str, Any] = {}
    discrepancies: list[str] = []

    items = invoice.get("line_items") or []
    item_amounts = [_to_decimal(it.get("amount") or it.get("taxable_value")) for it in items if isinstance(it, dict)]
    valid_item_amounts = [a for a in item_amounts if a is not None]
    calc_items_sum = sum(valid_item_amounts, Decimal("0")) if valid_item_amounts else None

    src_subtotal = _to_decimal(invoice.get("subtotal"))
    src_taxable = _to_decimal(invoice.get("taxable_value"))
    base_value = src_taxable if src_taxable is not None else src_subtotal

    if calc_items_sum is not None and base_value is not None:
        diff = abs(calc_items_sum - base_value)
        status = "MATCH" if diff <= tol else "DISCREPANCY"
        if status == "DISCREPANCY":
            discrepancies.append(f"line_items_sum ({calc_items_sum}) != base_value ({base_value})")
        checks["line_items_vs_subtotal"] = {
            "calculated": str(calc_items_sum),
            "source_reported": str(base_value),
            "discrepancy": str(diff),
            "status": status,
        }

    cgst = _to_decimal(invoice.get("cgst_amount")) or Decimal("0")
    sgst = _to_decimal(invoice.get("sgst_amount")) or Decimal("0")
    igst = _to_decimal(invoice.get("igst_amount")) or Decimal("0")
    has_component_tax = any(
        _to_decimal(invoice.get(k)) is not None for k in ("cgst_amount", "sgst_amount", "igst_amount")
    )
    calc_tax = (cgst + sgst + igst) if has_component_tax else None
    src_tax_total = _to_decimal(invoice.get("total_tax"))

    if calc_tax is not None and src_tax_total is not None:
        diff = abs(calc_tax - src_tax_total)
        status = "MATCH" if diff <= tol else "DISCREPANCY"
        if status == "DISCREPANCY":
            discrepancies.append(f"cgst+sgst+igst ({calc_tax}) != total_tax ({src_tax_total})")
        checks["tax_components_vs_total_tax"] = {
            "calculated": str(calc_tax),
            "source_reported": str(src_tax_total),
            "discrepancy": str(diff),
            "status": status,
        }

    eff_tax = src_tax_total if src_tax_total is not None else calc_tax
    src_total = _to_decimal(invoice.get("total_amount"))
    if base_value is not None and eff_tax is not None and src_total is not None:
        calc_total = base_value + eff_tax
        diff = abs(calc_total - src_total)
        status = "MATCH" if diff <= tol else "DISCREPANCY"
        if status == "DISCREPANCY":
            discrepancies.append(f"base+tax ({calc_total}) != total_amount ({src_total})")
        checks["base_plus_tax_vs_total"] = {
            "calculated": str(calc_total),
            "source_reported": str(src_total),
            "discrepancy": str(diff),
            "status": status,
        }

    return {
        "status": "DISCREPANCY" if discrepancies else ("VALID" if checks else "INCOMPLETE"),
        "discrepancies": discrepancies,
        "checks": checks,
        "amount_in_words": invoice.get("amount_in_words"),
    }


def _merge_line_items(existing: list[dict[str, Any]], incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [*existing, *[x for x in incoming if isinstance(x, dict)]]


def group_pages_into_invoices(
    pages: list[PageExtraction], *, source_document_id: str = ""
) -> dict[str, Any]:
    """Detect invoice boundaries across pages and assemble isolated invoice records."""
    if not pages:
        return {
            "invoices": [],
            "page_extractions": [],
            "multiple_invoices_detected": False,
            "requires_review": True,
            "review_reasons": ["No pages extracted."],
        }

    invoices: list[dict[str, Any]] = []
    page_extractions: list[dict[str, Any]] = []
    review_reasons: list[str] = []

    current: dict[str, Any] | None = None

    for p in pages:
        f = p.fields or {}
        inv_no = f.get("invoice_number") or f.get("invoice_no")
        inv_date = f.get("invoice_date") or f.get("date")
        seller = f.get("seller_name") or f.get("seller") or f.get("vendor_name")
        seller_gstin = f.get("seller_gstin") or f.get("gstin")
        buyer = f.get("buyer_name") or f.get("buyer") or f.get("customer_name")
        items = list(f.get("line_items") or f.get("items") or f.get("transactions") or [])
        total = f.get("total_amount") if f.get("total_amount") is not None else f.get("net_payable")
        subtotal = f.get("subtotal")
        taxable = f.get("taxable_value")
        cgst = f.get("cgst_amount")
        sgst = f.get("sgst_amount")
        igst = f.get("igst_amount")
        total_tax = f.get("total_tax") if f.get("total_tax") is not None else f.get("tax_amount")
        words = f.get("amount_in_words")

        start_new = False
        ambiguous = False
        reason = ""

        if current is None:
            start_new = True
        else:
            prev_no = _norm_str(current.get("invoice_number"))
            curr_no = _norm_str(inv_no)
            prev_seller = _norm_str(current.get("seller_name"))
            curr_seller = _norm_str(seller)
            prev_date = _norm_str(current.get("invoice_date"))
            curr_date = _norm_str(inv_date)

            if curr_no and prev_no and curr_no != prev_no:
                start_new = True
            elif curr_seller and prev_seller and curr_seller != prev_seller:
                start_new = True
                if curr_no and prev_no and curr_no == prev_no:
                    ambiguous = True
                    reason = f"Page {p.page_number} has same invoice_number '{inv_no}' but different seller '{seller}'."
            elif curr_date and prev_date and curr_date != prev_date:
                start_new = True
            elif not curr_no and not curr_seller and total is not None and current.get("total_amount") is not None:
                # Both pages have independent totals without shared invoice_number -> ambiguous boundary
                start_new = True
                ambiguous = True
                reason = f"Page {p.page_number} has an independent total without matching invoice_number."

        if start_new:
            inv_id = f"inv_{uuid.uuid4().hex[:10]}"
            unresolved = [
                k
                for k, v in (
                    ("invoice_number", inv_no),
                    ("invoice_date", inv_date),
                    ("seller_name", seller),
                    ("subtotal", subtotal),
                    ("taxable_value", taxable),
                    ("total_tax", total_tax),
                    ("total_amount", total),
                )
                if v is None
            ]
            current = {
                "invoice_id": inv_id,
                "source_document_id": source_document_id,
                "page_numbers": [p.page_number],
                "invoice_number": inv_no,
                "invoice_date": inv_date,
                "seller_name": seller,
                "seller_gstin": seller_gstin,
                "buyer_name": buyer,
                "line_items": [x for x in items if isinstance(x, dict)],
                "subtotal": subtotal,
                "taxable_value": taxable,
                "cgst_amount": cgst,
                "sgst_amount": sgst,
                "igst_amount": igst,
                "total_tax": total_tax,
                "total_amount": total,
                "amount_in_words": words,
                "field_confidences": dict(p.field_confidences),
                "unresolved_fields": unresolved,
                "requires_review": ambiguous,
                "review_reason": reason or None,
            }
            invoices.append(current)
            if ambiguous and reason:
                review_reasons.append(reason)
        else:
            assert current is not None
            current["page_numbers"].append(p.page_number)
            current["line_items"] = _merge_line_items(current["line_items"], items)
            # Fill missing header/summary fields from continuation page without overwriting existing
            for k, v in (
                ("invoice_number", inv_no),
                ("invoice_date", inv_date),
                ("seller_name", seller),
                ("seller_gstin", seller_gstin),
                ("buyer_name", buyer),
                ("subtotal", subtotal),
                ("taxable_value", taxable),
                ("cgst_amount", cgst),
                ("sgst_amount", sgst),
                ("igst_amount", igst),
                ("total_tax", total_tax),
                ("total_amount", total),
                ("amount_in_words", words),
            ):
                if current.get(k) is None and v is not None:
                    current[k] = v
            current["field_confidences"].update(p.field_confidences)
            current["unresolved_fields"] = [
                k
                for k in (
                    "invoice_number",
                    "invoice_date",
                    "seller_name",
                    "subtotal",
                    "taxable_value",
                    "total_tax",
                    "total_amount",
                )
                if current.get(k) is None
            ]

        page_extractions.append(
            {
                "page_number": p.page_number,
                "ocr_text": p.raw_text,
                "invoice_number": inv_no,
                "seller_name": seller,
                "invoice_id": current["invoice_id"],
                "field_confidences": dict(p.field_confidences),
                "requires_review": ambiguous,
            }
        )

    for inv in invoices:
        val = validate_invoice_consistency(inv)
        inv["validation"] = val
        if val["status"] == "DISCREPANCY":
            inv["requires_review"] = True
            review_reasons.extend(val["discrepancies"])

    return {
        "invoices": invoices,
        "page_extractions": page_extractions,
        "multiple_invoices_detected": len(invoices) > 1,
        "requires_review": any(inv.get("requires_review") for inv in invoices),
        "review_reasons": review_reasons,
    }
