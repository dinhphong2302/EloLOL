"""
config.py

Centralized configuration for the OP.GG VIP FastAPI backend.
Reads environment variables from `EloLOL/.env` (never exposed to frontend).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# Directory structure:
#   EloLOL/
#     ├── lol_challenger_elo.db
#     ├── opgg_vip_cache.db
#     ├── autofill_cosine_model.py
#     ├── archetypes.py
#     └── backend/app/config.py
APP_DIR: Path = Path(__file__).resolve().parent
BACKEND_DIR: Path = APP_DIR.parent
PROJECT_ROOT: Path = BACKEND_DIR.parent

# Load .env from project root if present
load_dotenv(PROJECT_ROOT / ".env")

RAW_DB_PATH: Path = Path(
    os.getenv("RAW_DB_PATH", str(PROJECT_ROOT / "lol_challenger_elo.db"))
)
CACHE_DB_PATH: Path = Path(
    os.getenv("CACHE_DB_PATH", str(PROJECT_ROOT / "opgg_vip_cache.db"))
)

RIOT_API_KEY: str = os.getenv("RIOT_API_KEY", "").strip()
ADMIN_API_KEY: str = os.getenv("ADMIN_API_KEY", "").strip()

MIN_PAST_GAMES: int = int(os.getenv("MIN_PAST_GAMES", "5"))
DDRAGON_FALLBACK_VERSION: str = os.getenv("DDRAGON_VERSION", "16.23.1")
IDENTITY_TTL_SECONDS: int = int(os.getenv("IDENTITY_TTL_SECONDS", str(7 * 24 * 3600)))

CORS_ORIGINS: List[str] = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

VALID_REGIONS = ("pooled", "vn2", "na1")
VALID_GRANULARITIES = ("8x5", "5x5")
