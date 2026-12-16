import io
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.agents.lsp import DossierNarrativeResult, PrudenceCheckResult, PurposeClassificationResult
from app.core.auth import create_admin_token
from app.db.models import Business, Dossier, EvidenceGraph, Receivable
from app.db.session import SessionLocal
from app.main import app
from app.schemas.state import EvidenceNode
from app.services.graph_store import EvidenceGraphManager


def _cleanup_user(user_id: str) -> None:
    uid = uuid.UUID(user_id)
    db = SessionLocal()
    try:
        db.query(Dossier).filter(Dossier.user_id == uid).delete()
        db.query(Receivable).filter(Receivable.user_id == uid).delete()
        db.query(EvidenceGraph).filter(EvidenceGraph.user_id == uid).delete()
        db.query(Business).filter(Business.user_id == uid).delete()
        db.commit()
    finally:
        db.close()


def _mock_lsp_llm(*, agent_name, messages, session_id=None, response_model=None, temperature=None):
    if agent_name == "lsp_purpose_classifier":
        return PurposeClassificationResult(purpose="growth_asset", requested_amount=200000.0), True
    if agent_name == "lsp_prudence_check":
        return PrudenceCheckResult(decision="proceed_to_eligibility", rationale="3+ months history present."), True
    if agent_name == "lsp_dossier_narrative":
        return (
            DossierNarrativeResult(
                summary="Steady tailoring revenue with documented supplier invoices.",
                strengths=["Consistent T1 bank inflows"],
                gaps=["Missing PAN"],
                recommendation_context="Suitable for Mudra Kishore evaluation.",
            ),
            True,
        )
    return None, False


def test_complete_and_incomplete_dossier_pdf_adaptive_length_and_lifecycle():
    client = TestClient(app)
    complete_uid = str(uuid.uuid4())
    incomplete_uid = str(uuid.uuid4())
    other_uid = str(uuid.uuid4())
    admin_headers = {"Authorization": f"Bearer {create_admin_token(email='admin@test.local', role='ADMIN')}"}

    db = SessionLocal()
    try:
        # 1. Complete Business with 3 months T1/T3 evidence + receivables
        db.add(
            Business(
                user_id=uuid.UUID(complete_uid),
                name="Lakshmi Complete Textiles",
                owner_name="Lakshmi",
                sector="tailoring",
                address="Madurai, TN",
                constitution="Proprietorship",
                date_of_establishment=date(2023, 1, 1),
                pan_number="ABCDE1234F",
            )
        )
        # 2. Incomplete Business with no financial records or receivables
        db.add(
            Business(
                user_id=uuid.UUID(incomplete_uid),
                name="Minimal Micro Shop",
                sector="retail",
            )
        )
        db.add(Business(user_id=uuid.UUID(other_uid), name="Other Biz", sector="dairy"))
        db.commit()

        mgr = EvidenceGraphManager(user_id=complete_uid, db=db)
        now = datetime.now(timezone.utc)
        for idx, (m_date, amt, cat, cp, tier) in enumerate([
            (date(2026, 9, 10), 25000.0, "revenue", "School Order", "T1_source_attested"),
            (date(2026, 10, 12), 32000.0, "revenue", "Boutique Order", "T1_source_attested"),
            (date(2026, 11, 15), 28000.0, "revenue", "Wedding Order", "T1_source_attested"),
            (date(2026, 10, 20), 11000.0, "expense", "Fabric Mart", "T3_owner_documentary"),
            (date(2026, 11, 18), 14000.0, "expense", "Fabric Mart", "T3_owner_documentary"),
        ]):
            mgr.add_node(
                EvidenceNode(
                    node_id=f"n_{idx}",
                    tier=tier,
                    category=cat,
                    amount=amt,
                    date=m_date,
                    counterparty_raw=cp,
                    counterparty_normalized=cp.lower(),
                    direction="in" if cat == "revenue" else "out",
                    description=f"{cp} entry",
                    source_type="bank_statement" if tier == "T1_source_attested" else "purchase_invoice",
                    created_at=now,
                    last_modified_by="evidence_agent",
                )
            )
        mgr.save()

        db.add(
            Receivable(
                receivable_id=uuid.uuid4(),
                user_id=uuid.UUID(complete_uid),
                amount=15000.0,
                counterparty="Ramesh Stores",
                direction_class="A_individual",
                due_date=date(2026, 10, 1),
                status="flagged",
            )
        )
        db.commit()
    finally:
        db.close()

    try:
        with patch("app.agents.lsp.call_llm", side_effect=_mock_lsp_llm):
            # Generate Complete Dossier v1
            r_comp = client.post(
                f"/dossier/{complete_uid}/generate",
                json={
                    "scheme_code": "PMMY_KISHORE",
                    "stated_purpose": "Buy sewing machines",
                    "requested_amount": 200000.0,
                },
            )
            assert r_comp.status_code == 200, r_comp.text
            d_comp = r_comp.json()
            assert d_comp["generation_status"] == "completed"
            assert d_comp["pdf_available"] is True
            assert d_comp["version"] == 1
            comp_dossier_id = d_comp["dossier_id"]

            # Duplicate generation protection (same inputs -> returns existing without new version)
            r_dup = client.post(
                f"/dossier/{complete_uid}/generate",
                json={
                    "scheme_code": "PMMY_KISHORE",
                    "stated_purpose": "Buy sewing machines",
                    "requested_amount": 200000.0,
                },
            )
            assert r_dup.status_code == 200
            assert r_dup.json()["duplicate_prevented"] is True
            assert r_dup.json()["dossier_id"] == comp_dossier_id

            # Explicit new version -> v2 retained alongside v1
            r_v2 = client.post(
                f"/dossier/{complete_uid}/generate",
                json={
                    "scheme_code": "PMMY_KISHORE",
                    "stated_purpose": "Buy sewing machines",
                    "requested_amount": 250000.0,
                },
            )
            assert r_v2.status_code == 200
            assert r_v2.json()["version"] == 2

            # Generate Incomplete Dossier (no financial history, no receivables, no requested_amount)
            r_inc = client.post(
                f"/dossier/{incomplete_uid}/generate",
                json={"stated_purpose": "working capital"},
            )
            assert r_inc.status_code == 200, r_inc.text
            d_inc = r_inc.json()
            inc_dossier_id = d_inc["dossier_id"]

            # Download & validate both PDFs with pypdf (selectable text, adaptive length)
            pdf_comp_resp = client.get(d_comp["download_url"])
            assert pdf_comp_resp.status_code == 200
            assert pdf_comp_resp.headers["content-type"] == "application/pdf"
            reader_comp = PdfReader(io.BytesIO(pdf_comp_resp.content))
            comp_text = "\n".join((p.extract_text() or "") for p in reader_comp.pages)
            assert "Lakshmi Complete Textiles" in comp_text
            assert "Section B" in comp_text
            assert "Section C" in comp_text
            assert "Section E" in comp_text
            assert "Section F" in comp_text

            pdf_inc_resp = client.get(d_inc["download_url"])
            assert pdf_inc_resp.status_code == 200
            reader_inc = PdfReader(io.BytesIO(pdf_inc_resp.content))
            inc_text = "\n".join((p.extract_text() or "") for p in reader_inc.pages)
            assert "Minimal Micro Shop" in inc_text
            # Adaptive omission: incomplete business has no Section B or Section C
            assert "Section B — Financial Profile" not in inc_text
            assert "Section C — Financial Visualizations" not in inc_text
            assert len(reader_comp.pages) > len(reader_inc.pages)

            # User access isolation: other_uid cannot access complete_uid's dossier
            iso = client.get(f"/dossiers/{other_uid}/{comp_dossier_id}/download")
            assert iso.status_code == 404

            # Listing & no filesystem path leak
            list_resp = client.get(f"/dossiers/{complete_uid}")
            assert list_resp.status_code == 200
            assert len(list_resp.json()["dossiers"]) == 2
            assert "pdf_storage_path" not in str(list_resp.json())

            # Admin dossier endpoints require auth (401) and work with auth
            assert client.get("/api/v1/admin/dossiers").status_code == 401
            adm_list = client.get("/api/v1/admin/dossiers", headers=admin_headers)
            assert adm_list.status_code == 200
            adm_det = client.get(f"/api/v1/admin/dossiers/{comp_dossier_id}", headers=admin_headers)
            assert adm_det.status_code == 200
            assert len(adm_det.json()["version_history"]) == 2
            adm_dl = client.get(f"/api/v1/admin/dossiers/{comp_dossier_id}/download", headers=admin_headers)
            assert adm_dl.status_code == 200
    finally:
        _cleanup_user(complete_uid)
        _cleanup_user(incomplete_uid)
        _cleanup_user(other_uid)


def test_failed_pdf_generation_records_error_and_allows_retry():
    client = TestClient(app)
    uid = str(uuid.uuid4())
    db = SessionLocal()
    try:
        db.add(Business(user_id=uuid.UUID(uid), name="Retry Biz", sector="tailoring"))
        db.commit()
    finally:
        db.close()

    try:
        with patch("app.agents.lsp.call_llm", side_effect=_mock_lsp_llm):
            with patch("app.services.dossier.render_dossier_pdf", side_effect=RuntimeError("pdf render boom")):
                try:
                    client.post(f"/dossier/{uid}/generate", json={"stated_purpose": "working capital"})
                    assert False, "Expected RuntimeError"
                except RuntimeError:
                    pass

            db = SessionLocal()
            try:
                failed_row = db.query(Dossier).filter(Dossier.user_id == uuid.UUID(uid)).first()
                assert failed_row is not None
                assert failed_row.generation_status == "failed"
                assert "RuntimeError" in (failed_row.error_message or "")
            finally:
                db.close()

            # Retry succeeds as v2
            retry_resp = client.post(f"/dossier/{uid}/generate", json={"stated_purpose": "working capital"})
            assert retry_resp.status_code == 200
            assert retry_resp.json()["generation_status"] == "completed"
            assert retry_resp.json()["version"] == 2
    finally:
        _cleanup_user(uid)
