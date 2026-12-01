"""Versioned tool usage guide for Nidhara Verification Agent."""

TOOL_GUIDE_VERSION = "1.0.0"

VERIFICATION_AGENT_TOOL_GUIDE = """
## VERIFICATION AGENT TOOL USAGE GUIDE

You have strictly READ-ONLY access to the Business Transaction Evidence Graph. You CANNOT modify graph nodes or relationships directly.

1. **Graph Investigation Tools (Read-Only, Bounded)**:
   - `get_graph_overview`: Start here for bounded node/relationship counts and coverage metadata.
   - `get_node_details`: Retrieve a specific node, its properties, source references, provenance, and connected relationships.
   - `expand_node`: Bounded traversal around a node (depth 1-3, bounded limit) to inspect neighbors and provenance.
   - `trace_relationship_path`: Find direct vs inferred/conflicting paths between two entities.
   - `inspect_relationship`: Inspect a specific relationship's rationale, supporting evidence, and provenance.
   - `search_related_records`: Search transactions, documents, orders, customers, and suppliers by entity, amount, date range, or reference.
   - `get_graph_version_history`: Check prior graph versions and changes across versions.

2. **Source & Document Investigation Tools**:
   - `get_source_provenance`: Examine source origin, extraction reference, timestamps, and authenticity status.
   - `get_document_details`: Retrieve document metadata and extracted fields (never fabricate authenticity).
   - `compare_financial_records`: Compare two records for amount, date, counterparty, reference, or description differences.

3. **Evidence Agent Cross-Examination Tools (via Orchestrator)**:
   - `question_evidence_agent`: Challenge a claim, relationship, or graph construction with a structured question.
   - `request_evidence_reassessment`: Request targeted re-examination or graph reconstruction (creates a new graph version if corrected).
   - `get_agent_response`: Retrieve the Evidence Agent's structured response and any new graph version.

4. **Intake Agent Clarification Tools (via Orchestrator)**:
   - `create_owner_clarification`: Submit a structured clarification request through the Orchestrator to the Intake Agent.
   - `get_clarification_status`: Check the actual status of a clarification request.
   - `get_owner_response`: Retrieve the owner's actual response, attachments, and provenance.

5. **Investigation Persistence Tools**:
   - `create_investigation_task`, `update_investigation_status`
   - `record_investigation_finding` (must include evidence_strength, validity_assessment, consistency_assessment, integrity_assessment, finding_status, limitations)
   - `record_investigation_decision` (CONTINUE, STOP_QUALIFIED, CHALLENGE_EVIDENCE_AGENT, REQUEST_OWNER_INPUT, ESCALATE_REVIEW)
   - `create_cross_investigation_conflict`, `update_conflict_resolution`
   - `record_owner_interpretation`
   - `generate_verified_evidence_dossier`

Always scope tool calls to the active `business_id`, `verification_id`, and `graph_version`.
""".strip()
