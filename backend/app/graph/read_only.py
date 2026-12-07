"""Read-only, business-scoped, bounded Neo4j graph reader for Nidhara Verification Agent."""

import json
from typing import Any
from neo4j import Query

from app.core.config import get_settings
from app.core.exceptions import GraphSchemaViolationError, ReadOnlyGraphViolationError
from app.graph.client import Neo4jClient
from app.graph.schema import NodeType, RelationshipType


def _parse_json_prop(raw: Any, default: Any) -> Any:
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return default
    return raw if raw is not None else default


class ReadOnlyEvidenceGraphReader:
    """Strictly read-only, parameterized, bounded Neo4j reader for Verification & Case Agents."""

    def __init__(self, client: Neo4jClient, *, query_timeout_seconds: float | None = None) -> None:
        self._client = client
        settings = get_settings()
        self._max_limit = settings.verification_agent_graph_traversal_limit
        self._query_timeout_seconds = (
            float(query_timeout_seconds)
            if query_timeout_seconds is not None
            else float(settings.neo4j_query_timeout_seconds)
        )

    def _run_read(self, session: Any, cypher: str, **params: Any) -> Any:
        """Execute a read-only Cypher query with a native Neo4j Query timeout."""
        return session.run(Query(cypher, timeout=self._query_timeout_seconds), **params)

    def _clamp_limit(self, limit: int | None) -> int:
        if limit is None:
            return min(25, self._max_limit)
        return max(1, min(limit, self._max_limit))

    def _validate_rel_types(self, relationship_types: list[str] | None) -> list[str]:
        if not relationship_types:
            return []
        validated: list[str] = []
        for rt in relationship_types:
            try:
                validated.append(RelationshipType(rt).value)
            except ValueError as exc:
                raise GraphSchemaViolationError(
                    f"Unsupported relationship_type '{rt}' in read query."
                ) from exc
        return validated

    def get_graph_overview(self, *, business_id: str, graph_version: str) -> dict[str, Any]:
        """Return bounded counts of node categories, relationship types, and coverage metadata."""
        node_counts_q = (
            "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "RETURN n.node_type AS node_type, count(n) AS cnt"
        )
        rel_counts_q = (
            "MATCH (s:EvidenceNode {business_id: $business_id, graph_version: $graph_version})"
            "-[r]->"
            "(t:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "RETURN r.relationship_type AS relationship_type, "
            "       r.uncertainty_status AS uncertainty_status, count(r) AS cnt"
        )
        sample_nodes_q = (
            "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "RETURN n.node_id AS node_id, n.node_type AS node_type, "
            "       n.evidence_classification AS evidence_classification "
            "LIMIT $limit"
        )

        with self._client.driver.session(database=self._client.database) as session:
            node_counts = {
                row["node_type"]: row["cnt"]
                for row in self._run_read(session, 
                    node_counts_q, business_id=business_id, graph_version=graph_version
                )
            }
            rel_rows = list(
                self._run_read(session, rel_counts_q, business_id=business_id, graph_version=graph_version)
            )
            sample_nodes = [
                dict(row)
                for row in self._run_read(session, 
                    sample_nodes_q,
                    business_id=business_id,
                    graph_version=graph_version,
                    limit=self._clamp_limit(30),
                )
            ]

        rel_counts: dict[str, int] = {}
        uncertainty_breakdown: dict[str, int] = {}
        for row in rel_rows:
            rt = row["relationship_type"] or "UNKNOWN"
            us = row["uncertainty_status"] or "UNKNOWN"
            cnt = int(row["cnt"])
            rel_counts[rt] = rel_counts.get(rt, 0) + cnt
            uncertainty_breakdown[us] = uncertainty_breakdown.get(us, 0) + cnt

        return {
            "business_id": business_id,
            "graph_version": graph_version,
            "node_counts_by_type": node_counts,
            "total_nodes": sum(node_counts.values()),
            "relationship_counts_by_type": rel_counts,
            "total_relationships": sum(rel_counts.values()),
            "relationship_uncertainty_breakdown": uncertainty_breakdown,
            "sample_node_ids": sample_nodes,
        }

    def get_node_details(
        self, *, business_id: str, graph_version: str, node_id: str
    ) -> dict[str, Any] | None:
        """Retrieve a single node, its provenance, and connected relationship inventory."""
        node_q = (
            "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $node_id}) "
            "RETURN properties(n) AS props"
        )
        inv_q = (
            "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $node_id}) "
            "OPTIONAL MATCH (n)-[out_r]->(out_t:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "OPTIONAL MATCH (in_s:EvidenceNode {business_id: $business_id, graph_version: $graph_version})-[in_r]->(n) "
            "RETURN collect(DISTINCT {direction: 'OUTGOING', relationship_id: out_r.relationship_id, "
            "       relationship_type: out_r.relationship_type, target_node_id: out_t.node_id, "
            "       target_node_type: out_t.node_type, uncertainty_status: out_r.uncertainty_status, "
            "       evidence_classification: out_r.evidence_classification}) AS outgoing, "
            "       collect(DISTINCT {direction: 'INCOMING', relationship_id: in_r.relationship_id, "
            "       relationship_type: in_r.relationship_type, source_node_id: in_s.node_id, "
            "       source_node_type: in_s.node_type, uncertainty_status: in_r.uncertainty_status, "
            "       evidence_classification: in_r.evidence_classification}) AS incoming"
        )

        with self._client.driver.session(database=self._client.database) as session:
            rec = self._run_read(session, 
                node_q, business_id=business_id, graph_version=graph_version, node_id=node_id
            ).single()
            if not rec:
                return None
            inv = self._run_read(session, 
                inv_q, business_id=business_id, graph_version=graph_version, node_id=node_id
            ).single()

        props = dict(rec["props"])
        outgoing = [r for r in (inv["outgoing"] if inv else []) if r.get("relationship_id")]
        incoming = [r for r in (inv["incoming"] if inv else []) if r.get("relationship_id")]

        return {
            "business_id": business_id,
            "graph_version": graph_version,
            "node_id": props.get("node_id"),
            "node_label": props.get("node_type"),
            "properties": _parse_json_prop(props.get("properties_json"), {}),
            "source_references": _parse_json_prop(props.get("source_references_json"), []),
            "provenance": {
                "construction_provenance": props.get("construction_provenance"),
                "evidence_classification": props.get("evidence_classification"),
                "uncertainty_status": props.get("uncertainty_status"),
                "created_at": props.get("created_at"),
                "updated_at": props.get("updated_at"),
            },
            "connected_relationships": outgoing[: self._max_limit] + incoming[: self._max_limit],
        }

    def expand_node(
        self,
        *,
        business_id: str,
        graph_version: str,
        node_id: str,
        relationship_types: list[str] | None = None,
        depth: int = 1,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Bounded neighborhood expansion around a node."""
        clamped_depth = max(1, min(depth, 3))
        clamped_limit = self._clamp_limit(limit)
        validated_rels = self._validate_rel_types(relationship_types)
        rel_pattern = ":" + "|".join(validated_rels) if validated_rels else ""

        query = (
            "MATCH (start:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $node_id}) "
            f"OPTIONAL MATCH path = (start)-[r{rel_pattern}*1..{clamped_depth}]-(neighbor:EvidenceNode) "
            "WHERE neighbor.business_id = $business_id AND neighbor.graph_version = $graph_version "
            "WITH start, neighbor, relationships(path) AS rels "
            "LIMIT $limit "
            "RETURN properties(start) AS start_props, "
            "       collect(DISTINCT properties(neighbor)) AS neighbors, "
            "       [rel IN collect(rels) | [x IN rel | { "
            "           relationship_id: x.relationship_id, "
            "           relationship_type: x.relationship_type, "
            "           source_node_id: startNode(x).node_id, "
            "           target_node_id: endNode(x).node_id, "
            "           uncertainty_status: x.uncertainty_status, "
            "           evidence_classification: x.evidence_classification, "
            "           construction_provenance: x.construction_provenance, "
            "           rationale: x.rationale, "
            "           supporting_evidence_ids_json: x.supporting_evidence_ids_json "
            "       }]] AS rel_lists"
        )

        with self._client.driver.session(database=self._client.database) as session:
            row = self._run_read(session, 
                query,
                business_id=business_id,
                graph_version=graph_version,
                node_id=node_id,
                limit=clamped_limit,
            ).single()

        if not row or not row["start_props"]:
            return {
                "business_id": business_id,
                "graph_version": graph_version,
                "center_node": None,
                "connected_nodes": [],
                "relationships": [],
            }

        rels_by_id: dict[str, dict[str, Any]] = {}
        for rlist in row["rel_lists"] or []:
            for r in rlist or []:
                rid = r.get("relationship_id")
                if rid:
                    direction = "OUTGOING" if r.get("source_node_id") == node_id else (
                        "INCOMING" if r.get("target_node_id") == node_id else "INDIRECT"
                    )
                    rels_by_id[rid] = {
                        **r,
                        "direction": direction,
                        "supporting_evidence_ids": _parse_json_prop(
                            r.get("supporting_evidence_ids_json"), []
                        ),
                    }

        neighbors = []
        for n in row["neighbors"] or []:
            if n:
                neighbors.append(
                    {
                        "node_id": n.get("node_id"),
                        "node_type": n.get("node_type"),
                        "evidence_classification": n.get("evidence_classification"),
                        "uncertainty_status": n.get("uncertainty_status"),
                        "properties": _parse_json_prop(n.get("properties_json"), {}),
                    }
                )

        return {
            "business_id": business_id,
            "graph_version": graph_version,
            "center_node_id": node_id,
            "connected_nodes": neighbors[:clamped_limit],
            "relationships": list(rels_by_id.values())[:clamped_limit],
        }

    def trace_relationship_path(
        self,
        *,
        business_id: str,
        graph_version: str,
        start_node_id: str,
        end_node_id: str,
        allowed_relationship_types: list[str] | None = None,
        max_depth: int = 4,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Find bounded paths between two entities within the same business and graph version."""
        clamped_depth = max(1, min(max_depth, 5))
        clamped_limit = max(1, min(limit, 20))
        validated_rels = self._validate_rel_types(allowed_relationship_types)
        rel_pattern = ":" + "|".join(validated_rels) if validated_rels else ""

        query = (
            "MATCH (s:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $start_id}) "
            "MATCH (t:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_id: $end_id}) "
            f"MATCH path = (s)-[r{rel_pattern}*1..{clamped_depth}]-(t) "
            "WHERE ALL(n IN nodes(path) WHERE n.business_id = $business_id AND n.graph_version = $graph_version) "
            "RETURN [n IN nodes(path) | {node_id: n.node_id, node_type: n.node_type}] AS path_nodes, "
            "       [rel IN relationships(path) | { "
            "           relationship_id: rel.relationship_id, "
            "           relationship_type: rel.relationship_type, "
            "           source_node_id: startNode(rel).node_id, "
            "           target_node_id: endNode(rel).node_id, "
            "           uncertainty_status: rel.uncertainty_status, "
            "           evidence_classification: rel.evidence_classification, "
            "           construction_provenance: rel.construction_provenance, "
            "           rationale: rel.rationale "
            "       }] AS path_rels "
            "LIMIT $limit"
        )

        with self._client.driver.session(database=self._client.database) as session:
            rows = list(
                self._run_read(session, 
                    query,
                    business_id=business_id,
                    graph_version=graph_version,
                    start_id=start_node_id,
                    end_id=end_node_id,
                    limit=clamped_limit,
                )
            )

        paths = []
        for row in rows:
            rels = row["path_rels"] or []
            is_direct = len(rels) == 1
            has_inferred = any(
                r.get("uncertainty_status") in {"CANDIDATE", "UNRESOLVED"} for r in rels
            )
            has_contradicted = any(
                r.get("uncertainty_status") == "CONTRADICTED" for r in rels
            )
            paths.append(
                {
                    "nodes": row["path_nodes"],
                    "relationships": rels,
                    "hop_count": len(rels),
                    "link_nature": "DIRECT" if is_direct and not has_inferred else "INDIRECT_OR_INFERRED",
                    "has_contradiction": has_contradicted,
                }
            )

        return {
            "business_id": business_id,
            "graph_version": graph_version,
            "start_node_id": start_node_id,
            "end_node_id": end_node_id,
            "paths_found": len(paths),
            "paths": paths,
        }

    def inspect_relationship(
        self, *, business_id: str, graph_version: str, relationship_id: str
    ) -> dict[str, Any] | None:
        """Inspect a specific relationship with source/target nodes and provenance."""
        query = (
            "MATCH (s:EvidenceNode {business_id: $business_id, graph_version: $graph_version})"
            "-[r {relationship_id: $rel_id, business_id: $business_id, graph_version: $graph_version}]->"
            "(t:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "RETURN properties(s) AS src, properties(t) AS tgt, properties(r) AS rel"
        )
        with self._client.driver.session(database=self._client.database) as session:
            row = self._run_read(session, 
                query,
                business_id=business_id,
                graph_version=graph_version,
                rel_id=relationship_id,
            ).single()

        if not row:
            return None

        rel = dict(row["rel"])
        return {
            "business_id": business_id,
            "graph_version": graph_version,
            "relationship_id": rel.get("relationship_id"),
            "relationship_type": rel.get("relationship_type"),
            "source_node": {
                "node_id": row["src"].get("node_id"),
                "node_type": row["src"].get("node_type"),
                "evidence_classification": row["src"].get("evidence_classification"),
            },
            "target_node": {
                "node_id": row["tgt"].get("node_id"),
                "node_type": row["tgt"].get("node_type"),
                "evidence_classification": row["tgt"].get("evidence_classification"),
            },
            "properties": {
                "rationale": rel.get("rationale"),
                "uncertainty_status": rel.get("uncertainty_status"),
                "evidence_classification": rel.get("evidence_classification"),
            },
            "supporting_source_records": _parse_json_prop(
                rel.get("supporting_evidence_ids_json"), []
            ),
            "creation_provenance": {
                "construction_provenance": rel.get("construction_provenance"),
                "created_at": rel.get("created_at"),
                "updated_at": rel.get("updated_at"),
            },
        }

    def search_nodes(
        self,
        *,
        business_id: str,
        graph_version: str,
        node_type: str | None = None,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        """Bounded parameterized node listing/filtering."""
        clamped_limit = self._clamp_limit(limit)
        if node_type:
            NodeType(node_type)  # validate against enum
            query = (
                "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version, node_type: $node_type}) "
                "RETURN properties(n) AS props LIMIT $limit"
            )
            params: dict[str, Any] = {
                "business_id": business_id,
                "graph_version": graph_version,
                "node_type": node_type,
                "limit": clamped_limit,
            }
        else:
            query = (
                "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
                "RETURN properties(n) AS props LIMIT $limit"
            )
            params = {
                "business_id": business_id,
                "graph_version": graph_version,
                "limit": clamped_limit,
            }

        with self._client.driver.session(database=self._client.database) as session:
            rows = list(self._run_read(session, query, **params))

        return [
            {
                "node_id": r["props"].get("node_id"),
                "node_type": r["props"].get("node_type"),
                "evidence_classification": r["props"].get("evidence_classification"),
                "uncertainty_status": r["props"].get("uncertainty_status"),
                "properties": _parse_json_prop(r["props"].get("properties_json"), {}),
            }
            for r in rows
        ]

    def verify_reference_ids(
        self,
        *,
        business_id: str,
        graph_version: str,
        reference_ids: list[str],
    ) -> set[str]:
        """Return the subset of reference_ids that exist as EvidenceNode or relationship IDs."""
        cleaned = [r.strip() for r in reference_ids if r and r.strip()]
        if not cleaned:
            return set()
        node_q = (
            "MATCH (n:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "WHERE n.node_id IN $ref_ids "
            "RETURN n.node_id AS ref_id"
        )
        rel_q = (
            "MATCH (:EvidenceNode {business_id: $business_id, graph_version: $graph_version})"
            "-[r]-"
            "(:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "WHERE r.relationship_id IN $ref_ids "
            "RETURN r.relationship_id AS ref_id"
        )
        with self._client.driver.session(database=self._client.database) as session:
            found_nodes = {
                row["ref_id"]
                for row in self._run_read(session, 
                    node_q,
                    business_id=business_id,
                    graph_version=graph_version,
                    ref_ids=cleaned,
                )
                if row.get("ref_id")
            }
            found_rels = {
                row["ref_id"]
                for row in self._run_read(session, 
                    rel_q,
                    business_id=business_id,
                    graph_version=graph_version,
                    ref_ids=cleaned,
                )
                if row.get("ref_id")
            }
        return found_nodes | found_rels

    def list_nodes_paginated(
        self,
        *,
        business_id: str,
        graph_version: str,
        node_type: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Deterministic, read-only paginated node listing scoped to business_id and graph_version."""
        clamped_limit = self._clamp_limit(limit)
        safe_offset = max(0, int(offset))
        where_extra = ""
        params: dict[str, Any] = {
            "business_id": business_id,
            "graph_version": graph_version,
            "offset": safe_offset,
            "limit": clamped_limit,
        }
        if node_type:
            NodeType(node_type)
            where_extra = ", node_type: $node_type"
            params["node_type"] = node_type

        count_q = (
            f"MATCH (n:EvidenceNode {{business_id: $business_id, graph_version: $graph_version{where_extra}}}) "
            "RETURN count(n) AS total"
        )
        data_q = (
            f"MATCH (n:EvidenceNode {{business_id: $business_id, graph_version: $graph_version{where_extra}}}) "
            "RETURN properties(n) AS props "
            "ORDER BY n.node_id ASC "
            "SKIP $offset LIMIT $limit"
        )

        with self._client.driver.session(database=self._client.database) as session:
            total_row = self._run_read(session, count_q, **params).single()
            total = int(total_row["total"]) if total_row else 0
            rows = list(self._run_read(session, data_q, **params))

        items = [
            {
                "node_id": r["props"].get("node_id"),
                "node_type": r["props"].get("node_type"),
                "evidence_classification": r["props"].get("evidence_classification"),
                "uncertainty_status": r["props"].get("uncertainty_status"),
                "construction_provenance": r["props"].get("construction_provenance"),
                "source_references": _parse_json_prop(r["props"].get("source_references_json"), []),
                "properties": _parse_json_prop(r["props"].get("properties_json"), {}),
                "created_at": r["props"].get("created_at"),
                "updated_at": r["props"].get("updated_at"),
            }
            for r in rows
        ]
        return {
            "items": items,
            "total": total,
            "offset": safe_offset,
            "limit": clamped_limit,
            "has_more": (safe_offset + len(items)) < total,
        }

    def list_relationships_paginated(
        self,
        *,
        business_id: str,
        graph_version: str,
        relationship_types: list[str] | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Deterministic, read-only paginated relationship listing scoped to business_id and graph_version."""
        clamped_limit = self._clamp_limit(limit)
        safe_offset = max(0, int(offset))
        rel_filter = ""
        if relationship_types:
            validated_rels = self._validate_rel_types(relationship_types)
            rel_filter = ":" + "|".join(validated_rels)

        params: dict[str, Any] = {
            "business_id": business_id,
            "graph_version": graph_version,
            "offset": safe_offset,
            "limit": clamped_limit,
        }
        count_q = (
            f"MATCH (s:EvidenceNode {{business_id: $business_id, graph_version: $graph_version}})"
            f"-[r{rel_filter}]->"
            "(t:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "RETURN count(r) AS total"
        )
        data_q = (
            f"MATCH (s:EvidenceNode {{business_id: $business_id, graph_version: $graph_version}})"
            f"-[r{rel_filter}]->"
            "(t:EvidenceNode {business_id: $business_id, graph_version: $graph_version}) "
            "RETURN s.node_id AS source_node_id, s.node_type AS source_node_type, "
            "       t.node_id AS target_node_id, t.node_type AS target_node_type, "
            "       properties(r) AS rel_props "
            "ORDER BY r.relationship_id ASC "
            "SKIP $offset LIMIT $limit"
        )

        with self._client.driver.session(database=self._client.database) as session:
            total_row = self._run_read(session, count_q, **params).single()
            total = int(total_row["total"]) if total_row else 0
            rows = list(self._run_read(session, data_q, **params))

        items = [
            {
                "relationship_id": r["rel_props"].get("relationship_id"),
                "relationship_type": r["rel_props"].get("relationship_type"),
                "source_node_id": r["source_node_id"],
                "source_node_type": r["source_node_type"],
                "target_node_id": r["target_node_id"],
                "target_node_type": r["target_node_type"],
                "evidence_classification": r["rel_props"].get("evidence_classification"),
                "uncertainty_status": r["rel_props"].get("uncertainty_status"),
                "supporting_evidence_ids": _parse_json_prop(
                    r["rel_props"].get("supporting_evidence_ids_json"), []
                ),
                "rationale": r["rel_props"].get("rationale"),
                "construction_provenance": r["rel_props"].get("construction_provenance"),
            }
            for r in rows
        ]
        return {
            "items": items,
            "total": total,
            "offset": safe_offset,
            "limit": clamped_limit,
            "has_more": (safe_offset + len(items)) < total,
        }

    @staticmethod
    def forbid_write_operation(operation: str) -> None:
        """Guardrail ensuring Verification Agent cannot invoke graph write operations."""
        raise ReadOnlyGraphViolationError(
            f"Nidhara Verification Agent has strictly read-only graph access; '{operation}' is forbidden."
        )
