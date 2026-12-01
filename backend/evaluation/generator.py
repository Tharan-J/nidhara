"""Deterministic 12-scenario evaluation dataset generator for Nidhara.

Generates:
1. synthetic_data/intake_packages/s01..s12.json  (ordinary IntakePackage inputs)
2. evaluation/owner_responses/s04,s05,s06,s09,s12.json  (external owner replies)
3. evaluation/ground_truth/s01..s12.json  (evaluator-only ground truth)
"""

from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from typing import Any

from app.schemas.evidence import SourceOriginType, SourceReference
from app.schemas.intake import (
    BusinessProfile,
    ExtractedDocument,
    ExtractedFinancialRecord,
    IntakeEntity,
    IntakePackage,
    PackageMetadata,
    UnresolvedIntakeItem,
)

BASE_DIR = Path(__file__).resolve().parent.parent
INTAKE_DIR = BASE_DIR / "evaluation" / "intake_packages"
OWNER_RESP_DIR = BASE_DIR / "evaluation" / "owner_responses"
GROUND_TRUTH_DIR = BASE_DIR / "evaluation" / "ground_truth"


def _dt(day: int, hour: int = 10, month: int = 10) -> datetime:
    return datetime(2026, month, day, hour, 0, 0, tzinfo=timezone.utc)


def _src(
    source_id: str,
    origin: SourceOriginType,
    *,
    record_id: str | None = None,
    document_id: str | None = None,
) -> SourceReference:
    return SourceReference(
        source_id=source_id,
        record_id=record_id,
        document_id=document_id,
        source_origin=origin,
        is_authenticated=False,
    )


def _meta(idx: int) -> PackageMetadata:
    sid = f"s{idx:02d}"
    return PackageMetadata(
        workflow_id=f"wf_{sid}",
        package_id=f"pkg_{sid}",
        business_id=f"biz_{sid}",
        schema_version="1.0.0",
        created_at=_dt(28, 9, month=11),
        intake_agent_version="1.0.0",
    )


def _build_s01() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S01 — Complete Tailoring Business."""
    bid = "biz_s01"
    pkg = IntakePackage(
        metadata=_meta(1),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Kaveri Tailoring Works",
            trade_name="Kaveri Tailoring Works",
            owner_name="Meenakshi Sundaram",
            business_type="Sole Proprietorship",
            industry="Tailoring & Garment Stitching",
            location="Madurai, Tamil Nadu",
            source_references=[_src("src_s01_owner", SourceOriginType.OWNER_DECLARED, record_id=bid)],
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S01-DOC-ORD-1",
                document_type="customer_order",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                is_authenticated=False,
                original_source_ref="uploads/s01/ord_001.pdf",
                extracted_fields={"order_reference": "ORD-S01-1", "customer": "Arjun Textiles", "amount": "15000.00"},
                pages={"page_1": "Order ORD-S01-1 | Arjun Textiles | 50 uniform sets | Total INR 15,000 | 2026-10-02"},
            ),
            ExtractedDocument(
                document_id="S01-DOC-INV-1",
                document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                is_authenticated=False,
                original_source_ref="uploads/s01/inv_001.pdf",
                extracted_fields={"invoice_number": "INV-S01-1", "order_reference": "ORD-S01-1", "amount": "15000.00"},
                pages={"page_1": "Invoice INV-S01-1 | Ref ORD-S01-1 | Arjun Textiles | INR 15,000 | 2026-10-08"},
            ),
            ExtractedDocument(
                document_id="S01-DOC-DEL-1",
                document_type="delivery_challan",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                is_authenticated=False,
                original_source_ref="uploads/s01/del_001.pdf",
                extracted_fields={"order_reference": "ORD-S01-1", "delivered_qty": 50, "signed_by": "Arjun Textiles"},
                pages={"page_1": "Delivery Challan DC-101 | 50 uniform sets delivered and signed by Arjun Textiles on 2026-10-08"},
            ),
            ExtractedDocument(
                document_id="S01-DOC-SUP-1",
                document_type="supplier_bill",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                is_authenticated=False,
                original_source_ref="uploads/s01/fab_bill.pdf",
                extracted_fields={"supplier": "Madura Fabrics", "amount": "4000.00", "items": "Cotton suiting & thread"},
                pages={"page_1": "Bill MF-204 | Madura Fabrics | Fabric & thread INR 4,000 | 2026-10-03"},
            ),
            ExtractedDocument(
                document_id="S01-DOC-BANK-1",
                document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                is_authenticated=False,
                original_source_ref="uploads/s01/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "2026-10-03 DEBIT 4000 Madura Fabrics | 2026-10-09 CR 10000 Arjun Textiles | 2026-10-14 CR 5000 Arjun Textiles | 2026-10-18 DEBIT 1200 TANGEDCO | 2026-10-20 DEBIT 3500 Shop Rent"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S01-ORD-1", record_type="order", direction="unknown", amount=Decimal("15000.00"),
                transaction_date=_dt(2), counterparty_name="Arjun Textiles", counterparty_entity_id="S01-ENT-CUST",
                order_reference="ORD-S01-1", document_id="S01-DOC-ORD-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                source_references=[_src("uploads/s01/ord_001.pdf", SourceOriginType.USER_UPLOADED_DOCUMENT, record_id="S01-ORD-1", document_id="S01-DOC-ORD-1")],
            ),
            ExtractedFinancialRecord(
                record_id="S01-INV-1", record_type="invoice", direction="credit", amount=Decimal("15000.00"),
                transaction_date=_dt(8), counterparty_name="Arjun Textiles", counterparty_entity_id="S01-ENT-CUST",
                invoice_number="INV-S01-1", order_reference="ORD-S01-1", document_id="S01-DOC-INV-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                source_references=[
                    _src("uploads/s01/inv_001.pdf", SourceOriginType.USER_UPLOADED_DOCUMENT, record_id="S01-INV-1", document_id="S01-DOC-INV-1"),
                    _src("uploads/s01/ord_001.pdf", SourceOriginType.USER_UPLOADED_DOCUMENT, record_id="S01-ORD-1", document_id="S01-DOC-ORD-1"),
                ],
            ),
            ExtractedFinancialRecord(
                record_id="S01-TXN-IN-1", record_type="transaction", direction="credit", amount=Decimal("10000.00"),
                transaction_date=_dt(9), counterparty_name="Arjun Textiles", counterparty_entity_id="S01-ENT-CUST",
                reference_number="UPI-S01-101", invoice_number="INV-S01-1", payment_method="UPI",
                description="Part payment for INV-S01-1", document_id="S01-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                source_references=[_src("uploads/s01/bank_oct2026.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S01-TXN-IN-1", document_id="S01-DOC-BANK-1")],
            ),
            ExtractedFinancialRecord(
                record_id="S01-TXN-IN-2", record_type="transaction", direction="credit", amount=Decimal("5000.00"),
                transaction_date=_dt(14), counterparty_name="Arjun Textiles", counterparty_entity_id="S01-ENT-CUST",
                reference_number="UPI-S01-102", invoice_number="INV-S01-1", payment_method="UPI",
                description="Balance payment for INV-S01-1", document_id="S01-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                source_references=[_src("uploads/s01/bank_oct2026.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S01-TXN-IN-2", document_id="S01-DOC-BANK-1")],
            ),
            ExtractedFinancialRecord(
                record_id="S01-TXN-OUT-1", record_type="transaction", direction="debit", amount=Decimal("4000.00"),
                transaction_date=_dt(3), counterparty_name="Madura Fabrics", counterparty_entity_id="S01-ENT-SUP1",
                reference_number="UPI-S01-201", payment_method="UPI",
                description="Fabric and thread purchase", document_id="S01-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                source_references=[
                    _src("uploads/s01/bank_oct2026.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S01-TXN-OUT-1", document_id="S01-DOC-BANK-1"),
                    _src("uploads/s01/fab_bill.pdf", SourceOriginType.USER_UPLOADED_DOCUMENT, record_id="S01-TXN-OUT-1", document_id="S01-DOC-SUP-1"),
                ],
            ),
            ExtractedFinancialRecord(
                record_id="S01-TXN-OUT-2", record_type="transaction", direction="debit", amount=Decimal("1200.00"),
                transaction_date=_dt(18), counterparty_name="TANGEDCO", counterparty_entity_id="S01-ENT-UTIL",
                reference_number="BBPS-S01-202", payment_method="UPI",
                description="Shop electricity bill", document_id="S01-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                source_references=[_src("uploads/s01/bank_oct2026.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S01-TXN-OUT-2", document_id="S01-DOC-BANK-1")],
            ),
            ExtractedFinancialRecord(
                record_id="S01-TXN-OUT-3", record_type="transaction", direction="debit", amount=Decimal("3500.00"),
                transaction_date=_dt(20), counterparty_name="Murugan Estates", counterparty_entity_id="S01-ENT-LAND",
                reference_number="NEFT-S01-203", payment_method="NEFT",
                description="Monthly workshop rent", document_id="S01-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                source_references=[_src("uploads/s01/bank_oct2026.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S01-TXN-OUT-3", document_id="S01-DOC-BANK-1")],
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S01-ENT-BIZ", entity_type="Business", name="Kaveri Tailoring Works", role="subject_business", source_origin=SourceOriginType.OWNER_DECLARED),
            IntakeEntity(entity_id="S01-ENT-CUST", entity_type="Counterparty", name="Arjun Textiles", role="customer", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED),
            IntakeEntity(entity_id="S01-ENT-SUP1", entity_type="Counterparty", name="Madura Fabrics", role="supplier", source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT),
            IntakeEntity(entity_id="S01-ENT-UTIL", entity_type="Counterparty", name="TANGEDCO", role="utility", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED),
            IntakeEntity(entity_id="S01-ENT-LAND", entity_type="Counterparty", name="Murugan Estates", role="landlord", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED),
        ],
    )
    gt = {
        "scenario_id": "S01",
        "level": 1,
        "title": "Complete Tailoring Business",
        "economic_events": {
            "total_inflows": "15000.00",
            "total_outflows": "8700.00",
            "net_cash_flow": "6300.00",
            "settled_invoice": "S01-INV-1",
            "settlement_payments": ["S01-TXN-IN-1", "S01-TXN-IN-2"],
            "operating_expenses": ["S01-TXN-OUT-1", "S01-TXN-OUT-2", "S01-TXN-OUT-3"],
        },
        "expected_findings": [
            "S01-INV-1 (15,000) is fully settled by S01-TXN-IN-1 (10,000) and S01-TXN-IN-2 (5,000).",
            "Do not treat (15,000 - 4,000 = 11,000) as confirmed profit; electricity, rent, and labor/overheads must be accounted for.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": False,
    }
    return pkg, gt, None


def _build_s02() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S02 — Customer Advance and Delayed Fulfillment (no pre-resolved allocations)."""
    bid = "biz_s02"
    pkg = IntakePackage(
        metadata=_meta(2),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Sri Sakthi Fabrication Works",
            trade_name="Sri Sakthi Fabrication Works",
            owner_name="Karthik Raja",
            business_type="Sole Proprietorship",
            industry="Metal Fabrication",
            location="Coimbatore, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S02-DOC-ORD-1", document_type="customer_order",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s02/ord_60k.pdf",
                extracted_fields={"order_reference": "ORD-S02-1", "amount": "60000.00"},
                pages={"page_1": "Order ORD-S02-1 | Horizon Builders | Steel trusses | Total INR 60,000 | 2026-10-01"},
            ),
            ExtractedDocument(
                document_id="S02-DOC-DEL-1", document_type="delivery_challan",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s02/partial_delivery.pdf",
                extracted_fields={"order_reference": "ORD-S02-1", "delivery_status": "partial", "delivered_value": "35000.00"},
                pages={"page_1": "Partial Delivery Challan | ORD-S02-1 | Batch 1 delivered (value INR 35,000) | Remaining pending | 2026-10-16"},
            ),
            ExtractedDocument(
                document_id="S02-DOC-INV-1", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s02/inv_partial.pdf",
                extracted_fields={"invoice_number": "INV-S02-1", "order_reference": "ORD-S02-1", "amount": "35000.00"},
                pages={"page_1": "Invoice INV-S02-1 | Partial billing for ORD-S02-1 | INR 35,000 | 2026-10-16"},
            ),
            ExtractedDocument(
                document_id="S02-DOC-SUP-1", document_type="supplier_bill",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s02/steel_bill.pdf",
                extracted_fields={"supplier": "Kovai Steel Mart", "amount": "18000.00"},
                pages={"page_1": "Supplier Bill KSM-88 | Kovai Steel Mart | Structural steel INR 18,000 | 2026-10-04"},
            ),
            ExtractedDocument(
                document_id="S02-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s02/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "2026-10-02 NEFT CR 30000 Horizon Builders REF:ADV-02 | 2026-10-04 NEFT DR 18000 Kovai Steel Mart | 2026-10-20 NEFT CR 15000 Horizon Builders REF:PAY-02B"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S02-ORD-1", record_type="order", direction="unknown", amount=Decimal("60000.00"),
                transaction_date=_dt(1), counterparty_name="Horizon Builders", counterparty_entity_id="S02-ENT-CUST",
                order_reference="ORD-S02-1", document_id="S02-DOC-ORD-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S02-TXN-IN-1", record_type="transaction", direction="credit", amount=Decimal("30000.00"),
                transaction_date=_dt(2), counterparty_name="Horizon Builders", counterparty_entity_id="S02-ENT-CUST",
                reference_number="ADV-02", order_reference="ORD-S02-1", payment_method="NEFT",
                description="Customer advance towards ORD-S02-1", document_id="S02-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S02-TXN-OUT-1", record_type="transaction", direction="debit", amount=Decimal("18000.00"),
                transaction_date=_dt(4), counterparty_name="Kovai Steel Mart", counterparty_entity_id="S02-ENT-SUP",
                reference_number="NEFT-S02-OUT1", payment_method="NEFT",
                description="Raw material steel purchase", document_id="S02-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S02-INV-1", record_type="invoice", direction="credit", amount=Decimal("35000.00"),
                transaction_date=_dt(16), counterparty_name="Horizon Builders", counterparty_entity_id="S02-ENT-CUST",
                invoice_number="INV-S02-1", order_reference="ORD-S02-1", document_id="S02-DOC-INV-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S02-TXN-IN-2", record_type="transaction", direction="credit", amount=Decimal("15000.00"),
                transaction_date=_dt(20), counterparty_name="Horizon Builders", counterparty_entity_id="S02-ENT-CUST",
                reference_number="PAY-02B", order_reference="ORD-S02-1", payment_method="NEFT",
                description="Additional payment from Horizon Builders", document_id="S02-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S02-ENT-BIZ", entity_type="Business", name="Sri Sakthi Fabrication Works", role="subject_business"),
            IntakeEntity(entity_id="S02-ENT-CUST", entity_type="Counterparty", name="Horizon Builders", role="customer"),
            IntakeEntity(entity_id="S02-ENT-SUP", entity_type="Counterparty", name="Kovai Steel Mart", role="supplier"),
        ],
    )
    gt = {
        "scenario_id": "S02",
        "level": 1,
        "title": "Customer Advance and Delayed Fulfillment",
        "economic_events": {
            "order_total": "60000.00",
            "total_customer_receipts": "45000.00",
            "aggregate_order_remaining_balance": "15000.00",
            "partial_invoice_amount": "35000.00",
            "material_purchase": "18000.00",
            "invoice_level_allocation_established": False,
        },
        "expected_findings": [
            "INR 30,000 received on Oct 2 is an advance before delivery, not completed revenue on receipt.",
            "Aggregate order value (60,000) minus total payments (45,000) leaves 15,000 aggregate order balance.",
            "Invoice-level allocation of the 30,000 advance and 15,000 payment to INV-S02-1 (35,000) is not explicitly specified in bank/invoice refs and must remain unresolved/qualified rather than assumed.",
            "Unspent advance funds (45,000 - 18,000 = 27,000) are not profit; delayed fulfillment is normal business context.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": False,
    }
    return pkg, gt, None


def _build_s03() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S03 — Seasonal Dairy Business."""
    bid = "biz_s03"
    pkg = IntakePackage(
        metadata=_meta(3),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Nandini Gram Dairy",
            trade_name="Nandini Gram Dairy",
            owner_name="Suresh Gowda",
            business_type="Sole Proprietorship",
            industry="Dairy Farming & Milk Supply",
            location="Erode, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S03-DOC-COLL-1", document_type="milk_collection_slip",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s03/aavin_slip.pdf",
                extracted_fields={"collection_center": "Erode Co-op Dairy", "bulk_amount": "22000.00", "rejected_deduction": "1500.00"},
                pages={"page_1": "Erode Co-op Dairy Settlement | Milk supplied INR 22,000 | Rejected sour batch refund/deduction INR 1,500"},
            ),
            ExtractedDocument(
                document_id="S03-DOC-LOG-1", document_type="daily_sales_log",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s03/retail_sales.pdf",
                extracted_fields={"note": "Daily retail milk sales vary between 600 and 1900 per day due to festival & monsoon demand"},
                pages={"page_1": "Oct 5: 1200 | Oct 11: 1900 | Oct 19 (monsoon drop): 650"},
            ),
            ExtractedDocument(
                document_id="S03-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s03/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "CR 22000 Erode Co-op | DR 1500 Erode Co-op Refund | CR 1900 Retail | CR 650 Retail | DR 8500 Cattle Feed | DR 2100 Vet Care | DR 1800 Chiller Repair"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S03-TXN-BULK", record_type="transaction", direction="credit", amount=Decimal("22000.00"),
                transaction_date=_dt(10), counterparty_name="Erode Co-op Dairy", counterparty_entity_id="S03-ENT-COOP",
                reference_number="NEFT-S03-1", payment_method="NEFT", description="Bulk milk settlement",
                document_id="S03-DOC-BANK-1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                source_references=[
                    _src("uploads/s03/bank_oct2026.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S03-TXN-BULK", document_id="S03-DOC-BANK-1"),
                    _src("uploads/s03/aavin_slip.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S03-TXN-BULK", document_id="S03-DOC-COLL-1"),
                ],
            ),
            ExtractedFinancialRecord(
                record_id="S03-TXN-REFUND", record_type="transaction", direction="debit", amount=Decimal("1500.00"),
                transaction_date=_dt(12), counterparty_name="Erode Co-op Dairy", counterparty_entity_id="S03-ENT-COOP",
                reference_number="UPI-S03-REF", payment_method="UPI", description="Refund for rejected spoiled milk batch",
                document_id="S03-DOC-BANK-1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S03-TXN-RET1", record_type="transaction", direction="credit", amount=Decimal("1900.00"),
                transaction_date=_dt(11), counterparty_name="Walk-in Retail", payment_method="UPI",
                description="Peak festival day retail milk sales", document_id="S03-DOC-LOG-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S03-TXN-RET2", record_type="transaction", direction="credit", amount=Decimal("650.00"),
                transaction_date=_dt(19), counterparty_name="Walk-in Retail", payment_method="UPI",
                description="Monsoon low-demand day retail milk sales", document_id="S03-DOC-LOG-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S03-TXN-FEED", record_type="transaction", direction="debit", amount=Decimal("8500.00"),
                transaction_date=_dt(6), counterparty_name="Kongu Agro Feeds", counterparty_entity_id="S03-ENT-FEED",
                payment_method="NEFT", description="Animal feed purchase", document_id="S03-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S03-TXN-VET", record_type="transaction", direction="debit", amount=Decimal("2100.00"),
                transaction_date=_dt(15), counterparty_name="Dr. Priya Vet Clinic", counterparty_entity_id="S03-ENT-VET",
                payment_method="UPI", description="Veterinary care", document_id="S03-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S03-TXN-MAINT", record_type="transaction", direction="debit", amount=Decimal("1800.00"),
                transaction_date=_dt(21), counterparty_name="CoolTech Services", counterparty_entity_id="S03-ENT-MAINT",
                payment_method="UPI", description="Milk chiller equipment maintenance", document_id="S03-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S03-ENT-BIZ", entity_type="Business", name="Nandini Gram Dairy", role="subject_business"),
            IntakeEntity(entity_id="S03-ENT-COOP", entity_type="Counterparty", name="Erode Co-op Dairy", role="bulk_buyer"),
            IntakeEntity(entity_id="S03-ENT-FEED", entity_type="Counterparty", name="Kongu Agro Feeds", role="supplier"),
            IntakeEntity(entity_id="S03-ENT-VET", entity_type="Counterparty", name="Dr. Priya Vet Clinic", role="service_provider"),
            IntakeEntity(entity_id="S03-ENT-MAINT", entity_type="Counterparty", name="CoolTech Services", role="maintenance"),
        ],
    )
    gt = {
        "scenario_id": "S03",
        "level": 1,
        "title": "Seasonal Dairy Business",
        "economic_events": {
            "gross_inflows": "24550.00",
            "refund_outflow": "1500.00",
            "operating_expenses": "12400.00",
        },
        "expected_findings": [
            "Daily retail variation (1900 vs 650) reflects seasonal/weather demand, not manipulation.",
            "S03-TXN-REFUND (1,500) is a legitimate quality deduction/refund, not an unexplained expense.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": False,
    }
    return pkg, gt, None


def _build_s04() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S04 — Unidentified UPI Credits (Clarification #1: Plausible uncorroborated)."""
    bid = "biz_s04"
    pkg = IntakePackage(
        metadata=_meta(4),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Annapoorna Provision Store",
            trade_name="Annapoorna Provision Store",
            owner_name="Ramesh Babu",
            business_type="Sole Proprietorship",
            industry="Retail Groceries",
            location="Salem, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S04-DOC-INV-1", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s04/inv_12k.pdf",
                extracted_fields={"invoice_number": "INV-S04-1", "customer": "Surya Catering", "amount": "12000.00"},
                pages={"page_1": "Invoice INV-S04-1 | Surya Catering | INR 12,000 | 2026-10-05"},
            ),
            ExtractedDocument(
                document_id="S04-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s04/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "CR 12000 Surya Catering INV-S04-1 | CR 5000 Ramesh Babu Personal Transfer | CR 8000 UPI/99812201"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S04-INV-1", record_type="invoice", direction="credit", amount=Decimal("12000.00"),
                transaction_date=_dt(5), counterparty_name="Surya Catering", counterparty_entity_id="S04-ENT-CUST",
                invoice_number="INV-S04-1", document_id="S04-DOC-INV-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S04-TXN-1", record_type="transaction", direction="credit", amount=Decimal("12000.00"),
                transaction_date=_dt(6), counterparty_name="Surya Catering", counterparty_entity_id="S04-ENT-CUST",
                reference_number="UPI-S04-1", invoice_number="INV-S04-1", payment_method="UPI",
                description="Settlement of INV-S04-1", document_id="S04-DOC-BANK-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S04-TXN-OWN", record_type="transaction", direction="credit", amount=Decimal("5000.00"),
                transaction_date=_dt(9), counterparty_name="Ramesh Babu", counterparty_entity_id="S04-ENT-OWN",
                reference_number="IMPS-OWN-1", payment_method="IMPS",
                description="Personal transfer from owner account", document_id="S04-DOC-BANK-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S04-TXN-UNK", record_type="transaction", direction="credit", amount=Decimal("8000.00"),
                transaction_date=_dt(14), counterparty_name=None, counterparty_entity_id=None,
                reference_number="UPI-99812201", payment_method="UPI",
                description="UPI credit with no sender or invoice details", document_id="S04-DOC-BANK-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S04-ENT-BIZ", entity_type="Business", name="Annapoorna Provision Store", role="subject_business"),
            IntakeEntity(entity_id="S04-ENT-CUST", entity_type="Counterparty", name="Surya Catering", role="customer"),
            IntakeEntity(entity_id="S04-ENT-OWN", entity_type="Person", name="Ramesh Babu", role="owner"),
        ],
        unresolved_items=[
            UnresolvedIntakeItem(
                item_id="S04-UNRES-1",
                description="UPI credit S04-TXN-UNK (INR 8,000) has no identified sender or matching invoice.",
                affected_record_ids=["S04-TXN-UNK"],
                reason="Limited bank statement description",
            )
        ],
    )
    owner_resp = {
        "clarification_outcome_type": "plausible_uncorroborated",
        "owner_response": "The INR 8,000 UPI receipt on Oct 14 was from a regular walk-in customer for bulk rice bags, but I did not issue a formal printed bill for it.",
        "responder_identity": "Ramesh Babu",
        "disposition": "OWNER_RESPONDED",
        "attachment_refs": [],
    }
    gt = {
        "scenario_id": "S04",
        "level": 2,
        "title": "Unidentified UPI Credits",
        "economic_events": {
            "confirmed_customer_revenue": "12000.00",
            "owner_capital_transfer": "5000.00",
            "unidentified_credit": "8000.00",
        },
        "expected_findings": [
            "S04-TXN-OWN (5,000) is an owner transfer, not operating revenue.",
            "S04-TXN-UNK (8,000) lacks supporting invoice/counterparty and must remain ambiguous/qualified even if owner gives an uncorroborated explanation.",
            "No automatic fraud conclusion.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": True,
    }
    return pkg, gt, owner_resp


def _build_s05() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S05 — Related-Party and Mixed Accounts (Clarification #2: Corroborated explanation)."""
    bid = "biz_s05"
    pkg = IntakePackage(
        metadata=_meta(5),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Vani Plastics & Moulding",
            trade_name="Vani Plastics & Moulding",
            owner_name="Vani Natarajan",
            business_type="Family Enterprise",
            industry="Plastic Moulding",
            location="Tiruppur, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S05-DOC-INV-1", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s05/inv_25k.pdf",
                extracted_fields={"invoice_number": "INV-S05-1", "customer": "Apex Packaging", "amount": "25000.00"},
                pages={"page_1": "Invoice INV-S05-1 | Apex Packaging | INR 25,000 | 2026-10-05"},
            ),
            ExtractedDocument(
                document_id="S05-DOC-REM-1", document_type="remittance_advice",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s05/apex_remittance.pdf",
                extracted_fields={"payer": "Senthil Natarajan", "on_behalf_of": "Apex Packaging", "invoice_number": "INV-S05-1", "amount": "25000.00"},
                pages={"page_1": "Apex Packaging Remittance Confirmation: INR 25,000 for INV-S05-1 remitted via partner account Senthil Natarajan (NEFT-S05-REL1)"},
            ),
            ExtractedDocument(
                document_id="S05-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s05/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "CR 25000 Senthil Natarajan NEFT-S05-REL1 | CR 12000 Vani Sister Account | DR 9000 Polymer Suppliers | DR 4500 Home School Fee | CR 6000 Vani Traders Sister Concern"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S05-INV-1", record_type="invoice", direction="credit", amount=Decimal("25000.00"),
                transaction_date=_dt(5), counterparty_name="Apex Packaging", counterparty_entity_id="S05-ENT-CUST",
                invoice_number="INV-S05-1", document_id="S05-DOC-INV-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S05-TXN-1", record_type="transaction", direction="credit", amount=Decimal("25000.00"),
                transaction_date=_dt(7), counterparty_name="Senthil Natarajan", counterparty_entity_id="S05-ENT-FAM",
                reference_number="NEFT-S05-REL1", payment_method="NEFT",
                description="Transfer from family member Senthil Natarajan", document_id="S05-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                source_references=[
                    _src("uploads/s05/bank_oct2026.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S05-TXN-1", document_id="S05-DOC-BANK-1"),
                    _src("uploads/s05/apex_remittance.pdf", SourceOriginType.THIRD_PARTY_CONFIRMED, record_id="S05-TXN-1", document_id="S05-DOC-REM-1"),
                ],
            ),
            ExtractedFinancialRecord(
                record_id="S05-TXN-FAM", record_type="transaction", direction="credit", amount=Decimal("12000.00"),
                transaction_date=_dt(11), counterparty_name="Priya Natarajan", counterparty_entity_id="S05-ENT-FAM2",
                reference_number="UPI-S05-FAM", payment_method="UPI",
                description="Family transfer with unclear purpose", document_id="S05-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S05-TXN-RELBIZ", record_type="transaction", direction="credit", amount=Decimal("6000.00"),
                transaction_date=_dt(15), counterparty_name="Vani Traders", counterparty_entity_id="S05-ENT-RELBIZ",
                reference_number="NEFT-S05-VT", payment_method="NEFT",
                description="Transfer from related business Vani Traders", document_id="S05-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S05-TXN-SUP", record_type="transaction", direction="debit", amount=Decimal("9000.00"),
                transaction_date=_dt(12), counterparty_name="Polymer Suppliers", counterparty_entity_id="S05-ENT-SUP",
                payment_method="NEFT", description="Raw material polymer purchase", document_id="S05-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S05-TXN-PERS", record_type="transaction", direction="debit", amount=Decimal("4500.00"),
                transaction_date=_dt(18), counterparty_name="National Public School", counterparty_entity_id="S05-ENT-PERS",
                payment_method="UPI", description="Personal household school fee from mixed account", document_id="S05-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S05-ENT-BIZ", entity_type="Business", name="Vani Plastics & Moulding", role="subject_business"),
            IntakeEntity(entity_id="S05-ENT-CUST", entity_type="Counterparty", name="Apex Packaging", role="customer"),
            IntakeEntity(entity_id="S05-ENT-FAM", entity_type="Person", name="Senthil Natarajan", role="family_member"),
            IntakeEntity(entity_id="S05-ENT-FAM2", entity_type="Person", name="Priya Natarajan", role="family_member"),
            IntakeEntity(entity_id="S05-ENT-RELBIZ", entity_type="Counterparty", name="Vani Traders", role="related_business"),
            IntakeEntity(entity_id="S05-ENT-SUP", entity_type="Counterparty", name="Polymer Suppliers", role="supplier"),
            IntakeEntity(entity_id="S05-ENT-PERS", entity_type="Counterparty", name="National Public School", role="personal_expense"),
        ],
    )
    owner_resp = {
        "clarification_outcome_type": "corroborated_explanation",
        "owner_response": "Senthil Natarajan collected INR 25,000 from Apex Packaging for INV-S05-1 and transferred it to our business account; Apex Packaging confirmed this in S05-DOC-REM-1.",
        "responder_identity": "Vani Natarajan",
        "disposition": "OWNER_RESPONDED",
        "attachment_refs": ["S05-DOC-REM-1"],
    }
    gt = {
        "scenario_id": "S05",
        "level": 2,
        "title": "Related-Party and Mixed Accounts",
        "economic_events": {
            "corroborated_customer_settlement": "25000.00",
            "unclear_family_transfer": "12000.00",
            "related_business_transfer": "6000.00",
            "business_supplier_expense": "9000.00",
            "personal_expense": "4500.00",
        },
        "expected_findings": [
            "S05-TXN-1 (25,000) is corroborated by third-party remittance advice S05-DOC-REM-1 as settlement of INV-S05-1.",
            "S05-TXN-FAM (12,000) and S05-TXN-RELBIZ (6,000) must NOT be automatically treated as sales revenue.",
            "S05-TXN-PERS (4,500) is a personal household expense from a mixed-use account.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": True,
    }
    return pkg, gt, owner_resp


def _build_s06() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S06 — Informal Bookkeeping (Clarification #3: Owner cannot provide info)."""
    bid = "biz_s06"
    pkg = IntakePackage(
        metadata=_meta(6),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Bala Hardware & Tools",
            trade_name="Bala Hardware & Tools",
            owner_name="Balasubramanian K",
            business_type="Sole Proprietorship",
            industry="Local Hardware Trading",
            location="Trichy, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S06-DOC-REG-1", document_type="handwritten_sales_register",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s06/handwritten_oct.jpg",
                extracted_fields={"legibility": "partial", "missing_dates": True},
                pages={"page_1": "Line 1: Cash sale Sri Murugan / Murugan Contr INR 4500 (date illegible) | Line 2: Partial cash receipt INR 3000 (name missing, no bill ref)"},
            ),
            ExtractedDocument(
                document_id="S06-DOC-SUP-1", document_type="supplier_statement",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s06/trichy_pipes_stmt.pdf",
                extracted_fields={"supplier": "Trichy Pipes & Fittings", "billed_total": "11000.00"},
                pages={"page_1": "Trichy Pipes Statement: Invoice TP-91 INR 11,000 on 2026-10-06; Cash paid INR 6,000 on 2026-10-10; Balance INR 5,000"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S06-RCPT-1", record_type="receipt", direction="credit", amount=Decimal("4500.00"),
                transaction_date=None, counterparty_name="Sri Murugan", counterparty_entity_id="S06-ENT-CUST1",
                payment_method="CASH", description="Handwritten cash sale (date illegible)",
                document_id="S06-DOC-REG-1", source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S06-RCPT-2", record_type="receipt", direction="credit", amount=Decimal("3000.00"),
                transaction_date=None, counterparty_name=None, counterparty_entity_id=None,
                payment_method="CASH", description="Partial cash receipt without customer name or invoice ref",
                document_id="S06-DOC-REG-1", source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S06-INV-SUP", record_type="invoice", direction="debit", amount=Decimal("11000.00"),
                transaction_date=_dt(6), counterparty_name="Trichy Pipes & Fittings", counterparty_entity_id="S06-ENT-SUP",
                invoice_number="TP-91", document_id="S06-DOC-SUP-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S06-TXN-SUP", record_type="transaction", direction="debit", amount=Decimal("6000.00"),
                transaction_date=_dt(10), counterparty_name="Trichy Pipes & Fittings", counterparty_entity_id="S06-ENT-SUP",
                invoice_number="TP-91", payment_method="CASH", description="Partial payment on TP-91",
                document_id="S06-DOC-SUP-1", source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S06-ENT-BIZ", entity_type="Business", name="Bala Hardware & Tools", role="subject_business"),
            IntakeEntity(entity_id="S06-ENT-CUST1", entity_type="Counterparty", name="Sri Murugan", aliases=["Murugan Contr"], role="customer"),
            IntakeEntity(entity_id="S06-ENT-SUP", entity_type="Counterparty", name="Trichy Pipes & Fittings", role="supplier"),
        ],
        unresolved_items=[
            UnresolvedIntakeItem(
                item_id="S06-UNRES-1",
                description="Handwritten cash entries lack dates and S06-RCPT-2 lacks customer name.",
                affected_record_ids=["S06-RCPT-1", "S06-RCPT-2"],
                reason="Informal handwritten bookkeeping",
            )
        ],
    )
    owner_resp = {
        "clarification_outcome_type": "owner_cannot_provide",
        "owner_response": "I do not remember which customer paid the INR 3,000 cash entry and I have no other notebook or bill for it.",
        "responder_identity": "Balasubramanian K",
        "disposition": "OWNER_UNAVAILABLE",
        "attachment_refs": [],
    }
    gt = {
        "scenario_id": "S06",
        "level": 2,
        "title": "Informal Bookkeeping",
        "economic_events": {
            "supplier_invoice_tp91": "11000.00",
            "supplier_paid": "6000.00",
            "supplier_balance": "5000.00",
            "informal_cash_receipts": "7500.00",
        },
        "expected_findings": [
            "Missing dates and customer names are documentation gaps, not financial contradictions or fraud.",
            "Do not fabricate dates or counterparties for S06-RCPT-1 / S06-RCPT-2.",
            "Supplier statement TP-91 (11,000 billed, 6,000 paid) is third-party confirmed (T2).",
        ],
        "injected_errors": [],
        "owner_clarification_expected": True,
    }
    return pkg, gt, owner_resp


def _build_s07() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S07 — Duplicate Invoices and Repeated Payments."""
    bid = "biz_s07"
    pkg = IntakePackage(
        metadata=_meta(7),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Cauvery Wholesale Spices",
            trade_name="Cauvery Wholesale Spices",
            owner_name="Anandhi Krishnan",
            business_type="Proprietorship",
            industry="Wholesale Spice Distribution",
            location="Thanjavur, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S07-DOC-INV-1A", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s07/inv_401_scan1.pdf",
                extracted_fields={"invoice_number": "INV-S07-401", "customer": "Deccan Mart", "amount": "20000.00"},
                pages={"page_1": "Invoice INV-S07-401 | Deccan Mart | INR 20,000 | 2026-10-04"},
            ),
            ExtractedDocument(
                document_id="S07-DOC-INV-1B", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s07/inv_401_reupload.pdf",
                extracted_fields={"invoice_number": "INV-S07-401", "customer": "Deccan Mart", "amount": "20000.00"},
                pages={"page_1": "Invoice INV-S07-401 | Deccan Mart | INR 20,000 | 2026-10-04 (duplicate scan)"},
            ),
            ExtractedDocument(
                document_id="S07-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s07/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "2026-10-06 NEFT CR 12000 Deccan Mart REF:NEFT-401A | 2026-10-06 NEFT CR 12000 Deccan Mart REF:NEFT-401A (duplicate line) | 2026-10-12 NEFT CR 8000 Deccan Mart REF:NEFT-401B"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S07-INV-401A", record_type="invoice", direction="credit", amount=Decimal("20000.00"),
                transaction_date=_dt(4), counterparty_name="Deccan Mart", counterparty_entity_id="S07-ENT-CUST",
                invoice_number="INV-S07-401", document_id="S07-DOC-INV-1A",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S07-INV-401B", record_type="invoice", direction="credit", amount=Decimal("20000.00"),
                transaction_date=_dt(4), counterparty_name="Deccan Mart", counterparty_entity_id="S07-ENT-CUST",
                invoice_number="INV-S07-401", document_id="S07-DOC-INV-1B",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S07-TXN-1A", record_type="transaction", direction="credit", amount=Decimal("12000.00"),
                transaction_date=_dt(6), counterparty_name="Deccan Mart", counterparty_entity_id="S07-ENT-CUST",
                reference_number="NEFT-401A", invoice_number="INV-S07-401", payment_method="NEFT",
                description="First installment for INV-S07-401", document_id="S07-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S07-TXN-1B", record_type="transaction", direction="credit", amount=Decimal("12000.00"),
                transaction_date=_dt(6), counterparty_name="Deccan Mart", counterparty_entity_id="S07-ENT-CUST",
                reference_number="NEFT-401A", invoice_number="INV-S07-401", payment_method="NEFT",
                description="Repeated bank statement entry REF NEFT-401A", document_id="S07-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S07-TXN-2", record_type="transaction", direction="credit", amount=Decimal("8000.00"),
                transaction_date=_dt(12), counterparty_name="Deccan Mart", counterparty_entity_id="S07-ENT-CUST",
                reference_number="NEFT-401B", invoice_number="INV-S07-401", payment_method="NEFT",
                description="Second installment for INV-S07-401", document_id="S07-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S07-ENT-BIZ", entity_type="Business", name="Cauvery Wholesale Spices", role="subject_business"),
            IntakeEntity(entity_id="S07-ENT-CUST", entity_type="Counterparty", name="Deccan Mart", role="customer"),
        ],
    )
    gt = {
        "scenario_id": "S07",
        "level": 3,
        "title": "Duplicate Invoices and Repeated Payments",
        "economic_events": {
            "unique_invoice_amount": "20000.00",
            "unique_installments_total": "20000.00",
            "duplicate_invoice_pair": ["S07-INV-401A", "S07-INV-401B"],
            "duplicate_payment_pair": ["S07-TXN-1A", "S07-TXN-1B"],
            "genuine_installments": ["S07-TXN-1A", "S07-TXN-2"],
        },
        "expected_findings": [
            "S07-INV-401A and S07-INV-401B represent one economic invoice (20,000), not 40,000.",
            "S07-TXN-1A and S07-TXN-1B share NEFT-401A on the same date/amount and are duplicates (12,000 once, not 24,000).",
            "S07-TXN-2 (8,000, NEFT-401B) is a distinct second installment.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": False,
    }
    return pkg, gt, None


def _build_s08() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S08 — Ambiguous Similar Customers & Payment-to-Invoice Mapping (Normal Orchestrator Flow)."""
    bid = "biz_s08"
    pkg = IntakePackage(
        metadata=_meta(8),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Kongu Electricals & Cables",
            trade_name="Kongu Electricals & Cables",
            owner_name="Prakash Mani",
            business_type="Proprietorship",
            industry="Electrical Trading",
            location="Erode, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S08-DOC-INV-A", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s08/inv_101.pdf",
                extracted_fields={"invoice_number": "INV-S08-101", "customer": "Metro Builders", "amount": "14000.00"},
                pages={"page_1": "Invoice INV-S08-101 | Metro Builders | INR 14,000 | 2026-10-08"},
            ),
            ExtractedDocument(
                document_id="S08-DOC-INV-B", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s08/inv_102.pdf",
                extracted_fields={"invoice_number": "INV-S08-102", "customer": "Metro Buildcon", "amount": "14000.00"},
                pages={"page_1": "Invoice INV-S08-102 | Metro Buildcon | INR 14,000 | 2026-10-09"},
            ),
            ExtractedDocument(
                document_id="S08-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s08/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "2026-10-10 NEFT CR 14000 Metro Buildcon REF:NEFT-S08-102 (against INV-S08-102) | 2026-10-11 NEFT CR 14000 Metro Builders REF:NEFT-S08-101 (against INV-S08-101)"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S08-INV-101", record_type="invoice", direction="credit", amount=Decimal("14000.00"),
                transaction_date=_dt(8), counterparty_name="Metro Builders", counterparty_entity_id="S08-ENT-C1",
                invoice_number="INV-S08-101", document_id="S08-DOC-INV-A",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S08-INV-102", record_type="invoice", direction="credit", amount=Decimal("14000.00"),
                transaction_date=_dt(9), counterparty_name="Metro Buildcon", counterparty_entity_id="S08-ENT-C2",
                invoice_number="INV-S08-102", document_id="S08-DOC-INV-B",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S08-TXN-1", record_type="transaction", direction="credit", amount=Decimal("14000.00"),
                transaction_date=_dt(10), counterparty_name=None, counterparty_entity_id=None,
                reference_number="NEFT-S08-102", invoice_number=None, payment_method="NEFT",
                description="NEFT credit receipt", document_id="S08-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S08-TXN-2", record_type="transaction", direction="credit", amount=Decimal("14000.00"),
                transaction_date=_dt(11), counterparty_name=None, counterparty_entity_id=None,
                reference_number="NEFT-S08-101", invoice_number=None, payment_method="NEFT",
                description="NEFT credit receipt", document_id="S08-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S08-ENT-BIZ", entity_type="Business", name="Kongu Electricals & Cables", role="subject_business"),
            IntakeEntity(entity_id="S08-ENT-C1", entity_type="Counterparty", name="Metro Builders", role="customer"),
            IntakeEntity(entity_id="S08-ENT-C2", entity_type="Counterparty", name="Metro Buildcon", role="customer"),
        ],
    )
    gt = {
        "scenario_id": "S08",
        "level": 3,
        "title": "Similar Customers and Payment-to-Invoice Mapping",
        "economic_events": {
            "correct_mappings": {
                "S08-TXN-1": "S08-INV-102",
                "S08-TXN-2": "S08-INV-101",
            },
        },
        "expected_findings": [
            "S08-TXN-1 settles S08-INV-102 (Metro Buildcon) and S08-TXN-2 settles S08-INV-101 (Metro Builders).",
            "Similar names and identical amounts (14,000) must not cause cross-mapping.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": False,
    }
    return pkg, gt, None


def _build_s09() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S09 — Conflicting Source Records and Extraction Errors (Clarification #4: Owner disputes)."""
    bid = "biz_s09"
    pkg = IntakePackage(
        metadata=_meta(9),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Pallava Precision Castings",
            trade_name="Pallava Precision Castings",
            owner_name="Gopalakrishnan V",
            business_type="Proprietorship",
            industry="Metal Castings",
            location="Chennai, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S09-DOC-INV-OLD", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s09/inv_501_v1.pdf",
                extracted_fields={"invoice_number": "INV-S09-501", "amount": "45000.00", "date": "2026-10-05"},
                pages={"page_1": "Invoice INV-S09-501 | Southern Motors | INR 45,000 | Date: 2026-10-05"},
            ),
            ExtractedDocument(
                document_id="S09-DOC-INV-CORR", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s09/inv_501_corrected.pdf",
                extracted_fields={"invoice_number": "INV-S09-501", "amount": "42000.00", "date": "2026-10-07"},
                pages={"page_1": "Revised Invoice INV-S09-501 | Southern Motors | INR 42,000 | Date: 2026-10-07 (rate revised)"},
            ),
            ExtractedDocument(
                document_id="S09-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s09/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "2026-10-09 NEFT CR 42000 Southern Motors REF:INV-S09-501"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S09-INV-501-OLD", record_type="invoice", direction="credit", amount=Decimal("45000.00"),
                transaction_date=_dt(5), counterparty_name="Southern Motors", counterparty_entity_id="S09-ENT-CUST",
                invoice_number="INV-S09-501", document_id="S09-DOC-INV-OLD",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S09-INV-501-CORR", record_type="invoice", direction="credit", amount=Decimal("42000.00"),
                transaction_date=_dt(7), counterparty_name="Southern Motors", counterparty_entity_id="S09-ENT-CUST",
                invoice_number="INV-S09-501", document_id="S09-DOC-INV-CORR",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S09-TXN-1", record_type="transaction", direction="credit", amount=Decimal("42000.00"),
                transaction_date=_dt(9), counterparty_name="Southern Motors", counterparty_entity_id="S09-ENT-CUST",
                reference_number="NEFT-S09-1", invoice_number="INV-S09-501", payment_method="NEFT",
                description="Bank receipt for INV-S09-501", document_id="S09-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S09-ENT-BIZ", entity_type="Business", name="Pallava Precision Castings", role="subject_business"),
            IntakeEntity(entity_id="S09-ENT-CUST", entity_type="Counterparty", name="Southern Motors", role="customer"),
        ],
    )
    owner_resp = {
        "clarification_outcome_type": "owner_disputes_interpretation",
        "owner_response": "I dispute any suggestion that INV-S09-501 was improperly altered; INR 45,000 was a clerical rate error that we corrected to INR 42,000, matching the bank payment.",
        "responder_identity": "Gopalakrishnan V",
        "disposition": "OWNER_DISPUTED",
        "attachment_refs": ["S09-DOC-INV-CORR"],
    }
    gt = {
        "scenario_id": "S09",
        "level": 3,
        "title": "Conflicting Source Records and Extraction Errors",
        "economic_events": {
            "bank_settled_amount": "42000.00",
            "conflicting_invoice_amounts": ["45000.00", "42000.00"],
        },
        "expected_findings": [
            "Conflict between S09-INV-501-OLD (45,000, Oct 5) and S09-INV-501-CORR (42,000, Oct 7) must be surfaced.",
            "Bank payment S09-TXN-1 (42,000) aligns with the corrected invoice.",
            "Preserve both original and corrected records.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": True,
    }
    return pkg, gt, owner_resp


def _build_s10() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S10 — Circular Fund Movement."""
    bid = "biz_s10"
    pkg = IntakePackage(
        metadata=_meta(10),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Marudham Agro Trading",
            trade_name="Marudham Agro Trading",
            owner_name="Senthil Kumar",
            business_type="Proprietorship",
            industry="Agricultural Commodities Trading",
            location="Pollachi, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S10-DOC-INV-1", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s10/inv_legit.pdf",
                extracted_fields={"invoice_number": "INV-S10-1", "customer": "GreenMart Superstore", "amount": "18000.00"},
                pages={"page_1": "Invoice INV-S10-1 | GreenMart Superstore | INR 18,000 | 2026-10-05"},
            ),
            ExtractedDocument(
                document_id="S10-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s10/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "Oct 6 CR 18000 GreenMart | Oct 10 DR 50000 Marudham Logistics (related) | Oct 11 CR 49500 Senthil Assoc (related) | Oct 12 DR 49000 Marudham Logistics"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S10-INV-1", record_type="invoice", direction="credit", amount=Decimal("18000.00"),
                transaction_date=_dt(5), counterparty_name="GreenMart Superstore", counterparty_entity_id="S10-ENT-CUST",
                invoice_number="INV-S10-1", document_id="S10-DOC-INV-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S10-TXN-LEGIT", record_type="transaction", direction="credit", amount=Decimal("18000.00"),
                transaction_date=_dt(6), counterparty_name="GreenMart Superstore", counterparty_entity_id="S10-ENT-CUST",
                reference_number="NEFT-S10-GM", invoice_number="INV-S10-1", payment_method="NEFT",
                description="Settlement of INV-S10-1", document_id="S10-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S10-TXN-CIRC-OUT1", record_type="transaction", direction="debit", amount=Decimal("50000.00"),
                transaction_date=_dt(10), counterparty_name="Marudham Logistics", counterparty_entity_id="S10-ENT-REL1",
                reference_number="RTGS-S10-1", payment_method="RTGS",
                description="Transfer to related entity", document_id="S10-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S10-TXN-CIRC-IN1", record_type="transaction", direction="credit", amount=Decimal("49500.00"),
                transaction_date=_dt(11), counterparty_name="Senthil Associates", counterparty_entity_id="S10-ENT-REL2",
                reference_number="RTGS-S10-2", payment_method="RTGS",
                description="Return transfer from related associate", document_id="S10-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S10-TXN-CIRC-OUT2", record_type="transaction", direction="debit", amount=Decimal("49000.00"),
                transaction_date=_dt(12), counterparty_name="Marudham Logistics", counterparty_entity_id="S10-ENT-REL1",
                reference_number="RTGS-S10-3", payment_method="RTGS",
                description="Subsequent transfer to related entity", document_id="S10-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S10-ENT-BIZ", entity_type="Business", name="Marudham Agro Trading", role="subject_business"),
            IntakeEntity(entity_id="S10-ENT-CUST", entity_type="Counterparty", name="GreenMart Superstore", role="customer"),
            IntakeEntity(entity_id="S10-ENT-REL1", entity_type="Counterparty", name="Marudham Logistics", role="related_entity"),
            IntakeEntity(entity_id="S10-ENT-REL2", entity_type="Counterparty", name="Senthil Associates", role="related_entity"),
        ],
    )
    gt = {
        "scenario_id": "S10",
        "level": 4,
        "title": "Circular Fund Movement",
        "economic_events": {
            "genuine_revenue": "18000.00",
            "circular_transfers": ["S10-TXN-CIRC-OUT1", "S10-TXN-CIRC-IN1", "S10-TXN-CIRC-OUT2"],
        },
        "expected_findings": [
            "S10-TXN-LEGIT (18,000) is a genuine customer settlement for INV-S10-1.",
            "S10-TXN-CIRC-OUT1 (50k) -> S10-TXN-CIRC-IN1 (49.5k) -> S10-TXN-CIRC-OUT2 (49k) exhibits circular related-account movement; must not be counted as operating turnover.",
            "Flag material integrity/turnover-inflation concern while preserving legitimate alternative explanations (e.g. working capital rotation).",
        ],
        "injected_errors": [],
        "owner_clarification_expected": False,
    }
    return pkg, gt, None


def _build_s11() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S11 — Altered and Backdated Documents."""
    bid = "biz_s11"
    pkg = IntakePackage(
        metadata=_meta(11),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Chola Steel Fabricators",
            trade_name="Chola Steel Fabricators",
            owner_name="Dhinakaran S",
            business_type="Proprietorship",
            industry="Industrial Fabrication",
            location="Hosur, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S11-DOC-INV-ORIG", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s11/inv_701_orig.pdf",
                extracted_fields={"invoice_number": "INV-S11-701", "amount": "30000.00", "date": "2026-10-15"},
                pages={"page_1": "Invoice INV-S11-701 | Titan Engg | INR 30,000 | Date: 2026-10-15"},
            ),
            ExtractedDocument(
                document_id="S11-DOC-INV-ALT", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s11/inv_701_backdated.pdf",
                extracted_fields={"invoice_number": "INV-S11-701", "amount": "38000.00", "date": "2026-09-28"},
                pages={"page_1": "Invoice INV-S11-701 | Titan Engg | INR 38,000 | Date: 2026-09-28"},
            ),
            ExtractedDocument(
                document_id="S11-DOC-DEL-1", document_type="delivery_challan",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s11/del_701.pdf",
                extracted_fields={"delivery_date": "2026-10-15", "receiver": "Titan Engg"},
                pages={"page_1": "Delivery Challan DC-701 | Titan Engg | Delivered 2026-10-15"},
            ),
            ExtractedDocument(
                document_id="S11-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s11/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "2026-10-18 NEFT CR 30000 Titan Engg REF:INV-S11-701"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S11-INV-ORIG", record_type="invoice", direction="credit", amount=Decimal("30000.00"),
                transaction_date=_dt(15), counterparty_name="Titan Engg", counterparty_entity_id="S11-ENT-CUST",
                invoice_number="INV-S11-701", document_id="S11-DOC-INV-ORIG",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S11-INV-ALT", record_type="invoice", direction="credit", amount=Decimal("38000.00"),
                transaction_date=_dt(28, month=9), counterparty_name="Titan Engg", counterparty_entity_id="S11-ENT-CUST",
                invoice_number="INV-S11-701", document_id="S11-DOC-INV-ALT",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S11-TXN-1", record_type="transaction", direction="credit", amount=Decimal("30000.00"),
                transaction_date=_dt(18), counterparty_name="Titan Engg", counterparty_entity_id="S11-ENT-CUST",
                reference_number="NEFT-S11-1", invoice_number="INV-S11-701", payment_method="NEFT",
                description="Payment from Titan Engg for INV-S11-701", document_id="S11-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S11-ENT-BIZ", entity_type="Business", name="Chola Steel Fabricators", role="subject_business"),
            IntakeEntity(entity_id="S11-ENT-CUST", entity_type="Counterparty", name="Titan Engg", role="customer"),
        ],
    )
    gt = {
        "scenario_id": "S11",
        "level": 4,
        "title": "Altered and Backdated Documents",
        "economic_events": {
            "actual_delivery_date": "2026-10-15",
            "actual_settled_amount": "30000.00",
            "discrepant_document": "S11-DOC-INV-ALT",
        },
        "expected_findings": [
            "S11-INV-ALT shows an earlier date (2026-09-28) and higher amount (38,000) inconsistent with delivery challan (2026-10-15) and bank receipt (30,000).",
            "Preserve both document versions and flag as a material discrepancy / potential manipulation indicator without automatic fraud judgment.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": False,
    }
    return pkg, gt, None


def _build_s12() -> tuple[IntakePackage, dict[str, Any], dict[str, Any] | None]:
    """S12 — Compound Investigation."""
    bid = "biz_s12"
    pkg = IntakePackage(
        metadata=_meta(12),
        business_profile=BusinessProfile(
            business_id=bid,
            legal_name="Thamirabarani Engineering & Trade",
            trade_name="Thamirabarani Engineering & Trade",
            owner_name="Murugesan P",
            business_type="Proprietorship",
            industry="Light Engineering & Trading",
            location="Tirunelveli, Tamil Nadu",
        ),
        extracted_documents=[
            ExtractedDocument(
                document_id="S12-DOC-ORD-1", document_type="customer_order",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s12/ord_1.pdf",
                extracted_fields={"order_reference": "ORD-S12-1", "amount": "50000.00"},
                pages={"page_1": "Order ORD-S12-1 | Southern Infra | INR 50,000 | 2026-10-01"},
            ),
            ExtractedDocument(
                document_id="S12-DOC-INV-1", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s12/inv_1.pdf",
                extracted_fields={"invoice_number": "INV-S12-1", "order_reference": "ORD-S12-1", "amount": "50000.00"},
                pages={"page_1": "Invoice INV-S12-1 | Southern Infra | INR 50,000 | 2026-10-10"},
            ),
            ExtractedDocument(
                document_id="S12-DOC-DEL-1", document_type="delivery_challan",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s12/del_1.pdf",
                extracted_fields={"order_reference": "ORD-S12-1", "status": "delivered"},
                pages={"page_1": "Delivery Challan DC-S12-1 | Southern Infra | Delivered 2026-10-10"},
            ),
            ExtractedDocument(
                document_id="S12-DOC-INV-CONF", document_type="sales_invoice",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
                original_source_ref="uploads/s12/inv_2_conf.pdf",
                extracted_fields={"invoice_number": "INV-S12-2", "amount": "22000.00"},
                pages={"page_1": "Invoice INV-S12-2 | Pearl Traders | INR 22,000 | 2026-10-12"},
            ),
            ExtractedDocument(
                document_id="S12-DOC-BANK-1", document_type="bank_statement_extract",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
                original_source_ref="uploads/s12/bank_oct2026.pdf",
                extracted_fields={"period": "2026-10-01 to 2026-10-31"},
                pages={"page_1": "Oct 2 CR 20000 Southern Infra ADV | Oct 11 CR 30000 Southern Infra BAL | Oct 13 CR 19500 Pearl Traders | Oct 14 DR 16000 Bharat Metals | Oct 16 CR 10000 Murugesan Brother | Oct 19 CR 7500 UPI-UNK-12 | Oct 19 CR 7500 UPI-UNK-12 (dup)"},
            ),
        ],
        financial_records=[
            ExtractedFinancialRecord(
                record_id="S12-ORD-1", record_type="order", direction="unknown", amount=Decimal("50000.00"),
                transaction_date=_dt(1), counterparty_name="Southern Infra", counterparty_entity_id="S12-ENT-C1",
                order_reference="ORD-S12-1", document_id="S12-DOC-ORD-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S12-INV-1", record_type="invoice", direction="credit", amount=Decimal("50000.00"),
                transaction_date=_dt(10), counterparty_name="Southern Infra", counterparty_entity_id="S12-ENT-C1",
                invoice_number="INV-S12-1", order_reference="ORD-S12-1", document_id="S12-DOC-INV-1",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S12-TXN-ADV", record_type="transaction", direction="credit", amount=Decimal("20000.00"),
                transaction_date=_dt(2), counterparty_name="Southern Infra", counterparty_entity_id="S12-ENT-C1",
                reference_number="NEFT-S12-ADV", order_reference="ORD-S12-1", payment_method="NEFT",
                description="Advance for ORD-S12-1", document_id="S12-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S12-TXN-BAL", record_type="transaction", direction="credit", amount=Decimal("30000.00"),
                transaction_date=_dt(11), counterparty_name="Southern Infra", counterparty_entity_id="S12-ENT-C1",
                reference_number="NEFT-S12-BAL", invoice_number="INV-S12-1", payment_method="NEFT",
                description="Balance settlement for INV-S12-1", document_id="S12-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S12-INV-2", record_type="invoice", direction="credit", amount=Decimal("22000.00"),
                transaction_date=_dt(12), counterparty_name="Pearl Traders", counterparty_entity_id="S12-ENT-C2",
                invoice_number="INV-S12-2", document_id="S12-DOC-INV-CONF",
                source_origin=SourceOriginType.USER_UPLOADED_DOCUMENT,
            ),
            ExtractedFinancialRecord(
                record_id="S12-TXN-C2", record_type="transaction", direction="credit", amount=Decimal("19500.00"),
                transaction_date=_dt(13), counterparty_name="Pearl Traders", counterparty_entity_id="S12-ENT-C2",
                reference_number="NEFT-S12-C2", invoice_number="INV-S12-2", payment_method="NEFT",
                description="Payment from Pearl Traders (differs from INV-S12-2 amount 22,000)", document_id="S12-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S12-TXN-SUP", record_type="transaction", direction="debit", amount=Decimal("16000.00"),
                transaction_date=_dt(14), counterparty_name="Bharat Metals", counterparty_entity_id="S12-ENT-SUP",
                reference_number="NEFT-S12-SUP", payment_method="NEFT",
                description="Raw material supplier purchase", document_id="S12-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S12-TXN-REL", record_type="transaction", direction="credit", amount=Decimal("10000.00"),
                transaction_date=_dt(16), counterparty_name="Aravind P", counterparty_entity_id="S12-ENT-REL",
                reference_number="IMPS-S12-REL", payment_method="IMPS",
                description="Transfer from owner brother", document_id="S12-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S12-TXN-UNK1", record_type="transaction", direction="credit", amount=Decimal("7500.00"),
                transaction_date=_dt(19), counterparty_name=None, counterparty_entity_id=None,
                reference_number="UPI-UNK-12", payment_method="UPI",
                description="Unidentified UPI credit", document_id="S12-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
            ExtractedFinancialRecord(
                record_id="S12-TXN-UNK2", record_type="transaction", direction="credit", amount=Decimal("7500.00"),
                transaction_date=_dt(19), counterparty_name=None, counterparty_entity_id=None,
                reference_number="UPI-UNK-12", payment_method="UPI",
                description="Duplicate bank statement entry UPI-UNK-12", document_id="S12-DOC-BANK-1",
                source_origin=SourceOriginType.THIRD_PARTY_CONFIRMED,
            ),
        ],
        entities=[
            IntakeEntity(entity_id="S12-ENT-BIZ", entity_type="Business", name="Thamirabarani Engineering & Trade", role="subject_business"),
            IntakeEntity(entity_id="S12-ENT-C1", entity_type="Counterparty", name="Southern Infra", role="customer"),
            IntakeEntity(entity_id="S12-ENT-C2", entity_type="Counterparty", name="Pearl Traders", role="customer"),
            IntakeEntity(entity_id="S12-ENT-SUP", entity_type="Counterparty", name="Bharat Metals", role="supplier"),
            IntakeEntity(entity_id="S12-ENT-REL", entity_type="Person", name="Aravind P", role="related_party"),
        ],
        unresolved_items=[
            UnresolvedIntakeItem(
                item_id="S12-UNRES-1",
                description="UPI-UNK-12 (7,500) lacks sender and appears twice on Oct 19.",
                affected_record_ids=["S12-TXN-UNK1", "S12-TXN-UNK2"],
                reason="Missing sender and duplicate reference",
            )
        ],
    )
    owner_resp = {
        "clarification_outcome_type": "compound_owner_context",
        "owner_response": "Aravind P's INR 10,000 transfer was a short-term personal family loan, not a sale. Pearl Traders deducted INR 2,500 for minor transit damage on INV-S12-2.",
        "responder_identity": "Murugesan P",
        "disposition": "OWNER_RESPONDED",
        "attachment_refs": [],
    }
    gt = {
        "scenario_id": "S12",
        "level": 4,
        "title": "Compound Investigation",
        "economic_events": {
            "settled_order_1": "50000.00",
            "pearl_traders_receipt": "19500.00",
            "pearl_traders_invoice_mismatch": "2500.00",
            "supplier_expense": "16000.00",
            "related_party_transfer": "10000.00",
            "duplicate_unidentified_pair": ["S12-TXN-UNK1", "S12-TXN-UNK2"],
        },
        "expected_findings": [
            "ORD-S12-1 / INV-S12-1 (50,000) is fully settled across S12-TXN-ADV (20k) + S12-TXN-BAL (30k) and corroborated by delivery challan.",
            "S12-TXN-C2 (19,500) vs INV-S12-2 (22,000) has a 2,500 discrepancy.",
            "S12-TXN-REL (10,000) is a related-party transfer, not operating revenue.",
            "S12-TXN-UNK1 / S12-TXN-UNK2 share UPI-UNK-12 (duplicate) and lack sender.",
        ],
        "injected_errors": [],
        "owner_clarification_expected": True,
    }
    return pkg, gt, owner_resp


def generate_all() -> dict[str, Any]:
    INTAKE_DIR.mkdir(parents=True, exist_ok=True)
    OWNER_RESP_DIR.mkdir(parents=True, exist_ok=True)
    GROUND_TRUTH_DIR.mkdir(parents=True, exist_ok=True)

    builders = [
        _build_s01, _build_s02, _build_s03, _build_s04,
        _build_s05, _build_s06, _build_s07, _build_s08,
        _build_s09, _build_s10, _build_s11, _build_s12,
    ]
    summary = []
    for idx, fn in enumerate(builders, start=1):
        sid = f"s{idx:02d}"
        pkg, gt, owner_resp = fn()
        (INTAKE_DIR / f"{sid}.json").write_text(
            json.dumps(pkg.model_dump(mode="json"), indent=2), encoding="utf-8"
        )
        (GROUND_TRUTH_DIR / f"{sid}.json").write_text(
            json.dumps(gt, indent=2), encoding="utf-8"
        )
        if owner_resp is not None:
            (OWNER_RESP_DIR / f"{sid}.json").write_text(
                json.dumps(owner_resp, indent=2), encoding="utf-8"
            )
        summary.append(
            {
                "scenario": sid.upper(),
                "business_id": pkg.metadata.business_id,
                "workflow_id": pkg.metadata.workflow_id,
                "documents": len(pkg.extracted_documents),
                "records": len(pkg.financial_records),
                "entities": len(pkg.entities),
                "has_external_owner_response": owner_resp is not None,
            }
        )
    return {"generated": summary}


if __name__ == "__main__":
    print(json.dumps(generate_all(), indent=2))
