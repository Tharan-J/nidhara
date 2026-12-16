import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.db.models import (
    AgentTrace,
    Business,
    Clarification,
    CollectionSession,
    CounterpartyAlias,
    EvidenceGraph,
    Receivable,
    UploadedDocument,
    WorkflowExecution,
)
from app.db.session import SessionLocal
from app.main import app
from app.services.collection import (
    DocumentClassificationAndExtraction,
    ExtractedProfileHints,
    ExtractedTransactionItem,
)
from app.services.graph_store import load_graph_view
from app.services.ingestion import ExtractionSchema, stage_4_assign_tier


def _cleanup_user(user_id: str) -> None:
    uid = uuid.UUID(user_id)
    db = SessionLocal()
    try:
        db.query(UploadedDocument).filter(UploadedDocument.user_id == uid).delete()
        db.query(CollectionSession).filter(CollectionSession.user_id == uid).delete()
        db.query(Clarification).filter(Clarification.user_id == uid).delete()
        db.query(Receivable).filter(Receivable.user_id == uid).delete()
        db.query(CounterpartyAlias).filter(CounterpartyAlias.user_id == uid).delete()
        db.query(EvidenceGraph).filter(EvidenceGraph.user_id == uid).delete()
        db.query(AgentTrace).filter(AgentTrace.business_id == uid).delete()
        db.query(WorkflowExecution).filter(WorkflowExecution.business_id == uid).delete()
        db.query(Business).filter(Business.user_id == uid).delete()
        db.commit()
    finally:
        db.close()


def test_t1_t3_t4_tier_assignment_no_t2():
    assert stage_4_assign_tier("bank_integration", "high") == "T1_source_attested"
    assert stage_4_assign_tier("bank_statement", "medium") == "T1_source_attested"
    assert stage_4_assign_tier("sales_invoice", "high") == "T3_owner_documentary"
    assert stage_4_assign_tier("purchase_invoice", "medium") == "T3_owner_documentary"
    assert stage_4_assign_tier("receipt", "high") == "T3_owner_documentary"
    assert stage_4_assign_tier("handwritten_ledger", "medium") == "T3_owner_documentary"
    assert stage_4_assign_tier("other_supporting", "high") == "T3_owner_documentary"
    assert stage_4_assign_tier("sales_invoice", "low") == "T4_self_declared"
    assert stage_4_assign_tier("voice_note", "high") == "T4_self_declared"
    assert stage_4_assign_tier("manual_text", "high") == "T4_self_declared"
    assert stage_4_assign_tier("sales_invoice", "high", extraction_failed=True) == "T4_self_declared"


def test_business_profile_checklist_deferred_upload_and_completion():
    client = TestClient(app)
    created_uid = None

    def fake_doc_llm(*, agent_name, messages, session_id=None, response_model=None, temperature=None):
        if agent_name == "document_classifier_extractor":
            user_text = str(messages[-1]["content"][0]["text"])
            if "bank" in user_text.lower() or ".pdf" in user_text.lower():
                return (
                    DocumentClassificationAndExtraction(
                        document_category="bank_statement",
                        confidence="high",
                        summary="Q1 Bank Statement",
                        extracted_profile_hints=ExtractedProfileHints(
                            address="12 Main Rd, Madurai",
                            pan_number="ABCDE1234F",
                        ),
                        transactions=[
                            ExtractedTransactionItem(
                                category="revenue",
                                amount="25000",
                                date="15/11/2026",
                                counterparty_name="Sri Ganesh Textiles",
                                direction="in",
                                description="NEFT uniform order",
                            )
                        ],
                    ),
                    True,
                )
            return (
                DocumentClassificationAndExtraction(
                    document_category="sales_invoice",
                    confidence="high",
                    summary="Sales Invoice #104",
                    transactions=[
                        ExtractedTransactionItem(
                            category="revenue",
                            amount="8500",
                            date="18/11/2026",
                            counterparty_name="Meena Boutique",
                            direction="in",
                            description="Blouse stitching batch",
                        )
                    ],
                ),
                True,
            )
        return None, False

    def fake_evidence_llm(*, agent_name, messages, session_id=None, response_model=None, temperature=None):
        if agent_name == "evidence_extraction":
            return (
                ExtractionSchema(
                    document_type="revenue",
                    amount="25000",
                    date="15/11/2026",
                    counterparty_name="Sri Ganesh Textiles",
                    direction="in",
                    description="NEFT uniform order",
                    confidence="high",
                ),
                True,
            )
        return None, False

    try:
        # 1. Create business (user_id generated by backend)
        r = client.post(
            "/business",
            json={"name": "Kavi Tailoring", "sector": "tailoring"},
        )
        assert r.status_code == 200, r.text
        biz = r.json()
        created_uid = biz["user_id"]
        assert biz["business_id"] == created_uid

        # Duplicate user_id returns 409
        dup = client.post(
            "/business",
            json={"user_id": created_uid, "name": "Kavi Tailoring", "sector": "tailoring"},
        )
        assert dup.status_code == 409

        # 2. Retrieve & update profile
        g = client.get(f"/business/{created_uid}")
        assert g.status_code == 200
        assert g.json()["name"] == "Kavi Tailoring"

        p = client.patch(
            f"/business/{created_uid}",
            json={"owner_name": "Kaviya S", "preferred_language": "ta"},
        )
        assert p.status_code == 200
        assert p.json()["owner_name"] == "Kaviya S"
        assert p.json()["preferred_language"] == "ta"

        # 3. Checklist before document upload -> collecting
        chk1 = client.get(f"/checklist/{created_uid}")
        assert chk1.status_code == 200
        assert chk1.json()["status"] == "collecting"
        assert "supporting_financial_document" in chk1.json()["missing_fields"]

        # Complete before document upload -> blocked (stays collecting)
        early = client.post(f"/collection/{created_uid}/complete")
        assert early.status_code == 200
        assert early.json()["status"] == "collecting"

        # 4. Unsupported file format -> HTTP 415
        bad = client.post(
            "/documents/upload",
            data={"user_id": created_uid},
            files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        )
        assert bad.status_code == 415

        # 5. Upload PDF bank statement & PNG sales invoice -> deferred processing!
        with patch("app.services.collection.call_llm", side_effect=fake_doc_llm):
            up_pdf = client.post(
                "/documents/upload",
                data={"user_id": created_uid, "caption": "Bank statement"},
                files={"file": ("bank_q1.pdf", b"%PDF-1.4 fake pdf", "application/pdf")},
            )
            assert up_pdf.status_code == 200, up_pdf.text
            pdf_data = up_pdf.json()
            assert pdf_data["deferred_processing"] is True
            assert pdf_data["document"]["document_category"] == "bank_statement"
            assert pdf_data["document"]["processing_status"] == "extracted"
            assert "pan_number" in pdf_data["auto_updated_profile_fields"]

            up_png = client.post(
                "/documents/upload",
                data={"user_id": created_uid, "caption": "Sales invoice"},
                files={"file": ("inv104.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
            )
            assert up_png.status_code == 200, up_png.text
            assert up_png.json()["document"]["document_category"] == "sales_invoice"
            assert up_png.json()["collection"]["status"] == "ready_for_processing"
            assert up_png.json()["collection"]["completion_pct"] == 100

        # Verify BTEG has 0 nodes before collection completion!
        db = SessionLocal()
        try:
            assert load_graph_view(user_id=created_uid, db=db).node_count() == 0
        finally:
            db.close()

        # 6. Complete collection -> runs Evidence + Readiness + Receivables
        with patch("app.services.ingestion.call_llm", side_effect=fake_evidence_llm):
            comp = client.post(f"/collection/{created_uid}/complete")
            assert comp.status_code == 200, comp.text
            comp_data = comp.json()
            assert comp_data["status"] == "completed"
            assert len(comp_data["created_node_ids"]) == 2

            # 7. Duplicate completion prevention
            comp2 = client.post(f"/collection/{created_uid}/complete")
            assert comp2.status_code == 200
            assert comp2.json()["status"] == "already_completed"

        # Verify BTEG now has 2 nodes with T1 and T3 tiers (no T2)
        db = SessionLocal()
        try:
            view = load_graph_view(user_id=created_uid, db=db)
            assert view.node_count() == 2
            tiers = {n["tier"] for n in view.get_nodes()}
            assert tiers == {"T1_source_attested", "T3_owner_documentary"}
            assert "T2_owner_documentary" not in tiers
        finally:
            db.close()
    finally:
        if created_uid:
            _cleanup_user(created_uid)
