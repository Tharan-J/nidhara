"""13-domain progressive Business Profile viewer."""

import json
from typing import Any
import streamlit as st

from api_client import ApiError, NidharaApiClient
from config import PROFILE_DOMAINS

_STATUS_BADGE = {
    "KNOWN": "KNOWN",
    "UNKNOWN": "UNKNOWN",
    "NOT_APPLICABLE": "N/A",
    "NOT_YET_COLLECTED": "NOT YET COLLECTED",
    "CONFLICTING_INFORMATION": "CONFLICT",
}


def render_business_profile_panel(
    client: NidharaApiClient,
    session_data: dict[str, Any],
    on_state_changed: Any,
) -> None:
    """Render the 13-domain progressive business profile from backend facts."""
    session_id = session_data["session_id"]
    completeness = session_data.get("completeness") or {}
    facts: list[dict[str, Any]] = session_data.get("profile_facts", [])

    st.subheader("Business Profile (13 Domains)")
    pct = completeness.get("completeness_pct", 0)
    total_facts = completeness.get("total_facts", len(facts))
    conflicts = completeness.get("conflicts", [])

    c1, c2, c3 = st.columns(3)
    c1.metric("Completeness", f"{pct}%")
    c2.metric("Recorded Facts", total_facts)
    c3.metric("Conflicts", len(conflicts))
    st.progress(min(max(float(pct) / 100.0, 0.0), 1.0))

    if conflicts:
        st.warning(f"{len(conflicts)} conflicting fact(s) detected in backend profile.")

    by_domain: dict[str, list[dict[str, Any]]] = {}
    for fact in facts:
        by_domain.setdefault(fact.get("domain", "other"), []).append(fact)

    for domain_key, domain_title in PROFILE_DOMAINS:
        domain_facts = by_domain.get(domain_key, [])
        count_label = f"{len(domain_facts)} fact(s)" if domain_facts else "NOT_YET_COLLECTED"
        with st.expander(f"{domain_title} — {count_label}", expanded=bool(domain_facts)):
            if not domain_facts:
                st.caption("Status: NOT_YET_COLLECTED (no facts recorded yet)")
                continue

            for f in domain_facts:
                avail = f.get("availability_status", "UNKNOWN")
                badge = _STATUS_BADGE.get(avail, avail)
                val = f.get("value")
                val_str = json.dumps(val, ensure_ascii=False) if isinstance(val, (dict, list)) else str(val)
                st.markdown(
                    f"- **{f.get('field_path')}**: `{val_str}`  \n"
                    f"  Status: `{badge}` | Source: `{f.get('source_type')}` | "
                    f"Owner: `{f.get('owner_confirmation_status')}` | "
                    f"Verification: `{f.get('independent_verification_status')}`"
                )
                with st.popover(f"Correct {f.get('field_path')}", use_container_width=False):
                    new_val_raw = st.text_input(
                        "New value",
                        value=val_str,
                        key=f"corr_val_{f['fact_id']}",
                    )
                    reason = st.text_input(
                        "Reason",
                        value="Owner correction",
                        key=f"corr_reason_{f['fact_id']}",
                    )
                    if st.button("Save Correction", key=f"corr_btn_{f['fact_id']}"):
                        try:
                            client.correct_profile_fact(
                                session_id=session_id,
                                fact_id=f["fact_id"],
                                new_value=new_val_raw,
                                reason=reason,
                            )
                            st.success("Fact updated.")
                            on_state_changed()
                            st.rerun()
                        except ApiError as exc:
                            st.error(str(exc))
