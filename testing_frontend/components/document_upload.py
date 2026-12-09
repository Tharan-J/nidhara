"""Document and image upload component using existing Intake Document APIs."""

import hashlib
from pathlib import Path
from typing import Any
import streamlit as st

from api_client import ApiError, NidharaApiClient
from config import DOCUMENT_CATEGORIES, MIME_BY_EXTENSION, SUPPORTED_UPLOAD_EXTENSIONS


def render_document_upload_panel(
    client: NidharaApiClient,
    session_id: str,
    on_state_changed: Any,
) -> None:
    """Render document/image upload form and live extraction status list."""
    st.subheader("Upload Documents / Images")
    st.caption(
        "Supported: PDF, JPG/JPEG, PNG, TIFF/TIF, ZIP (invoices, handwritten Tamil ledgers, "
        "bank statements, receipts, asset photos). Processed by backend Sarvam Vision + Intake Interpreter."
    )

    with st.form(key=f"doc_upload_form_{session_id}", clear_on_submit=True):
        uploaded_files = st.file_uploader(
            "Choose PDF or image files",
            type=list(SUPPORTED_UPLOAD_EXTENSIONS),
            accept_multiple_files=True,
            key=f"uploader_{session_id}",
        )
        col_cat, col_btn = st.columns([2, 1])
        with col_cat:
            category = st.selectbox(
                "Document category hint",
                options=list(DOCUMENT_CATEGORIES),
                index=0,
            )
        with col_btn:
            st.write("")
            st.write("")
            submit_upload = st.form_submit_button("Upload to Backend", use_container_width=True)

    uploaded_hashes: set[str] = st.session_state.setdefault(f"uploaded_hashes_{session_id}", set())
    doc_records: list[dict[str, Any]] = st.session_state.setdefault(f"session_docs_{session_id}", [])

    if submit_upload:
        if not uploaded_files:
            st.warning("Select at least one file before clicking Upload to Backend.")
        else:
            any_uploaded = False
            for uf in uploaded_files:
                file_bytes = uf.getvalue()
                file_hash = hashlib.sha256(file_bytes).hexdigest()
                dedup_key = f"{uf.name}:{file_hash}"
                if dedup_key in uploaded_hashes:
                    st.info(f"Skipped duplicate upload for '{uf.name}' in this session.")
                    continue

                ext = Path(uf.name).suffix.lower().lstrip(".")
                mime_type = MIME_BY_EXTENSION.get(ext) or uf.type or "application/octet-stream"
                try:
                    resp = client.upload_document(
                        session_id=session_id,
                        filename=uf.name,
                        mime_type=mime_type,
                        file_bytes=file_bytes,
                        document_category=category,
                        enqueue_job=True,
                    )
                    uploaded_hashes.add(dedup_key)
                    doc_records.append(
                        {
                            "document_id": resp["document_id"],
                            "job_id": resp.get("job_id"),
                            "filename": uf.name,
                            "mime_type": mime_type,
                            "ocr_status": resp.get("ocr_status", "PENDING"),
                            "document_category": resp.get("document_category", category),
                        }
                    )
                    any_uploaded = True
                    st.success(
                        f"Uploaded '{uf.name}' -> document_id={resp['document_id']} (status: {resp.get('ocr_status')})"
                    )
                except ApiError as exc:
                    st.error(f"Upload failed for '{uf.name}': {exc}")
            if any_uploaded:
                on_state_changed()

    # Uploaded documents status viewer (polled from backend)
    if doc_records:
        col_hdr, col_ref = st.columns([3, 1])
        with col_hdr:
            st.markdown("#### Uploaded Documents in Session")
        with col_ref:
            if st.button("Refresh Docs", key=f"refresh_docs_{session_id}", use_container_width=True):
                on_state_changed()

        for item in reversed(doc_records):
            doc_id = item["document_id"]
            live_doc: dict[str, Any] | None = None
            err_msg: str | None = None
            try:
                live_doc = client.get_document_status(session_id=session_id, document_id=doc_id)
            except ApiError as exc:
                err_msg = str(exc)

            status_label = (live_doc or item).get("ocr_status", "UNKNOWN")
            cat_label = (live_doc or item).get("document_category", "OTHER")
            with st.expander(
                f"{item['filename']} | {cat_label} | Status: {status_label} | ID: {doc_id}",
                expanded=(status_label in {"PENDING", "PROCESSING", "FAILED"}),
            ):
                st.caption(f"MIME: {item['mime_type']} | Job ID: {item.get('job_id') or 'N/A'}")
                if err_msg:
                    st.error(err_msg)
                elif live_doc is not None:
                    if live_doc.get("extraction_model"):
                        st.caption(f"Extraction model: {live_doc['extraction_model']}")
                    if live_doc.get("extraction_error"):
                        st.error(f"Extraction error: {live_doc['extraction_error']}")
                    if live_doc.get("extracted_fields"):
                        st.json(live_doc["extracted_fields"])
                    if live_doc.get("pages"):
                        st.caption(f"Pages recorded: {len(live_doc['pages'])}")
    else:
        st.caption("No documents uploaded in this testing session yet.")
