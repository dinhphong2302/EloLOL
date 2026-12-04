"""
admin.py

Optional Admin / Utility Routes:
  - POST /api/v1/admin/resolve-identity/{puuid}
  - POST /api/v1/admin/rebuild-cache
"""

from __future__ import annotations

import sys
from typing import Any, Dict, Optional

from fastapi import APIRouter, Header, HTTPException, Query

from app.config import ADMIN_API_KEY, BACKEND_DIR
from app.db import get_cache_readonly_conn
from app.services.model_service import model_service
from app.services.riot_bridge import riot_bridge

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

router = APIRouter(prefix="/admin", tags=["Admin"])


def _verify_admin_key(x_admin_key: Optional[str]) -> None:
    if ADMIN_API_KEY and x_admin_key != ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid or missing X-Admin-Key header.")


@router.post("/resolve-identity/{puuid}")
def resolve_player_identity(
    puuid: str,
    force_refresh: bool = Query(default=False),
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
) -> Dict[str, Any]:
    _verify_admin_key(x_admin_key)

    with get_cache_readonly_conn() as conn:
        row = conn.execute(
            "SELECT region FROM player_profiles_agg WHERE puuid = ?",
            (puuid,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Player '{puuid}' not found in DB.")
        region = str(row["region"])

    try:
        result = riot_bridge.resolve_identity(
            puuid=puuid,
            region=region,
            force_refresh=force_refresh,
        )
        return {"status": "ok", "identity": result}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/rebuild-cache")
def rebuild_cache(
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
) -> Dict[str, Any]:
    _verify_admin_key(x_admin_key)

    from scripts.build_materialized_db import build_materialized_db

    summary = build_materialized_db()
    loaded_count = model_service.load()
    return {
        "status": "ok",
        "etl_summary": summary,
        "snapshots_reloaded": loaded_count,
    }
