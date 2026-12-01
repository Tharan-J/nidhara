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
        self._driver: Driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )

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
        """Create Neo4j Community Edition compatible indexes and constraints."""
        with self._driver.session(database=self._database) as session:
            session.run(
                "CREATE INDEX evidence_node_lookup IF NOT EXISTS "
                "FOR (n:EvidenceNode) ON (n.business_id, n.graph_version, n.node_id)"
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
