from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import uuid
from collections import defaultdict
from typing import Any, Optional
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.lsp import run_lsp_sequence
from app.core.config import settings
from app.db.models import Business, Clarification, Dossier, EvidenceGraph, Receivable, Scheme
from app.services.business_intelligence import compute_business_intelligence
from app.services.charts import generate_all_dossier_charts
from app.services.dossier_pdf import render_dossier_pdf
from app.services.graph_store import load_graph_view

DISCLAIMER_TEXT = (
    "Nidhara does not independently verify this evidence. It reflects owner-provided and "
    "system-corroborated information, tiered by source as shown above. Final appraisal and "
    "verification remain the lender's responsibility."
)


class DossierOutput(BaseModel):
    dossier_id: Optional[str] = None
    version: int = 1
    generation_status: str = "completed"
    pdf_available: bool = False
    pdf_file_size: Optional[int] = None
    download_url: Optional[str] = None
    duplicate_prevented: bool = False
    identity: dict[str, Any]
    business_in_evidence: Optional[dict[str, Any]] = None
    the_ask: dict[str, Any]
    financial_snapshot: Optional[dict[str, Any]] = None
    evidence_strength: dict[str, Any]
    visualizations: dict[str, str]
    scheme_fit: Optional[list[dict[str, Any]]] = None
    receivables_context: Optional[dict[str, Any]] = None
    clarification_summary: str
    lsp_narrative: dict[str, Any]
    disclaimer: str = DISCLAIMER_TEXT


def serialize_dossier_metadata(d: Dossier, *, include_payload: bool = False) -> dict[str, Any]:
    """Serialize Dossier row without exposing internal filesystem paths."""
    uid_str = str(d.user_id) if d.user_id else ""
    did_str = str(d.dossier_id)
    out: dict[str, Any] = {
        "dossier_id": did_str,
        "user_id": uid_str,
        "business_id": str(d.business_id or d.user_id) if (d.business_id or d.user_id) else None,
        "scheme_code": d.scheme_code,
        "workflow_id": str(d.workflow_id) if d.workflow_id else None,
        "session_id": str(d.session_id) if d.session_id else None,
        "version": d.version or 1,
        "generation_status": d.generation_status or "completed",
        "pdf_available": bool(d.pdf_storage_path and Path(d.pdf_storage_path).exists()),
        "pdf_file_size": d.pdf_file_size,
        "download_url": f"/dossiers/{uid_str}/{did_str}/download" if uid_str and d.pdf_storage_path else None,
        "explicit_requested_at": d.explicit_requested_at.isoformat() if d.explicit_requested_at else None,
        "generated_at": d.generated_at.isoformat() if d.generated_at else None,
        "data_snapshot_at": d.data_snapshot_at.isoformat() if d.data_snapshot_at else None,
        "error_message": d.error_message,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }
    if include_payload:
        out["dossier"] = d.dossier_json
    return out


def _compute_input_hash(
    *,
    user_id: str,
    scheme_code: Optional[str],
    stated_purpose: str,
    requested_amount: Optional[float],
    business: Optional[Business],
    graph_row: Optional[EvidenceGraph],
    rec_count: int,
) -> str:
    payload = {
        "user_id": user_id,
        "scheme_code": scheme_code,
        "stated_purpose": stated_purpose,
        "requested_amount": requested_amount,
        "biz_updated": business.updated_at.isoformat() if business and business.updated_at else None,
        "graph_updated": graph_row.updated_at.isoformat() if graph_row and graph_row.updated_at else None,
        "rec_count": rec_count,
    }
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def assemble_dossier(
    user_id: str,
    scheme_code: Optional[str],
    db: Session,
    stated_purpose: str = "working capital or business growth support",
    requested_amount: Optional[float] = None,
    session_id: Optional[str] = None,
    workflow_id: Optional[str] = None,
    force_new_version: bool = False,
) -> DossierOutput:
    uid = uuid.UUID(user_id)
    now = datetime.now(timezone.utc)
    business = db.query(Business).filter(Business.user_id == uid).first()
    scheme = db.query(Scheme).filter(Scheme.scheme_code == scheme_code).first() if scheme_code else None
    graph_row = db.query(EvidenceGraph).filter(EvidenceGraph.user_id == uid).first()
    graph_view = load_graph_view(user_id=user_id, db=db)
    rec_count = db.query(Receivable).filter(Receivable.user_id == uid).count()

    in_hash = _compute_input_hash(
        user_id=user_id,
        scheme_code=scheme_code,
        stated_purpose=stated_purpose,
        requested_amount=requested_amount,
        business=business,
        graph_row=graph_row,
        rec_count=rec_count,
    )

    # Duplicate generation protection: return latest completed dossier if inputs unchanged
    if not force_new_version:
        existing_same = (
            db.query(Dossier)
            .filter(
                Dossier.user_id == uid,
                Dossier.scheme_code == (scheme.scheme_code if scheme else None),
                Dossier.input_hash == in_hash,
                Dossier.generation_status == "completed",
            )
            .order_by(Dossier.version.desc())
            .first()
        )
        if existing_same and existing_same.pdf_storage_path and Path(existing_same.pdf_storage_path).exists():
            payload = dict(existing_same.dossier_json or {})
            payload["dossier_id"] = str(existing_same.dossier_id)
            payload["version"] = existing_same.version
            payload["generation_status"] = existing_same.generation_status
            payload["pdf_available"] = True
            payload["pdf_file_size"] = existing_same.pdf_file_size
            payload["download_url"] = f"/dossiers/{user_id}/{existing_same.dossier_id}/download"
            payload["duplicate_prevented"] = True
            return DossierOutput(**payload)

    # Compute next version number (never overwrite historical versions)
    latest = (
        db.query(Dossier)
        .filter(Dossier.user_id == uid)
        .order_by(Dossier.version.desc())
        .first()
    )
    next_version = (latest.version + 1) if latest and latest.version else 1

    # 1. Identity (omit absent fields)
    identity: dict[str, Any] = {"user_id": user_id}
    if business:
        for attr in (
            "name",
            "owner_name",
            "category",
            "constitution",
            "pan_number",
            "udyam_number",
            "sector",
            "address",
            "preferred_language",
        ):
            val = getattr(business, attr, None)
            if val:
                identity[attr] = val
        if business.date_of_establishment:
            identity["date_of_establishment"] = business.date_of_establishment.isoformat()
        if business.annual_turnover_inr is not None:
            identity["annual_turnover_inr"] = float(business.annual_turnover_inr)

    # 2. Business in evidence (only if photo URLs exist)
    nodes = graph_view.get_nodes()
    photos_by_type: dict[str, list[str]] = defaultdict(list)
    for n in nodes:
        if n.get("media_url"):
            photos_by_type[n.get("source_type", "photo")].append(n["media_url"])
    business_in_evidence = dict(photos_by_type) if photos_by_type else None

    # 3. Deterministic BI & Financial snapshot (no double counting)
    bi = compute_business_intelligence(user_id=user_id, db=db)
    financial_snapshot = None
    if bi.get("has_any_data"):
        financial_snapshot = {
            "totals": bi["totals"],
            "by_period": bi["monthly_performance"],
            "missing_data_warnings": bi["missing_data_warnings"],
            "conflicting_records": bi["conflicting_records"],
        }

    evidence_strength = graph_view.tier_breakdown()
    visualizations = generate_all_dossier_charts(user_id, graph_view)

    flagged_recs = db.query(Receivable).filter(Receivable.user_id == uid).all()
    receivables_context = None
    if flagged_recs:
        receivables_context = {
            "count": len(flagged_recs),
            "total_amount_inr": round(sum(float(r.amount or 0) for r in flagged_recs), 2),
            "items": [
                {
                    "receivable_id": str(r.receivable_id),
                    "counterparty": r.counterparty,
                    "amount": float(r.amount or 0),
                    "direction_class": r.direction_class,
                    "status": r.status,
                }
                for r in flagged_recs
            ],
        }

    clars = db.query(Clarification).filter(Clarification.user_id == uid).all()
    if not clars:
        clarification_summary = "No clarifications were required."
    else:
        resolved = sum(1 for c in clars if c.owner_response is not None)
        clarification_summary = f"{len(clars)} clarification(s) raised; {resolved} resolved by owner."

    eff_req_amount = requested_amount
    if eff_req_amount is None and scheme and scheme.credit_facility_max_inr:
        eff_req_amount = min(float(scheme.credit_facility_max_inr), 100000.0)

    lsp_res = run_lsp_sequence(
        user_id=user_id,
        stated_purpose=stated_purpose,
        requested_amount=eff_req_amount,
        db=db,
        session_id=session_id,
    )

    scheme_fit = None
    if lsp_res["eligibility_results"] is not None:
        if scheme_code:
            targeted = [s for s in lsp_res["eligibility_results"] if s["scheme_code"] == scheme_code]
            others = [s for s in lsp_res["eligibility_results"] if s["scheme_code"] != scheme_code]
            scheme_fit = targeted + others
        else:
            scheme_fit = lsp_res["eligibility_results"]

    the_ask = {
        "amount": requested_amount if requested_amount is not None else (lsp_res.get("requested_amount") if scheme else None),
        "purpose": lsp_res["purpose_classification"],
        "scheme_targeted": scheme.scheme_name if scheme else scheme_code,
        "scheme_code": scheme.scheme_code if scheme else None,
        "prudence_decision": lsp_res["prudence_decision"],
    }

    dossier_id = uuid.uuid4()
    try:
        sess_uuid = uuid.UUID(session_id) if session_id else None
    except Exception:
        sess_uuid = None
    try:
        wf_uuid = uuid.UUID(workflow_id) if workflow_id else sess_uuid
    except Exception:
        wf_uuid = None

    dossier = DossierOutput(
        dossier_id=str(dossier_id),
        version=next_version,
        generation_status="generating",
        identity=identity,
        business_in_evidence=business_in_evidence,
        the_ask=the_ask,
        financial_snapshot=financial_snapshot,
        evidence_strength=evidence_strength,
        visualizations=visualizations,
        scheme_fit=scheme_fit,
        receivables_context=receivables_context,
        clarification_summary=clarification_summary,
        lsp_narrative=lsp_res["lsp_narrative"],
        disclaimer=DISCLAIMER_TEXT,
    )

    pdf_path = Path(settings.MEDIA_DIR) / "dossiers" / user_id / f"{dossier_id}_v{next_version}.pdf"
    charts_dir = Path(settings.MEDIA_DIR) / "dossiers" / user_id / f"charts_v{next_version}"
    row = Dossier(
        dossier_id=dossier_id,
        user_id=uid,
        business_id=uid,
        session_id=sess_uuid,
        workflow_id=wf_uuid,
        scheme_code=scheme.scheme_code if scheme else None,
        dossier_json=dossier.model_dump(exclude_none=True),
        explicit_requested_at=now,
        generation_status="generating",
        version=next_version,
        data_snapshot_at=now,
        input_hash=in_hash,
    )
    db.add(row)
    db.commit()

    try:
        _, file_size, _ = render_dossier_pdf(
            pdf_path=pdf_path,
            charts_dir=charts_dir,
            dossier_payload=dossier.model_dump(exclude_none=True),
            bi=bi,
            version=next_version,
        )
        row.generation_status = "completed"
        row.generated_at = datetime.now(timezone.utc)
        row.pdf_storage_path = str(pdf_path)
        row.pdf_file_size = file_size
        dossier.generation_status = "completed"
        dossier.pdf_available = True
        dossier.pdf_file_size = file_size
        dossier.download_url = f"/dossiers/{user_id}/{dossier_id}/download"
        row.dossier_json = dossier.model_dump(exclude_none=True)
        db.add(row)
        db.commit()
    except Exception as exc:
        row.generation_status = "failed"
        row.error_message = f"{type(exc).__name__}: {exc}"[:1000]
        dossier.generation_status = "failed"
        db.add(row)
        db.commit()
        raise

    return dossier
