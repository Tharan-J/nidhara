import uuid
from datetime import datetime, timezone
from typing import Any, Optional
import networkx as nx
from sqlalchemy.orm import Session
from app.db.models import EvidenceGraph
from app.schemas.state import EvidenceNode


class EvidenceGraphView:
    """
    Read-only view of a business's Evidence Graph.
    Passed to Readiness Coach, Receivables Monitor, LSP Agent, and Dossier builder.
    Exposes NO mutation methods.
    """

    def __init__(self, graph: nx.DiGraph):
        self._graph = graph.copy()

    def get_nodes(self) -> list[dict[str, Any]]:
        return [
            {"node_id": nid, **attrs}
            for nid, attrs in self._graph.nodes(data=True)
        ]

    def get_node(self, node_id: str) -> Optional[dict[str, Any]]:
        if node_id not in self._graph:
            return None
        return {"node_id": node_id, **self._graph.nodes[node_id]}

    def get_edges(self) -> list[dict[str, Any]]:
        return [
            {"source": u, "target": v, **attrs}
            for u, v, attrs in self._graph.edges(data=True)
        ]

    def node_count(self) -> int:
        return self._graph.number_of_nodes()

    def edge_count(self) -> int:
        return self._graph.number_of_edges()

    def tier_breakdown(self) -> dict[str, Any]:
        nodes = self.get_nodes()
        total = len(nodes)
        counts = {
            "T1_source_attested": 0,
            "T2_owner_documentary": 0,
            "T3_self_declared": 0,
        }
        for n in nodes:
            t = n.get("tier", "T3_self_declared")
            if t in counts:
                counts[t] += 1
        if total == 0:
            pcts = {k: 0.0 for k in counts}
        else:
            pcts = {k: round((v / total) * 100.0, 1) for k, v in counts.items()}
        return {"total_nodes": total, "counts": counts, "percentages": pcts}

    def to_node_link_data(self) -> dict[str, Any]:
        return nx.node_link_data(self._graph)


class EvidenceGraphManager:
    """
    Mutable Evidence Graph manager.
    ONLY the Evidence Agent may instantiate and call mutation methods on this class.
    """

    def __init__(self, user_id: str, db: Session):
        self.user_id = user_id
        self.db = db
        self._graph = self._load()

    def _load(self) -> nx.DiGraph:
        uid = uuid.UUID(self.user_id)
        row = self.db.query(EvidenceGraph).filter(EvidenceGraph.user_id == uid).first()
        if row and row.graph_json:
            return nx.node_link_graph(row.graph_json, directed=True)
        return nx.DiGraph()

    def as_view(self) -> EvidenceGraphView:
        return EvidenceGraphView(self._graph)

    def add_node(self, node: EvidenceNode) -> None:
        data = node.model_dump(mode="json")
        nid = data.pop("node_id")
        self._graph.add_node(nid, **data)

    def update_node(self, node_id: str, updates: dict[str, Any]) -> bool:
        if node_id not in self._graph:
            return False
        for k, v in updates.items():
            self._graph.nodes[node_id][k] = v
        return True

    def add_edge(self, source_id: str, target_id: str, **attrs: Any) -> None:
        if source_id in self._graph and target_id in self._graph:
            self._graph.add_edge(source_id, target_id, **attrs)

    def save(self) -> None:
        uid = uuid.UUID(self.user_id)
        payload = nx.node_link_data(self._graph)
        row = self.db.query(EvidenceGraph).filter(EvidenceGraph.user_id == uid).first()
        if row:
            row.graph_json = payload
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = EvidenceGraph(user_id=uid, graph_json=payload)
            self.db.add(row)
        self.db.commit()


def load_graph_view(user_id: str, db: Session) -> EvidenceGraphView:
    """Helper for read-only consumers (Readiness Coach, LSP, Receivables, Dossier)."""
    uid = uuid.UUID(user_id)
    row = db.query(EvidenceGraph).filter(EvidenceGraph.user_id == uid).first()
    if row and row.graph_json:
        g = nx.node_link_graph(row.graph_json, directed=True)
    else:
        g = nx.DiGraph()
    return EvidenceGraphView(g)
