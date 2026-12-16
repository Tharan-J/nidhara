import datetime as dt
import shutil
import uuid
from pathlib import Path
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Business, EvidenceGraph
from app.db.session import SessionLocal
from app.schemas.state import EvidenceNode
from app.services.graph_store import EvidenceGraphManager

LAKSHMI_USER_ID = "11111111-1111-4111-8111-111111111101"

_BANK_TXNS = [
    ("LTB26000001", dt.date(2026, 1, 3), "UPI CUSTOMER RECEIPTS", "revenue", "in", 8200.0),
    ("LTB26000002", dt.date(2026, 1, 6), "FABRIC MART", "expense", "out", 4200.0),
    ("LTB26000003", dt.date(2026, 1, 10), "CASH DEPOSIT", "revenue", "in", 6500.0),
    ("LTB26000004", dt.date(2026, 1, 14), "SHOP RENT", "expense", "out", 3500.0),
    ("LTB26000005", dt.date(2026, 1, 18), "SCHOOL UNIFORM ORDER", "revenue", "in", 14500.0),
    ("LTB26000006", dt.date(2026, 1, 22), "THREADS & ACCESSORIES", "expense", "out", 1850.0),
    ("LTB26000007", dt.date(2026, 1, 27), "UPI CUSTOMER RECEIPTS", "revenue", "in", 9200.0),
    ("LTB26000008", dt.date(2026, 2, 2), "UPI CUSTOMER RECEIPTS", "revenue", "in", 7800.0),
    ("LTB26000009", dt.date(2026, 2, 5), "ELECTRICITY BILL", "expense", "out", 1450.0),
    ("LTB26000010", dt.date(2026, 2, 9), "FABRIC MART", "expense", "out", 5600.0),
    ("LTB26000011", dt.date(2026, 2, 13), "BOUTIQUE CUSTOMER PAYMENT", "revenue", "in", 12600.0),
    ("LTB26000012", dt.date(2026, 2, 17), "TAILORING LABOUR", "expense", "out", 4800.0),
    ("LTB26000013", dt.date(2026, 2, 21), "CASH DEPOSIT", "revenue", "in", 8400.0),
    ("LTB26000014", dt.date(2026, 2, 26), "UPI CUSTOMER RECEIPTS", "revenue", "in", 9600.0),
    ("LTB26000015", dt.date(2026, 3, 3), "UPI CUSTOMER RECEIPTS", "revenue", "in", 8800.0),
    ("LTB26000016", dt.date(2026, 3, 7), "FABRIC MART", "expense", "out", 3900.0),
    ("LTB26000017", dt.date(2026, 3, 11), "SCHOOL UNIFORM ORDER", "revenue", "in", 17800.0),
    ("LTB26000018", dt.date(2026, 3, 15), "SHOP RENT", "expense", "out", 3500.0),
    ("LTB26000019", dt.date(2026, 3, 19), "BOUTIQUE CUSTOMER PAYMENT", "revenue", "in", 13900.0),
    ("LTB26000020", dt.date(2026, 3, 23), "SEWING MACHINE SERVICE", "expense", "out", 2200.0),
    ("LTB26000021", dt.date(2026, 3, 28), "UPI CUSTOMER RECEIPTS", "revenue", "in", 6700.0),
]


def seed_lakshmi_demo_business(db: Session) -> str:
    uid = uuid.UUID(LAKSHMI_USER_ID)
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        biz = Business(
            user_id=uid,
            name="Lakshmi Tailoring & Boutique",
            address="Madurai, Tamil Nadu, India",
            category="General",
            constitution="Proprietorship",
            date_of_establishment=dt.date(2022, 4, 1),
            sector="tailoring",
        )
        db.add(biz)
        db.commit()

    # Copy PDF documents to media directory if present
    data_dir = Path(__file__).resolve().parents[2] / "tests" / "data"
    media_target = Path(settings.MEDIA_DIR) / LAKSHMI_USER_ID / "uploads"
    media_target.mkdir(parents=True, exist_ok=True)
    for pdf_name in (
        "Lakshmi_Tailoring_Bank_Statement_Jan_Mar_2026.pdf",
        "Lakshmi_Tailoring_Supplier_Invoice_104.pdf",
        "Lakshmi_Tailoring_Supplier_Invoice_112.pdf",
    ):
        src = data_dir / pdf_name
        if src.exists():
            shutil.copy2(src, media_target / pdf_name)

    existing_graph = db.query(EvidenceGraph).filter(EvidenceGraph.user_id == uid).first()
    if existing_graph and existing_graph.graph_json and existing_graph.graph_json.get("nodes"):
        return LAKSHMI_USER_ID

    manager = EvidenceGraphManager(user_id=LAKSHMI_USER_ID, db=db)
    now = dt.datetime.now(dt.timezone.utc)
    bank_pdf_url = f"/media/{LAKSHMI_USER_ID}/uploads/Lakshmi_Tailoring_Bank_Statement_Jan_Mar_2026.pdf"

    for ref, txn_date, narration, cat, direction, amt in _BANK_TXNS:
        manager.add_node(
            EvidenceNode(
                node_id=f"bank_{ref}",
                tier="T1_source_attested",
                category=cat,
                amount=amt,
                date=txn_date,
                counterparty_raw=narration,
                counterparty_normalized=narration.lower(),
                direction=direction,
                description=f"{narration} ({ref})",
                source_type="bank_integration",
                media_url=bank_pdf_url,
                created_at=now,
                last_modified_by="evidence_agent",
            )
        )

    # Supplier Invoices (T3_owner_documentary)
    manager.add_node(
        EvidenceNode(
            node_id="inv_LTB_2026_27_104",
            tier="T3_owner_documentary",
            category="expense",
            amount=10500.0,
            date=dt.date(2026, 11, 25),
            counterparty_raw="Lakshmi Textiles Wholesalers",
            counterparty_normalized="lakshmi textiles wholesalers",
            direction="out",
            description="Invoice LTB/2026-27/104: Cotton & blended dress fabric, stitching thread, lining fabric",
            source_type="invoice_photo",
            media_url=f"/media/{LAKSHMI_USER_ID}/uploads/Lakshmi_Tailoring_Supplier_Invoice_104.pdf",
            created_at=now,
            last_modified_by="evidence_agent",
        )
    )
    manager.add_node(
        EvidenceNode(
            node_id="inv_LTB_2026_27_112",
            tier="T3_owner_documentary",
            category="expense",
            amount=8200.0,
            date=dt.date(2026, 12, 1),
            counterparty_raw="Lakshmi Textiles Wholesalers",
            counterparty_normalized="lakshmi textiles wholesalers",
            direction="out",
            description="Invoice LTB/2026-27/112: Uniform fabric (20m) & sewing accessories bundle",
            source_type="invoice_photo",
            media_url=f"/media/{LAKSHMI_USER_ID}/uploads/Lakshmi_Tailoring_Supplier_Invoice_112.pdf",
            created_at=now,
            last_modified_by="evidence_agent",
        )
    )

    manager.save()
    return LAKSHMI_USER_ID


if __name__ == "__main__":
    db = SessionLocal()
    try:
        uid = seed_lakshmi_demo_business(db)
        print(f"Seeded Lakshmi Tailoring demo business: {uid}")
    finally:
        db.close()
