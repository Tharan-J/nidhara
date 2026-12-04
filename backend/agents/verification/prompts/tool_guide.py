"""Versioned tool usage guide for Nidhara Verification Agent."""

TOOL_GUIDE_VERSION = "1.1.0"

VERIFICATION_AGENT_TOOL_GUIDE = """
## TOOL SEQUENCING & SCOPING GUIDE
Tool schemas and descriptions are provided in your tool declarations; follow these operational rules:
1. **Start & Scope**: Begin a thread with `get_graph_overview` when graph scope is unknown. Scope every call to the active `business_id`, `verification_id`, and `graph_version`.
2. **Evidence & Provenance**: Use `get_node_details`, `expand_node`, `trace_relationship_path`, `inspect_relationship`, `search_related_records`, `get_source_provenance`, `get_document_details`, and `compare_financial_records` to verify provenance rather than assuming graph edges are supported.
3. **Cross-Examination (Evidence Agent)**: Use `question_evidence_agent` / `request_evidence_reassessment` when graph edges or tiers appear wrong, then `get_agent_response` on resume.
4. **Owner Clarification (Intake via Orchestrator)**: Call `create_owner_clarification` paired with `record_investigation_decision(REQUEST_OWNER_INPUT)` when material resolvable uncertainty exists (unless `already_answered=True` / `deduplicated=True` for terminal status). On resume, call `get_owner_response` and check both `disposition` and `provenance_classification` before recording findings.
5. **Persistence**: Record findings (`record_investigation_finding`) with valid graph `supporting_evidence_references` and concise `validity_assessment` / `consistency_assessment` leading clauses—keeping bank-confirmed cash movement separate from `UNRESOLVED` commercial purpose when purpose is unclarified—then record a single stopping/routing decision (`record_investigation_decision`). Coordinator synthesis calls `record_owner_interpretation` then `generate_verified_evidence_dossier`.
""".strip()
