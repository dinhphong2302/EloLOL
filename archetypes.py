"""
archetypes.py

Maps (team_position, champion_name) into 8 high-elo gameplay archetypes
(Sub-Role Mapping) for the 8x5 Autofill Cosine Similarity model.
"""

from __future__ import annotations

import re
from typing import Dict, List, Set

ROLES: List[str] = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]

ARCHETYPES: List[str] = [
    "TOP_FIGHTER",
    "TOP_TANK",
    "JUNGLE_CONTROL",
    "JUNGLE_CARRY",
    "MID_ROAM",
    "MID_CARRY",
    "BOTTOM",
    "UTILITY",
]

ARCHETYPE_TO_ROLE: Dict[str, str] = {
    "TOP_FIGHTER": "TOP",
    "TOP_TANK": "TOP",
    "JUNGLE_CONTROL": "JUNGLE",
    "JUNGLE_CARRY": "JUNGLE",
    "MID_ROAM": "MIDDLE",
    "MID_CARRY": "MIDDLE",
    "BOTTOM": "BOTTOM",
    "UTILITY": "UTILITY",
}


def _norm(name: str) -> str:
    """Normalize champion names (handles both 'K\\'Sante' and 'KSante')."""
    return re.sub(r"[^a-z0-9]", "", (name or "").strip().lower())


# 1) TOP_TANK: Tank / Frontline / Teamfight Engage
TOP_TANKS: Set[str] = {
    _norm(c)
    for c in [
        "Ornn", "KSante", "K'Sante", "Malphite", "Sion", "Maokai", "Shen",
        "Zac", "Chogath", "Cho'Gath", "DrMundo", "Dr. Mundo", "Poppy",
        "TahmKench", "Tahm Kench", "Gragas", "Sejuani", "Skarner", "Galio",
        "Nautilus", "Alistar", "Leona", "Braum", "Rell", "Rammus", "Amumu",
        "Udyr", "Volibear", "Nasus", "Singed",
    ]
}

# 2) TOP_FIGHTER: Bruiser / Skirmisher / Split-Pusher
TOP_FIGHTERS: Set[str] = {
    _norm(c)
    for c in [
        "Fiora", "Camille", "Jax", "Aatrox", "Ambessa", "Irelia", "Riven",
        "Gwen", "Renekton", "Darius", "Gnar", "Jayce", "Rumble", "Kennen",
        "Mordekaiser", "Sett", "Gangplank", "Olaf", "Tryndamere", "Yone",
        "Yasuo", "Kayle", "Urgot", "Yorick", "Kled", "Illaoi", "Pantheon",
        "Trundle", "Akali", "Aurora", "Vayne", "Quinn", "Teemo", "Vladimir",
        "MonkeyKing", "Wukong", "Warwick", "Briar", "Garen", "Sylas", "LeeSin",
        "Viego", "Smolder", "Varus", "Kalista", "Kassadin", "Cassiopeia",
    ]
}

# 3) JUNGLE_CONTROL: Utility / Engage / Tank / Tempo Control
JUNGLE_CONTROLS: Set[str] = {
    _norm(c)
    for c in [
        "JarvanIV", "Jarvan IV", "Sejuani", "Maokai", "Vi", "Skarner",
        "LeeSin", "Lee Sin", "XinZhao", "Xin Zhao", "Poppy", "Zac", "Amumu",
        "Ivern", "Nunu", "Rammus", "RekSai", "Rek'Sai", "Trundle", "Udyr",
        "Volibear", "Gragas", "MonkeyKing", "Wukong", "Pantheon", "Shen",
        "Rell", "Nautilus", "Ornn", "Nocturne", "Hecarim", "Warwick", "Jax",
        "DrMundo", "Dr. Mundo", "Chogath", "Cho'Gath", "Sion", "Camille",
    ]
}

# 4) JUNGLE_CARRY: Farming Carry / Assassin / AP-AD Hypercarry
JUNGLE_CARRIES: Set[str] = {
    _norm(c)
    for c in [
        "Ekko", "Nidalee", "Graves", "Viego", "Kindred", "Khazix", "Kha'Zix",
        "Karthus", "Belveth", "Bel'Veth", "Lillia", "Taliyah", "Elise",
        "Evelynn", "Kayn", "MasterYi", "Master Yi", "Rengar", "Shaco",
        "Shyvana", "Talon", "Zed", "Diana", "Brand", "Zyra", "Sylas", "Gwen",
        "Briar", "Naafiri", "Qiyana", "Twitch", "Morgana", "Rumble",
        "Fiddlesticks", "Ambessa", "Aatrox", "Darius", "Garen", "Mordekaiser",
        "Teemo", "Yorick", "Jayce", "Gnar",
    ]
}

# 5) MID_ROAM: Roaming / Tempo / Map-Control Midlaners
MID_ROAMERS: Set[str] = {
    _norm(c)
    for c in [
        "Taliyah", "Galio", "TwistedFate", "Twisted Fate", "Ahri",
        "AurelionSol", "Aurelion Sol", "Sylas", "Lissandra", "Ryze",
        "Leblanc", "LeBlanc", "Pantheon", "Pyke", "Qiyana", "Talon", "Ekko",
        "Fizz", "Katarina", "Naafiri", "Kassadin", "Annie", "Neeko", "Karma",
        "Seraphine", "Zilean", "Rumble", "Akshan", "Aurora", "Vex", "Nunu",
        "Zac", "Nocturne", "Malphite", "Gragas", "Renekton", "Kled",
    ]
}

# 6) MID_CARRY: Control Mage / Lane Carry / Duelist Assassin
MID_CARRIES: Set[str] = {
    _norm(c)
    for c in [
        "Syndra", "Orianna", "Viktor", "Azir", "Akali", "Zed", "Yasuo",
        "Yone", "Lux", "Xerath", "Velkoz", "Vel'Koz", "Zoe", "Veigar",
        "Cassiopeia", "Corki", "Jayce", "Tristana", "Smolder", "Lucian",
        "Vladimir", "Malzahar", "Anivia", "Brand", "Ziggs", "Swain", "Hwei",
        "Mel", "Gangplank", "Irelia", "Kayle", "Ezreal", "Varus", "Kaisa",
        "Kai'Sa", "Jhin", "Caitlyn", "Aatrox", "Ambessa", "Gwen", "Diana",
    ]
}


def get_archetype(team_position: str, champion_name: str) -> str:
    """
    Map (team_position, champion_name) to one of the 8 high-elo archetypes.
    Includes clean fallbacks for unlisted champions:
      - TOP     -> TOP_FIGHTER
      - JUNGLE  -> JUNGLE_CONTROL
      - MIDDLE  -> MID_CARRY
      - BOTTOM  -> BOTTOM
      - UTILITY -> UTILITY
    """
    pos = (team_position or "").strip().upper()
    champ = _norm(champion_name)

    if pos == "TOP":
        if champ in TOP_TANKS:
            return "TOP_TANK"
        if champ in TOP_FIGHTERS:
            return "TOP_FIGHTER"
        return "TOP_FIGHTER"

    if pos == "JUNGLE":
        if champ in JUNGLE_CARRIES:
            return "JUNGLE_CARRY"
        if champ in JUNGLE_CONTROLS:
            return "JUNGLE_CONTROL"
        return "JUNGLE_CONTROL"

    if pos == "MIDDLE":
        if champ in MID_ROAMERS:
            return "MID_ROAM"
        if champ in MID_CARRIES:
            return "MID_CARRY"
        return "MID_CARRY"

    if pos == "BOTTOM":
        return "BOTTOM"

    if pos == "UTILITY":
        return "UTILITY"

    # Defensive fallback for malformed positions
    return "MID_CARRY"
