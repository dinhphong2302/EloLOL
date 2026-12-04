"""Schemas for Champion & 8-Archetype Meta Tier List."""

from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel


class ChampionMetaItem(BaseModel):
    champion_name: str
    ddragon_key: str
    team_position: str
    archetype: str
    games: int
    wins: int
    winrate: float
    pick_rate: float
    avg_kda: float
    avg_dpm: float
    avg_gpm: float
    avg_sido_score: float
    sido_grade: str
    avg_vip_score: float
    autofill_games: int
    autofill_winrate: Optional[float] = None
    autofill_avg_sido: Optional[float] = None
    tier: str


class ArchetypeDnaItem(BaseModel):
    archetype: str
    native_role: str
    games: int
    winrate: float
    avg_sido_score: float
    avg_s1: float
    avg_s2: float
    avg_s3: float
    avg_s4: float
    avg_s5: float


class ChampionsResponse(BaseModel):
    region: str
    role: Optional[str] = None
    archetype: Optional[str] = None
    autofill_only: bool
    min_games: int
    total_champions: int
    champions: List[ChampionMetaItem]
    archetype_dna: List[ArchetypeDnaItem]
