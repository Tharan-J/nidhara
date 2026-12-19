import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.api.admin_routes import admin_router, auth_router
from app.core.config import settings
from app.db.seed import seed_schemes_if_empty
from app.db.seed_lakshmi_demo import seed_lakshmi_demo_business
from app.db.session import SessionLocal
from app.agents.graph import setup_checkpointer

logging.basicConfig(level=settings.LOG_LEVEL)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path(settings.MEDIA_DIR).mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        seed_schemes_if_empty(db)
        seed_lakshmi_demo_business(db)
    finally:
        db.close()

    try:
        setup_checkpointer()
        logger.info("LangGraph PostgresSaver checkpointer initialized.")
    except Exception as exc:
        logger.warning("Checkpointer setup skipped/failed: %s", exc)

    yield


import os

_extra_origins = [
    o.strip()
    for o in os.getenv("CORS_ALLOW_ORIGINS", "").split(",")
    if o.strip()
]

app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        *_extra_origins,
    ],
    allow_origin_regex=r"^https://([a-zA-Z0-9-]+\.)?(vercel\.app|onrender\.com)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/media", StaticFiles(directory=settings.MEDIA_DIR), name="media")
app.include_router(router)
app.include_router(auth_router)
app.include_router(admin_router)


@app.get("/health")
def health():
    return {"status": "ok"}
