"""FastAPI application entrypoint for Nidhara Evidence Backend."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.auth import verify_session_token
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
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def inject_auth_context(request: Request, call_next):
    request.state.auth_context = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        ctx = verify_session_token(token)
        if ctx is not None:
            request.state.auth_context = ctx
    return await call_next(request)


app.include_router(api_v1_router)
