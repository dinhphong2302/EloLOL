"""
scoring.py

VIP Match Score (0-100), MVP/ACE assignment, Auto-generated Playstyle Tags,
SIDO tier grading, and DDragon champion asset name normalization.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import numpy as np

# DDragon exception mapping for champion_name values found in Riot Match-v5
DDRAGON_CHAMPION_EXCEPTIONS: Dict[str, str] = {
    "fiddlesticks": "Fiddlesticks",
    "wukong": "MonkeyKing",
    "monkeyking": "MonkeyKing",
    "chogath": "Chogath",
    "drmundo": "DrMundo",
    "jarvaniv": "JarvanIV",
    "kaisa": "Kaisa",
    "khazix": "Khazix",
    "kogmaw": "KogMaw",
    "ksante": "KSante",
    "leblanc": "Leblanc",
    "leesin": "LeeSin",
    "masteryi": "MasterYi",
    "missfortune": "MissFortune",
    "nunu": "Nunu",
    "nunuwillump": "Nunu",
    "reksai": "RekSai",
    "renata": "Renata",
    "renataglasc": "Renata",
    "tahmkench": "TahmKench",
    "twistedfate": "TwistedFate",
    "velkoz": "Velkoz",
    "xinzhao": "XinZhao",
    "aurelionsol": "AurelionSol",
    "belveth": "Belveth",
}


def normalize_ddragon_champion_key(champion_name: str) -> str:
    """
    Normalize a Riot match-v5 championName to a valid Data Dragon asset key
    (e.g., 'FiddleSticks' -> 'Fiddlesticks', 'Wukong' -> 'MonkeyKing').
    """
    cleaned = re.sub(r"[^a-zA-Z0-9]", "", (champion_name or "").strip())
    if not cleaned:
        return "Unknown"
    low = cleaned.lower()
    if low in DDRAGON_CHAMPION_EXCEPTIONS:
        return DDRAGON_CHAMPION_EXCEPTIONS[low]
    return cleaned


def compute_vip_score(
    sido_score: float,
    skill_vector: List[float],
    role_weights: Optional[List[float]],
    win: int,
) -> float:
    """
    Compute OP.GG VIP Match Score in [0, 100]:
        VIP_Score = clip(50 + 18 * sido_score + 12 * S_bar_role_weighted + 5 * I[win], 0, 100)
    """
    s_arr = np.asarray(skill_vector, dtype=np.float64)
    if role_weights is not None:
        w = np.asarray(role_weights, dtype=np.float64)
        w_sum = float(np.sum(w))
        if w_sum > 1e-9:
            w = w / w_sum
            s_weighted = float(np.dot(s_arr, w))
        else:
            s_weighted = float(np.mean(s_arr))
    else:
        s_weighted = float(np.mean(s_arr))

    raw = 50.0 + 18.0 * float(sido_score) + 12.0 * s_weighted + 5.0 * (1.0 if int(win) == 1 else 0.0)
    return float(np.clip(raw, 0.0, 100.0))


def grade_sido(sido_score: float) -> str:
    """Map standardized SIDO score to an esports tier grade."""
    if sido_score >= 1.25:
        return "S+"
    if sido_score >= 0.65:
        return "S"
    if sido_score >= 0.15:
        return "A"
    if sido_score >= -0.35:
        return "B"
    return "C"


def compute_match_tags(
    z_v_pre_obj: float,
    z_t_roam: float,
    z_e_engage: float,
    z_r_deficit: float,
    team_position: str,
    role_status: Optional[str],
    win: int,
    sido_score: float,
    team_pre_game_win_prob: Optional[float] = None,
) -> List[str]:
    """
    Generate per-match VIP behavioral tags from SPEC.md Section 5.4.
    """
    tags: List[str] = []
    if z_v_pre_obj >= 1.5:
        tags.append("Pre-Obj Vision God")
    if team_position in ("MIDDLE", "JUNGLE") and z_t_roam >= 1.5:
        tags.append("Tempo Catalyst")
    if z_e_engage >= 1.5:
        tags.append("Sacrifice Initiator")
    if z_r_deficit >= 1.5:
        tags.append("Unbreakable Mental")
    if int(win) == 1 and role_status == "AUTOFILL" and sido_score > 0.5:
        tags.append("Autofill Survivor")
    if int(win) == 1 and team_pre_game_win_prob is not None and team_pre_game_win_prob < 0.42:
        tags.append("Giant Slayer")
    return tags


def compute_player_profile_tags(
    avg_z_v_pre_obj: float,
    avg_z_t_roam: float,
    avg_z_e_engage: float,
    avg_z_r_deficit: float,
    current_main_role: str,
    autofill_games: int,
    autofill_wins: int,
    avg_sido_score: float,
    sido_percentile: float,
) -> List[str]:
    """
    Generate aggregate profile tags for Leaderboard & Summoner Profile.
    """
    tags: List[str] = []
    if sido_percentile >= 90.0:
        tags.append("Challenger SIDO Elite")
    if avg_z_v_pre_obj >= 0.65:
        tags.append("Pre-Obj Vision God")
    if current_main_role in ("MIDDLE", "JUNGLE") and avg_z_t_roam >= 0.65:
        tags.append("Tempo Catalyst")
    if avg_z_e_engage >= 0.65:
        tags.append("Sacrifice Initiator")
    if avg_z_r_deficit >= 0.65:
        tags.append("Unbreakable Mental")
    if autofill_games >= 3 and (autofill_wins / max(autofill_games, 1)) >= 0.55:
        tags.append("Autofill Survivor")
    if not tags and avg_sido_score >= 0.25:
        tags.append("Consistent Macro")
    return tags


def format_player_alias(
    puuid: str,
    region: str,
    game_name: Optional[str] = None,
    tag_line: Optional[str] = None,
) -> str:
    """
    Return 'gameName#tagLine' when resolved, otherwise friendly offline alias
    like 'VN2 Challenger #a8f2'.
    """
    if game_name and tag_line:
        return f"{game_name}#{tag_line}"
    if game_name:
        return game_name
    short_id = (puuid or "0000")[:4].lower()
    return f"{(region or 'vn2').upper()} Challenger #{short_id}"
