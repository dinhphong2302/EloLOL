"""
assets.py

Serves locally bundled official Riot League of Legends ranked emblem assets
(full PNG crests & crisp SVG mini-crests) with long-lived HTTP caching and 100%
offline reliability.

Routes:
  - GET /api/v1/assets/ranks/mini/{tier}
  - GET /api/v1/assets/ranks/{tier}
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.services.rank_service import (
    RANKS_MINI_STATIC_DIR,
    RANKS_STATIC_DIR,
    VALID_TIERS,
)

router = APIRouter(tags=["Assets"])

_VALID_TIERS_LOWER = {t.lower() for t in VALID_TIERS}
_CACHE_HEADERS = {"Cache-Control": "public, max-age=86400"}


@router.get("/assets/ranks/mini/{tier}")
def get_rank_mini_emblem(tier: str) -> FileResponse:
    key = tier.strip().lower().removesuffix(".svg")
    if key not in _VALID_TIERS_LOWER:
        raise HTTPException(status_code=404, detail=f"Unknown LoL rank tier '{tier}'.")
    path = RANKS_MINI_STATIC_DIR / f"{key}.svg"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Mini emblem asset missing for '{key}'.")
    return FileResponse(path, media_type="image/svg+xml", headers=_CACHE_HEADERS)


@router.get("/assets/ranks/{tier}")
def get_rank_emblem(tier: str) -> FileResponse:
    key = tier.strip().lower().removesuffix(".png")
    if key not in _VALID_TIERS_LOWER:
        raise HTTPException(status_code=404, detail=f"Unknown LoL rank tier '{tier}'.")
    path = RANKS_STATIC_DIR / f"{key}.png"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Rank emblem asset missing for '{key}'.")
    return FileResponse(path, media_type="image/png", headers=_CACHE_HEADERS)
