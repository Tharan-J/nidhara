"""Neo4j Community Edition driver wrapper."""

from neo4j import Driver, GraphDatabase

from app.core.config import get_settings
from app.core.logging import get_logger
from app.graph.schema import NodeType

logger = get_logger(__name__)


class Neo4jClient:
    """Manages Neo4j driver lifecycle and schema constraints."""

    def __init__(self) -> None:
        settings = get_settings()
        self._database = settings.neo4j_database
        self._query_timeout_seconds = settings.neo4j_query_timeout_seconds
        self._driver: Driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            connection_timeout=settings.neo4j_query_timeout_seconds,
        )

    @property
    def query_timeout_seconds(self) -> float:
        return self._query_timeout_seconds

    @property
    def driver(self) -> Driver:
        return self._driver

    @property
    def database(self) -> str:
        return self._database

    def verify_connectivity(self) -> bool:
        """Verify connectivity to Neo4j."""
        self._driver.verify_connectivity()
        return True

    def ensure_constraints(self) -> None:
        """Create Neo4j Community Edition compatible version-scoped constraints and indexes."""
        legacy_single_prop_labels = {
            "Business",
            "Claim",
            "Counterparty",
            "Document",
            "EvidenceSource",
            "GraphVersion",
            "Invoice",
            "Order",
            "Transaction",
        }
        with self._driver.session(database=self._database) as session:
            existing_constraints = list(session.run("SHOW CONSTRAINTS"))
            for row in existing_constraints:
                labels = set(row.get("labelsOrTypes") or [])
                props = list(row.get("properties") or [])
                c_type = row.get("type")
                c_name = row.get("name")
                # Drop legacy global single-property uniqueness constraints that block multi-version isolation
                if (
                    c_type == "UNIQUENESS"
                    and len(props) == 1
                    and labels.intersection(legacy_single_prop_labels)
                    and c_name
                ):
                    session.run(f"DROP CONSTRAINT `{c_name}` IF EXISTS")
                    logger.info("neo4j_legacy_global_constraint_dropped", name=c_name, labels=list(labels), props=props)

            # Drop standalone lookup index if present so composite uniqueness constraint can own it
            session.run("DROP INDEX evidence_node_lookup IF EXISTS")
            session.run(
                "CREATE CONSTRAINT evidence_node_unique IF NOT EXISTS "
                "FOR (n:EvidenceNode) REQUIRE (n.business_id, n.graph_version, n.node_id) IS UNIQUE"
            )
            session.run(
                "CREATE CONSTRAINT document_version_unique IF NOT EXISTS "
                "FOR (n:Document) REQUIRE (n.business_id, n.graph_version, n.document_id) IS UNIQUE"
            )
            session.run(
                "CREATE CONSTRAINT record_version_unique IF NOT EXISTS "
                "FOR (n:EvidenceNode) REQUIRE (n.business_id, n.graph_version, n.record_id) IS UNIQUE"
            )
            for node_type in NodeType:
                session.run(
                    f"CREATE INDEX idx_{node_type.value.lower()}_biz IF NOT EXISTS "
                    f"FOR (n:{node_type.value}) ON (n.business_id, n.graph_version)"
                )
        logger.info("neo4j_constraints_ensured")

    def close(self) -> None:
        """Close the Neo4j driver."""
        self._driver.close()
