"""Business-scoped, idempotent Neo4j repository for the Evidence Graph."""

from datetime import datetime, timezone
import json
from typing import Any

from app.core.exceptions import BusinessScopeViolationError, GraphSchemaViolationError
from app.graph.client import Neo4jClient
from app.graph.schema import (
    NodeType,
    RelationshipType,
    validate_node_type,
    validate_relationship,
)
from app.schemas.evidence import EvidenceClassification, UncertaintyStatus


def _serialize_props(data: dict[str, Any]) -> str:
    return json.dumps(data, default=str)


class EvidenceGraphRepository:
    """Restricted graph repository enforcing business isolation and schema rules."""

    def __init__(self, client: Neo4jClient) -> None:
        self._client = client

    def create_node(
        self,
        *,
        business_id: str,
        graph_version: str,
        node_type: str,
        stable_node_id: str,
        properties: dict[str, Any],
        source_references: list[dict[str, Any]],
        evidence_classification: EvidenceClassification,
        uncertainty_status: UncertaintyStatus = UncertaintyStatus.SUPPORTED,
        construction_provenance: str = "evidence_agent",
    ) -> dict[str, Any]:
        """Idempotently create or merge a typed graph node scoped to business_id and graph_version."""
        validated_type = validate_node_type(node_type)
        now_iso = datetime.now(timezone.utc).isoformat()

        # Prevent caller properties from overwriting protected provenance/scope keys
        safe_props = {
            k: v
            for k, v in properties.items()
            if k
            not in {
                "node_id",
                "business_id",
                "graph_version",
                "node_type",
                "source_references_json",
                "evidence_classification",
                "created_at",
            }
            and isinstance(v, (str, int, float, bool))
        }
        extra_properties_json = _serialize_props(properties)

        query = (
            f"MERGE (n:EvidenceNode:{validated_type.value} "
            "{business_id: $business_id, graph_version: $graph_version, node_id: $node_id}) "
            "ON CREATE SET n.created_at = $created_at "
            "SET n.node_type = $node_type, "
            "    n.evidence_classification = $evidence_classification, "
            "    n.uncertainty_status = $uncertainty_status, "
            "    n.construction_provenance = $construction_provenance, "
            "    n.source_references_json = $source_references_json, "
            "    n.properties_json = $extra_properties_json, "
            "    n.updated_at = $created_at, "
            "    n += $safe_props "
            "RETURN n.node_id AS node_id, n.node_type AS node_type, "
            "       n.business_id AS business_id, n.graph_version AS graph_version, "
            "       n.evidence_classification AS evidence_classification, "
            "       n.created_at AS created_at"
        )

        with self._client.driver.session(database=self._client.database) as session:
            record = session.run(
                query,
                business_id=business_id,
                graph_version=graph_version,
                node_id=stable_node_id,
                node_type=validated_type.value,
                evidence_classification=evidence_classification.value,
                uncertainty_status=uncertainty_status.value,
                construction_provenance=construction_provenance,
                source_references_json=_serialize_props(source_references),
                extra_properties_json=extra_properties_json,
                safe_props=safe_props,
                created_at=now_iso,
            ).single()

        return dict(record) if record else {}

    def get_node(
        self, *, business_id: str, graph_version: str, node_id: str
    ) -> dict[str, Any] | None:
        """Fetch a single node within the active business and graph version."""
        query = (
            "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $node_id}) "
            "RETURN n"
        )
        with self._client.driver.session(database=self._client.database) as session:
            rec = session.run(
                query,
                business_id=business_id,
                graph_version=graph_version,
                node_id=node_id,
            ).single()
        if not rec:
            return None
        return dict(rec["n"])

    def create_relationship(
        self,
        *,
        business_id: str,
        graph_version: str,
        source_node_id: str,
        target_node_id: str,
        relationship_type: str,
        supporting_evidence_ids: list[str],
        rationale: str,
        evidence_classification: EvidenceClassification,
        uncertainty_status: UncertaintyStatus,
        construction_provenance: str = "evidence_agent",
    ) -> dict[str, Any]:
        """Validate node compatibility and idempotently create a relationship."""
        src = self.get_node(
            business_id=business_id, graph_version=graph_version, node_id=source_node_id
        )
        if src is None:
            raise GraphSchemaViolationError(
                f"Source node '{source_node_id}' does not exist in business '{business_id}' version '{graph_version}'."
            )

        tgt = self.get_node(
            business_id=business_id, graph_version=graph_version, node_id=target_node_id
        )
        if tgt is None:
            raise GraphSchemaViolationError(
                f"Target node '{target_node_id}' does not exist in business '{business_id}' version '{graph_version}'."
            )

        if src.get("business_id") != business_id or tgt.get("business_id") != business_id:
            raise BusinessScopeViolationError("Cross-business graph relationship is forbidden.")

        src_type = NodeType(src["node_type"])
        tgt_type = NodeType(tgt["node_type"])
        validated_rel = validate_relationship(relationship_type, src_type, tgt_type)

        if not supporting_evidence_ids and uncertainty_status == UncertaintyStatus.SUPPORTED:
            raise GraphSchemaViolationError(
                "A SUPPORTED relationship must include at least one supporting_evidence_id."
            )

        rel_id = f"{source_node_id}:{validated_rel.value}:{target_node_id}:{graph_version}"
        now_iso = datetime.now(timezone.utc).isoformat()

        query = (
            "MATCH (s:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $src_id}) "
            "MATCH (t:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $tgt_id}) "
            f"MERGE (s)-[r:{validated_rel.value} {{relationship_id: $rel_id, business_id: $business_id, graph_version: $graph_version}}]->(t) "
            "ON CREATE SET r.created_at = $created_at "
            "SET r.relationship_type = $rel_type, "
            "    r.supporting_evidence_ids_json = $supporting_evidence_ids_json, "
            "    r.rationale = $rationale, "
            "    r.evidence_classification = $evidence_classification, "
            "    r.uncertainty_status = $uncertainty_status, "
            "    r.construction_provenance = $construction_provenance, "
            "    r.updated_at = $created_at "
            "RETURN r.relationship_id AS relationship_id, r.relationship_type AS relationship_type, "
            "       s.node_id AS source_node_id, t.node_id AS target_node_id, "
            "       r.evidence_classification AS evidence_classification, "
            "       r.uncertainty_status AS uncertainty_status, r.created_at AS created_at"
        )

        with self._client.driver.session(database=self._client.database) as session:
            rec = session.run(
                query,
                business_id=business_id,
                graph_version=graph_version,
                src_id=source_node_id,
                tgt_id=target_node_id,
                rel_id=rel_id,
                rel_type=validated_rel.value,
                supporting_evidence_ids_json=_serialize_props(supporting_evidence_ids),
                rationale=rationale,
                evidence_classification=evidence_classification.value,
                uncertainty_status=uncertainty_status.value,
                construction_provenance=construction_provenance,
                created_at=now_iso,
            ).single()

        return dict(rec) if rec else {}

    def update_record_metadata(
        self,
        *,
        business_id: str,
        graph_version: str,
        record_id: str,
        permitted_updates: dict[str, Any],
    ) -> dict[str, Any]:
        """Update permitted metadata on a node without altering original source fields."""
        allowed_keys = {
            "uncertainty_status",
            "evidence_classification",
            "rationale",
            "construction_notes",
            "resolution_status",
        }
        filtered = {k: v for k, v in permitted_updates.items() if k in allowed_keys}
        if not filtered:
            raise GraphSchemaViolationError(
                f"No permitted metadata keys in update. Allowed: {sorted(allowed_keys)}"
            )

        now_iso = datetime.now(timezone.utc).isoformat()
        query = (
            "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $record_id}) "
            "SET n += $updates, n.updated_at = $updated_at "
            "RETURN n.node_id AS node_id, n.node_type AS node_type, n.updated_at AS updated_at"
        )
        with self._client.driver.session(database=self._client.database) as session:
            rec = session.run(
                query,
                business_id=business_id,
                graph_version=graph_version,
                record_id=record_id,
                updates=filtered,
                updated_at=now_iso,
            ).single()
        if not rec:
            raise GraphSchemaViolationError(
                f"Node '{record_id}' not found in business '{business_id}' version '{graph_version}'."
            )
        return dict(rec)

    def query_neighborhood(
        self,
        *,
        business_id: str,
        graph_version: str,
        node_id: str,
        relationship_types: list[str] | None = None,
        traversal_depth: int = 1,
    ) -> dict[str, Any]:
        """Retrieve connected nodes and relationships within business and version boundaries."""
        depth = max(1, min(traversal_depth, 3))
        if relationship_types:
            validated = [RelationshipType(rt).value for rt in relationship_types]
            rel_pattern = ":" + "|".join(validated)
        else:
            rel_pattern = ""

        query = (
            "MATCH (start:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $node_id}) "
            f"OPTIONAL MATCH path = (start)-[r{rel_pattern}*1..{depth}]-(neighbor:EvidenceNode) "
            "WHERE neighbor.business_id = $business_id AND neighbor.graph_version = $graph_version "
            "RETURN start, collect(DISTINCT neighbor) AS neighbors, "
            "       [rel IN relationships(path) | properties(rel)] AS rels"
        )

        with self._client.driver.session(database=self._client.database) as session:
            records = list(
                session.run(
                    query,
                    business_id=business_id,
                    graph_version=graph_version,
                    node_id=node_id,
                )
            )

        if not records:
            return {"center_node": None, "neighbors": [], "relationships": []}

        center = dict(records[0]["start"])
        neighbors_map: dict[str, dict[str, Any]] = {}
        rels_map: dict[str, dict[str, Any]] = {}

        for row in records:
            for n in row["neighbors"]:
                if n is not None:
                    nd = dict(n)
                    neighbors_map[nd["node_id"]] = nd
            for rel in row["rels"] or []:
                if rel and "relationship_id" in rel:
                    rels_map[rel["relationship_id"]] = rel

        return {
            "center_node": center,
            "neighbors": list(neighbors_map.values()),
            "relationships": list(rels_map.values()),
        }

    def get_full_graph(
        self, *, business_id: str, graph_version: str
    ) -> dict[str, Any]:
        """Return all nodes and relationships for a business and graph version."""
        nodes_query = (
            "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "RETURN properties(n) AS props"
        )
        rels_query = (
            "MATCH (s:EvidenceNode {business_id: $business_id, graph_version: $graph_version})"
            "-[r]->"
            "(t:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "RETURN properties(r) AS props, s.node_id AS source_node_id, t.node_id AS target_node_id"
        )

        with self._client.driver.session(database=self._client.database) as session:
            nodes = [
                row["props"]
                for row in session.run(
                    nodes_query, business_id=business_id, graph_version=graph_version
                )
            ]
            rels = []
            for row in session.run(
                rels_query, business_id=business_id, graph_version=graph_version
            ):
                p = dict(row["props"])
                p["source_node_id"] = row["source_node_id"]
                p["target_node_id"] = row["target_node_id"]
                rels.append(p)

        return {"nodes": nodes, "relationships": rels}

    def get_unresolved_relationships(
        self, *, business_id: str, graph_version: str
    ) -> list[dict[str, Any]]:
        """Return all relationships marked UNRESOLVED, CANDIDATE, or CONTRADICTED."""
        query = (
            "MATCH (s:EvidenceNode {business_id: $business_id, graph_version: $graph_version})"
            "-[r]->"
            "(t:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "WHERE r.uncertainty_status IN ['UNRESOLVED', 'CANDIDATE', 'CONTRADICTED'] "
            "RETURN properties(r) AS props, s.node_id AS source_node_id, t.node_id AS target_node_id"
        )
        with self._client.driver.session(database=self._client.database) as session:
            results = []
            for row in session.run(
                query, business_id=business_id, graph_version=graph_version
            ):
                p = dict(row["props"])
                p["source_node_id"] = row["source_node_id"]
                p["target_node_id"] = row["target_node_id"]
                results.append(p)
        return results
