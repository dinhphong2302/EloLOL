"""
main.py

FastAPI entrypoint for OP.GG VIP (High-Elo Autofill & SIDO Analytics Platform).
Runs with Uvicorn:
    uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import CACHE_DB_PATH, CORS_ORIGINS, RAW_DB_PATH
from app.routers import admin, assets, champions, live_game, matches, model_lab, overview, players, simulator
from app.services.model_service import model_service

logger = logging.getLogger("opgg_vip_api")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Load pre-computed model snapshots into RAM on startup."""
    if CACHE_DB_PATH.exists():
        count = model_service.load()
        logger.info("Loaded %d model snapshots from %s", count, CACHE_DB_PATH)
    else:
        logger.warning(
            "Cache DB not found at %s. Run `python backend/scripts/build_materialized_db.py`.",
            CACHE_DB_PATH,
        )
    yield


app = FastAPI(
    title="OP.GG VIP — High-Elo Autofill & SIDO Analytics API",
    description=(
        "FastAPI backend serving 8x5 Archetype Cosine Similarity Autofill Logit models, "
        "Challenger SIDO Timeline analytics, Live Lobby Win-Prob & 5! Role-Swap Optimizer, "
        "and Cross-Region (VN2 vs NA1) Model Lab."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(overview.router, prefix=API_PREFIX)
app.include_router(players.router, prefix=API_PREFIX)
app.include_router(matches.router, prefix=API_PREFIX)
app.include_router(simulator.router, prefix=API_PREFIX)
app.include_router(champions.router, prefix=API_PREFIX)
app.include_router(model_lab.router, prefix=API_PREFIX)
app.include_router(live_game.router, prefix=API_PREFIX)
app.include_router(admin.router, prefix=API_PREFIX)
app.include_router(assets.router, prefix=API_PREFIX)


@app.get("/api/v1/health", tags=["Health"])
def health_check() -> Dict[str, Any]:
    return {
        "status": "ok",
        "raw_db_exists": RAW_DB_PATH.exists(),
        "cache_db_exists": CACHE_DB_PATH.exists(),
        "model_snapshots_loaded": model_service.is_loaded,
    }
