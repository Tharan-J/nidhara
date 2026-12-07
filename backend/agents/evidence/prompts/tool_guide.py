"""Version-controlled Tool-Use Guide for Nidhara's Evidence Agent."""

TOOL_GUIDE_VERSION = "1.1.0"

EVIDENCE_AGENT_TOOL_GUIDE = """### Evidence Agent Tool-Use Guide (v1.1.0)

**Execution Efficiency**: Batch independent tool calls together in a single turn whenever possible (e.g., create multiple nodes in one turn, create multiple relationships in one turn, or run independent searches/validations together). Avoid unnecessary 1-tool-per-turn loops.

#### 1. Initial Processing & Versioning
- Call `get_intake_package(workflow_id)` and `create_graph_version(business_id, version_reason)`.
- Immediately call `materialize_intake_records(graph_version)` to deterministically create all `Document`, `Transaction`, `Invoice`, `Order`, and `Receipt` nodes from the intake package.
- Once `materialize_intake_records` succeeds, **DO NOT** call `create_graph_node` for `Document`, `Transaction`, `Invoice`, `Order`, or `Receipt` nodes—they already exist in Neo4j for this `graph_version`. Focus exclusively on `Business`/`Person`/`Counterparty` nodes, reconciliation, relationship construction, and evidence reasoning.
- Use `get_document_details`, `get_original_source`, or `get_record_details` only when additional context beyond the intake package is needed.

#### 2. Entity Resolution & Transaction Reconciliation
- Call `find_reconciliation_candidates()` to inspect exact reference matches, cashbook-to-bank matches, document links, counterparty links, ambiguous same-amount pairs, and unmatched transactions.
- Batch `search_entities` / `compare_entities` for candidate matches; record candidate/unresolved links with `propose_entity_relationship` (never auto-merge).
- Always call `validate_payment_allocation` before persisting `SETTLES`/`PAYS` allocations (including partial payments).
- Use `batch_create_graph_relationships` to persist supported `SUPPORTED_BY` (record -> Document), `INVOLVES` (record -> Counterparty/Person), `SETTLES`/`PAYS` (exact reference-matched Transaction -> Invoice/Order), and `SUPPORTED_BY`/`ASSOCIATED_WITH` (verified cashbook-to-bank matches).
- Preserve unmatched transactions (e.g., unidentified senders, round-amount transfers, ATM withdrawals) and ambiguous amount-only pairs WITHOUT forcing `SETTLES`/`PAYS` edges; list them in `unresolved_relationships` / `construction_warnings` on handoff.

#### 3. Graph Construction (Batch Independent Calls)
- Allowed `node_type`: `Business`, `Person`, `Counterparty`, `Transaction`, `Document`, `Invoice`, `Order`, `Receipt`, `EvidenceSource`, `GraphVersion`.
- Batch `create_graph_node` calls in one turn for `Business`, `Person`, and `Counterparty` entities (and any new nodes not in `materialize_intake_records`).
- When creating the `Business` node, include `registration_numbers` and `declared_attributes` from `business_profile` in `properties`.
- Allowed `relationship_type`: `ISSUED`, `PLACED`, `PAYS`, `SETTLES`, `INVOLVES`, `SUPPORTED_BY`, `CONTRADICTED_BY`, `ASSOCIATED_WITH`, `BELONGS_TO`, `REFERENCES`, `DERIVED_FROM`.
- Schema rules: `Counterparty -[ISSUED]-> Invoice|Receipt|Document` and `Counterparty -[PLACED]-> Order` (never `ISSUED`/`PLACED` to `Business`); `Business <-> Counterparty` uses `ASSOCIATED_WITH`; `Transaction -[SETTLES|PAYS]-> Invoice|Order`; `Transaction|Invoice|Order|Receipt -[INVOLVES]-> Counterparty`.
- Batch `create_graph_relationship` calls in one turn once target nodes exist. Every `SUPPORTED` relationship requires `supporting_evidence_ids`, `rationale`, `evidence_classification`, `uncertainty_status`, and `graph_version`.
- Use `update_graph_record` only for permitted metadata updates; use `query_evidence_graph` to verify graph structure.

#### 4. Clarification & Final Handoff
- If material business ambiguity blocks progress, call `submit_clarification_request`. Never ask the business owner technical questions about tool limits, batching, or internal implementation. On resume, call `retrieve_clarification_response`.
- When graph construction is complete, call `submit_verification_package` with `entities_created`, `transactions_processed`, `relationships_created`, `unresolved_relationships`, `duplicate_candidates`, `source_references`, and `construction_warnings`.
"""
