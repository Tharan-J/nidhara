"""Version-controlled Tool-Use Guide for Nidhara's Evidence Agent."""

TOOL_GUIDE_VERSION = "1.1.0"

EVIDENCE_AGENT_TOOL_GUIDE = """### Evidence Agent Tool-Use Guide (v1.1.0)

**Execution Efficiency**: Batch independent tool calls together in a single turn whenever possible (e.g., create multiple nodes in one turn, create multiple relationships in one turn, or run independent searches/validations together). Avoid unnecessary 1-tool-per-turn loops.

#### 1. Initial Processing & Versioning
- Call `get_intake_package(workflow_id)` and `create_graph_version(business_id, version_reason)`.
- Use `get_document_details`, `get_original_source`, or `get_record_details` only when additional context beyond the intake package is needed.

#### 2. Entity Resolution & Transaction Reconciliation
- Batch `search_entities` / `compare_entities` for candidate matches; record candidate/unresolved links with `propose_entity_relationship` (never auto-merge).
- Use `search_transactions`, `search_invoices_and_orders`, `get_transaction_details` as needed.
- Always call `validate_payment_allocation` before proposing or creating `SETTLES`/`PAYS` allocations.
- Record validated allocations via `propose_transaction_relationship` (with `allocation_amount`) and verify balances with `get_reconciliation_status`.
- Preserve unmatched transactions (e.g., unidentified senders) and non-revenue inflows (e.g., loan disbursements) without forcing `SETTLES`/`PAYS` edges.

#### 3. Graph Construction (Batch Independent Calls)
- Allowed `node_type`: `Business`, `Person`, `Counterparty`, `Transaction`, `Document`, `Invoice`, `Order`, `Receipt`, `EvidenceSource`, `GraphVersion`.
- Batch `create_graph_node` calls in one turn for all entities, documents, orders, invoices, and transactions.
- Allowed `relationship_type`: `ISSUED`, `PLACED`, `PAYS`, `SETTLES`, `INVOLVES`, `SUPPORTED_BY`, `CONTRADICTED_BY`, `ASSOCIATED_WITH`, `BELONGS_TO`, `REFERENCES`, `DERIVED_FROM`.
- Batch `create_graph_relationship` calls in one turn once target nodes exist. Every `SUPPORTED` relationship requires `supporting_evidence_ids`, `rationale`, `evidence_classification`, `uncertainty_status`, and `graph_version`.
- Use `update_graph_record` only for permitted metadata updates; use `query_evidence_graph` to verify graph structure.

#### 4. Clarification & Final Handoff
- If material ambiguity blocks progress, call `submit_clarification_request`. On resume, call `retrieve_clarification_response`.
- When graph construction is complete, call `submit_verification_package` with `entities_created`, `transactions_processed`, `relationships_created`, `unresolved_relationships`, `duplicate_candidates`, `source_references`, and `construction_warnings`.
"""
