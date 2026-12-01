"""FastAPI application entrypoint for Nidhara Evidence Backend."""

from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.graph.client import Neo4jClient

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and tear down Neo4j driver and constraints."""
    neo4j_client = Neo4jClient()
    app.state.neo4j_client = neo4j_client
    try:
        neo4j_client.verify_connectivity()
        neo4j_client.ensure_constraints()
    except Exception as exc:
        logger.warning("neo4j_startup_check_deferred", error=str(exc))
    yield
    neo4j_client.close()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Nidhara Evidence Agent Backend — Business Transaction Evidence Graph",
    lifespan=lifespan,
)
app.include_router(api_v1_router)
