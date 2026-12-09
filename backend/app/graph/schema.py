"""Business Transaction Evidence Graph schema definitions and compatibility rules."""

from enum import Enum

from app.core.exceptions import GraphSchemaViolationError


class NodeType(str, Enum):
    """Allowed node labels in the Business Transaction Evidence Graph."""

    BUSINESS = "Business"
    PERSON = "Person"
    COUNTERPARTY = "Counterparty"
    TRANSACTION = "Transaction"
    DOCUMENT = "Document"
    INVOICE = "Invoice"
    ORDER = "Order"
    RECEIPT = "Receipt"
    EVIDENCE_SOURCE = "EvidenceSource"
    GRAPH_VERSION = "GraphVersion"
    BANK_ACCOUNT = "BankAccount"
    ASSET = "Asset"


class RelationshipType(str, Enum):
    """Allowed relationship types in the Business Transaction Evidence Graph."""

    ISSUED = "ISSUED"
    PLACED = "PLACED"
    PAYS = "PAYS"
    SETTLES = "SETTLES"
    INVOLVES = "INVOLVES"
    SUPPORTED_BY = "SUPPORTED_BY"
    CONTRADICTED_BY = "CONTRADICTED_BY"
    ASSOCIATED_WITH = "ASSOCIATED_WITH"
    BELONGS_TO = "BELONGS_TO"
    REFERENCES = "REFERENCES"
    DERIVED_FROM = "DERIVED_FROM"
    SUPPLIED_BY = "SUPPLIED_BY"
    PURCHASED_BY = "PURCHASED_BY"


_DOMAIN_NODES = {
    NodeType.BUSINESS,
    NodeType.PERSON,
    NodeType.COUNTERPARTY,
    NodeType.TRANSACTION,
    NodeType.DOCUMENT,
    NodeType.INVOICE,
    NodeType.ORDER,
    NodeType.RECEIPT,
    NodeType.EVIDENCE_SOURCE,
    NodeType.BANK_ACCOUNT,
    NodeType.ASSET,
}

ALLOWED_RELATIONSHIPS: dict[RelationshipType, set[tuple[NodeType, NodeType]]] = {
    RelationshipType.ISSUED: {
        (NodeType.BUSINESS, NodeType.INVOICE),
        (NodeType.COUNTERPARTY, NodeType.INVOICE),
        (NodeType.BUSINESS, NodeType.RECEIPT),
        (NodeType.COUNTERPARTY, NodeType.RECEIPT),
        (NodeType.BUSINESS, NodeType.DOCUMENT),
        (NodeType.COUNTERPARTY, NodeType.DOCUMENT),
    },
    RelationshipType.PLACED: {
        (NodeType.COUNTERPARTY, NodeType.ORDER),
        (NodeType.PERSON, NodeType.ORDER),
        (NodeType.BUSINESS, NodeType.ORDER),
    },
    RelationshipType.PAYS: {
        (NodeType.COUNTERPARTY, NodeType.TRANSACTION),
        (NodeType.PERSON, NodeType.TRANSACTION),
        (NodeType.BUSINESS, NodeType.TRANSACTION),
        (NodeType.TRANSACTION, NodeType.INVOICE),
        (NodeType.TRANSACTION, NodeType.ORDER),
        (NodeType.TRANSACTION, NodeType.ASSET),
    },
    RelationshipType.SETTLES: {
        (NodeType.TRANSACTION, NodeType.INVOICE),
        (NodeType.TRANSACTION, NodeType.ORDER),
        (NodeType.RECEIPT, NodeType.INVOICE),
        (NodeType.RECEIPT, NodeType.ORDER),
    },
    RelationshipType.INVOLVES: {
        (NodeType.TRANSACTION, NodeType.COUNTERPARTY),
        (NodeType.TRANSACTION, NodeType.PERSON),
        (NodeType.TRANSACTION, NodeType.BUSINESS),
        (NodeType.ORDER, NodeType.COUNTERPARTY),
        (NodeType.INVOICE, NodeType.COUNTERPARTY),
        (NodeType.RECEIPT, NodeType.COUNTERPARTY),
    },
    RelationshipType.SUPPORTED_BY: {
        (src, tgt)
        for src in _DOMAIN_NODES
        for tgt in {
            NodeType.EVIDENCE_SOURCE,
            NodeType.DOCUMENT,
            NodeType.RECEIPT,
            NodeType.TRANSACTION,
            NodeType.INVOICE,
        }
    },
    RelationshipType.CONTRADICTED_BY: {
        (src, tgt) for src in _DOMAIN_NODES for tgt in _DOMAIN_NODES
    },
    RelationshipType.ASSOCIATED_WITH: {
        (NodeType.PERSON, NodeType.BUSINESS),
        (NodeType.PERSON, NodeType.COUNTERPARTY),
        (NodeType.COUNTERPARTY, NodeType.COUNTERPARTY),
        (NodeType.PERSON, NodeType.PERSON),
        (NodeType.BUSINESS, NodeType.COUNTERPARTY),
        (NodeType.COUNTERPARTY, NodeType.BUSINESS),
        (NodeType.TRANSACTION, NodeType.TRANSACTION),
        (NodeType.ORDER, NodeType.INVOICE),
    },
    RelationshipType.BELONGS_TO: {
        (src, tgt)
        for src in _DOMAIN_NODES
        for tgt in {NodeType.BUSINESS, NodeType.GRAPH_VERSION, NodeType.BANK_ACCOUNT}
    },
    RelationshipType.REFERENCES: {
        (NodeType.DOCUMENT, NodeType.INVOICE),
        (NodeType.DOCUMENT, NodeType.ORDER),
        (NodeType.DOCUMENT, NodeType.TRANSACTION),
        (NodeType.DOCUMENT, NodeType.RECEIPT),
        (NodeType.INVOICE, NodeType.ORDER),
        (NodeType.RECEIPT, NodeType.INVOICE),
        (NodeType.TRANSACTION, NodeType.INVOICE),
        (NodeType.TRANSACTION, NodeType.ORDER),
        (NodeType.TRANSACTION, NodeType.ASSET),
    },
    RelationshipType.DERIVED_FROM: {
        (NodeType.TRANSACTION, NodeType.DOCUMENT),
        (NodeType.INVOICE, NodeType.DOCUMENT),
        (NodeType.ORDER, NodeType.DOCUMENT),
        (NodeType.RECEIPT, NodeType.DOCUMENT),
        (NodeType.COUNTERPARTY, NodeType.DOCUMENT),
        (NodeType.PERSON, NodeType.DOCUMENT),
        (NodeType.DOCUMENT, NodeType.EVIDENCE_SOURCE),
        (NodeType.TRANSACTION, NodeType.EVIDENCE_SOURCE),
        (NodeType.INVOICE, NodeType.EVIDENCE_SOURCE),
        (NodeType.GRAPH_VERSION, NodeType.GRAPH_VERSION),
    },
    RelationshipType.SUPPLIED_BY: {
        (NodeType.ASSET, NodeType.COUNTERPARTY),
        (NodeType.INVOICE, NodeType.COUNTERPARTY),
        (NodeType.BUSINESS, NodeType.COUNTERPARTY),
    },
    RelationshipType.PURCHASED_BY: {
        (NodeType.ASSET, NodeType.BUSINESS),
        (NodeType.INVOICE, NodeType.BUSINESS),
    },
}


def validate_node_type(raw_type: str) -> NodeType:
    """Validate and return a NodeType enum."""
    try:
        return NodeType(raw_type)
    except ValueError as exc:
        allowed = [n.value for n in NodeType]
        raise GraphSchemaViolationError(
            f"Unsupported node_type '{raw_type}'. Allowed: {allowed}"
        ) from exc


def validate_relationship(
    raw_rel_type: str,
    source_type: NodeType,
    target_type: NodeType,
) -> RelationshipType:
    """Validate relationship type and (source, target) node compatibility."""
    try:
        rel_type = RelationshipType(raw_rel_type)
    except ValueError as exc:
        allowed = [r.value for r in RelationshipType]
        raise GraphSchemaViolationError(
            f"Unsupported relationship_type '{raw_rel_type}'. Allowed: {allowed}"
        ) from exc

    allowed_pairs = ALLOWED_RELATIONSHIPS.get(rel_type, set())
    if (source_type, target_type) not in allowed_pairs:
        raise GraphSchemaViolationError(
            f"Relationship '{rel_type.value}' is not permitted from '{source_type.value}' to '{target_type.value}'."
        )
    return rel_type
