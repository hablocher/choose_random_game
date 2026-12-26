# -*- coding: utf-8 -*-
"""
Hall of Metacritic module for Canino Gaming.
Curates Top 10 Metacritic games per year (2015-2024) and cross-references them
with the user's active library (always prioritizing Playnite entries).
"""
import html
import logging
import random
import re
import sqlite3
from contextlib import closing
from typing import Dict, List, Optional, Tuple
import requests

from aesgard.goty import isGotyInstalledInLibrary, buildLibraryMatchIndex, matchGameInIndex

logger = logging.getLogger(__name__)


def fetchMetacriticTop10FromWeb(year: int, timeout: float = 8.0) -> List[Dict]:
    """
    Fetches the Top 10 games for a given year directly from Metacritic's browse page.
    Returns an empty list cleanly if unreachable or if the page format changes.
    """
    url = f"https://www.metacritic.com/browse/game/all/all/{int(year)}/metascore/?page=1"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
        )
    }
    try:
        logger.info(f"[METACRITIC] Fetching Top 10 for year={year} from {url}")
        resp = requests.get(url, headers=headers, timeout=timeout)
        if resp.status_code != 200 or not resp.text:
            logger.warning(f"[METACRITIC] HTTP {resp.status_code} for year={year}.")
            return []
        matches = re.findall(
            r'data-title="([^"]+)".*?c-siteReviewScore[^>]*>\s*<span>(\d{1,3})</span>',
            resp.text,
            re.S,
        )
        results = []
        seen = set()
        for raw_title, raw_score in matches:
            title = html.unescape(raw_title).strip()
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())
            results.append({
                "year": int(year),
                "rank": len(results) + 1,
                "title": title,
                "score": max(0, min(100, int(raw_score))),
                "developer": "Metacritic",
                "genre": "",
                "platform": "Multiplataforma",
            })
            if len(results) >= 10:
                break
        return results
    except Exception as exc:
        logger.warning(f"Error fetching Metacritic Top 10 for {year}: {exc}")
        return []

# Curated Top 10 Metacritic games by year (year, rank, title, score, developer, genre, platform)
METACRITIC_TOP10_CATALOG = [
    # 2024
    (2024, 1, "Astro Bot", 94, "Team Asobi", "Plataforma 3D", "PS5"),
    (2024, 2, "Elden Ring: Shadow of the Erdtree", 94, "FromSoftware", "Action RPG", "PC / Consoles"),
    (2024, 3, "Metaphor: ReFantazio", 94, "Studio Zero / Atlus", "JRPG", "PC / Consoles"),
    (2024, 4, "Final Fantasy VII Rebirth", 92, "Square Enix", "Action RPG", "PS5 / PC"),
    (2024, 5, "UFO 50", 91, "Mossmouth", "Coletânea / Indie", "PC"),
    (2024, 6, "Animal Well", 91, "Shared Memory", "Metroidvania", "PC / Switch / PS5"),
    (2024, 7, "Balatro", 90, "LocalThunk", "Roguelike Deckbuilder", "PC / Consoles"),
    (2024, 8, "Tekken 8", 90, "Bandai Namco", "Luta", "PC / Consoles"),
    (2024, 9, "The Last of Us Part II Remastered", 90, "Naughty Dog", "Ação / Aventura", "PS5 / PC"),
    (2024, 10, "Satisfactory", 90, "Coffee Stain Studios", "Automação / Sim", "PC"),

    # 2023
    (2023, 1, "Baldur's Gate 3", 96, "Larian Studios", "CRPG", "PC / PS5 / Xbox"),
    (2023, 2, "The Legend of Zelda: Tears of the Kingdom", 96, "Nintendo EPD", "Ação / Aventura", "Switch"),
    (2023, 3, "Metroid Prime Remastered", 94, "Retro Studios", "FPS / Aventura", "Switch"),
    (2023, 4, "Resident Evil 4", 93, "Capcom", "Survival Horror", "PC / Consoles"),
    (2023, 5, "Super Mario Bros. Wonder", 92, "Nintendo EPD", "Plataforma 2D", "Switch"),
    (2023, 6, "Street Fighter 6", 92, "Capcom", "Luta", "PC / Consoles"),
    (2023, 7, "Against the Storm", 91, "Eremite Games", "City Builder", "PC"),
    (2023, 8, "Marvel's Spider-Man 2", 90, "Insomniac Games", "Ação / Aventura", "PS5 / PC"),
    (2023, 9, "Alan Wake 2", 89, "Remedy Entertainment", "Survival Horror", "PC / Consoles"),
    (2023, 10, "Cyberpunk 2077: Phantom Liberty", 89, "CD Projekt Red", "Action RPG", "PC / Consoles"),

    # 2022
    (2022, 1, "Elden Ring", 96, "FromSoftware", "Action RPG", "PC / Consoles"),
    (2022, 2, "Portal Companion Collection", 95, "Valve", "Puzzle", "Switch / PC"),
    (2022, 3, "God of War Ragnarök", 94, "Santa Monica Studio", "Ação / Aventura", "PS5 / PC"),
    (2022, 4, "The Stanley Parable: Ultra Deluxe", 90, "Crows Crows Crows", "Narrativa", "PC / Consoles"),
    (2022, 5, "Chained Echoes", 90, "Matthias Linda", "JRPG", "PC / Consoles"),
    (2022, 6, "Neon White", 90, "Angel Matrix", "FPS / Speedrun", "PC / Consoles"),
    (2022, 7, "Xenoblade Chronicles 3", 89, "Monolith Soft", "JRPG", "Switch"),
    (2022, 8, "Immortality", 88, "Half Mermaid", "Mistério / FMV", "PC / Consoles"),
    (2022, 9, "Horizon Forbidden West", 88, "Guerrilla Games", "Action RPG", "PS5 / PC"),
    (2022, 10, "Tunic", 88, "Isometricorp", "Ação / Aventura", "PC / Consoles"),

    # 2021
    (2021, 1, "Disco Elysium: The Final Cut", 97, "ZA/UM", "RPG", "PC / Consoles"),
    (2021, 2, "The House in Fata Morgana", 96, "Novectacle", "Visual Novel", "PC / Switch"),
    (2021, 3, "Forza Horizon 5", 92, "Playground Games", "Corrida", "PC / Xbox"),
    (2021, 4, "Psychonauts 2", 89, "Double Fine", "Plataforma 3D", "PC / Consoles"),
    (2021, 5, "It Takes Two", 88, "Hazelight Studios", "Co-op / Plataforma", "PC / Consoles"),
    (2021, 6, "Metroid Dread", 88, "MercurySteam", "Metroidvania", "Switch"),
    (2021, 7, "Ratchet & Clank: Rift Apart", 88, "Insomniac Games", "Ação / Plataforma", "PS5 / PC"),
    (2021, 8, "Deathloop", 88, "Arkane Lyon", "FPS / Immersive Sim", "PC / Consoles"),
    (2021, 9, "Inscryption", 87, "Daniel Mullins", "Roguelike Deckbuilder", "PC / Consoles"),
    (2021, 10, "Resident Evil Village", 84, "Capcom", "Survival Horror", "PC / Consoles"),

    # 2020
    (2020, 1, "Persona 5 Royal", 95, "Atlus", "JRPG", "PC / Consoles"),
    (2020, 2, "The Last of Us Part II", 93, "Naughty Dog", "Ação / Aventura", "PS4 / PS5"),
    (2020, 3, "Hades", 93, "Supergiant Games", "Roguelike", "PC / Consoles"),
    (2020, 4, "Half-Life: Alyx", 93, "Valve", "FPS / VR", "PC VR"),
    (2020, 5, "Microsoft Flight Simulator", 91, "Asobo Studio", "Simulação", "PC / Xbox"),
    (2020, 6, "Ori and the Will of the Wisps", 90, "Moon Studios", "Metroidvania", "PC / Consoles"),
    (2020, 7, "Crusader Kings III", 91, "Paradox", "Estratégia", "PC / Consoles"),
    (2020, 8, "Spelunky 2", 91, "Mossmouth", "Roguelike / Plataforma", "PC / Consoles"),
    (2020, 9, "Animal Crossing: New Horizons", 90, "Nintendo EPD", "Simulação", "Switch"),
    (2020, 10, "Yakuza: Like a Dragon", 89, "Ryu Ga Gotoku", "JRPG", "PC / Consoles"),

    # 2019
    (2019, 1, "Divinity: Original Sin 2 - Definitive Edition", 93, "Larian Studios", "CRPG", "PC / Consoles"),
    (2019, 2, "Resident Evil 2", 91, "Capcom", "Survival Horror", "PC / Consoles"),
    (2019, 3, "Sekiro: Shadows Die Twice", 90, "FromSoftware", "Ação / Aventura", "PC / Consoles"),
    (2019, 4, "Slay the Spire", 89, "Mega Crit", "Roguelike Deckbuilder", "PC / Consoles"),
    (2019, 5, "Fire Emblem: Three Houses", 89, "Intelligent Systems", "SRPG", "Switch"),
    (2019, 6, "Devil May Cry 5", 88, "Capcom", "Hack and Slash", "PC / Consoles"),
    (2019, 7, "Baba Is You", 87, "Hempuli", "Puzzle", "PC / Switch"),
    (2019, 8, "Disco Elysium", 91, "ZA/UM", "RPG", "PC"),
    (2019, 9, "Monster Hunter World: Iceborne", 89, "Capcom", "Action RPG", "PC / Consoles"),
    (2019, 10, "Control", 85, "Remedy Entertainment", "Ação / Aventura", "PC / Consoles"),

    # 2018
    (2018, 1, "Red Dead Redemption 2", 97, "Rockstar Games", "Mundo Aberto", "PC / Consoles"),
    (2018, 2, "God of War", 94, "Santa Monica Studio", "Ação / Aventura", "PC / PS4"),
    (2018, 3, "Super Smash Bros. Ultimate", 93, "Bandai Namco / Sora", "Luta", "Switch"),
    (2018, 4, "Celeste", 92, "Maddy Makes Games", "Plataforma 2D", "PC / Consoles"),
    (2018, 5, "Forza Horizon 4", 92, "Playground Games", "Corrida", "PC / Xbox"),
    (2018, 6, "Undertale", 92, "Toby Fox", "RPG", "PC / Consoles"),
    (2018, 7, "Monster Hunter: World", 90, "Capcom", "Action RPG", "PC / Consoles"),
    (2018, 8, "Return of the Obra Dinn", 89, "Lucas Pope", "Mistério", "PC / Consoles"),
    (2018, 9, "Dead Cells", 89, "Motion Twin", "Roguelike", "PC / Consoles"),
    (2018, 10, "Into the Breach", 90, "Subset Games", "Estratégia", "PC / Consoles"),

    # 2017
    (2017, 1, "The Legend of Zelda: Breath of the Wild", 97, "Nintendo EPD", "Ação / Aventura", "Switch / Wii U"),
    (2017, 2, "Super Mario Odyssey", 97, "Nintendo EPD", "Plataforma 3D", "Switch"),
    (2017, 3, "Persona 5", 93, "Atlus", "JRPG", "PS4 / PS3"),
    (2017, 4, "Divinity: Original Sin 2", 93, "Larian Studios", "CRPG", "PC / Consoles"),
    (2017, 5, "What Remains of Edith Finch", 92, "Giant Sparrow", "Narrativa", "PC / Consoles"),
    (2017, 6, "NieR: Automata", 90, "PlatinumGames", "Action RPG", "PC / Consoles"),
    (2017, 7, "Hollow Knight", 90, "Team Cherry", "Metroidvania", "PC / Consoles"),
    (2017, 8, "Cuphead", 88, "Studio MDHR", "Run and Gun", "PC / Consoles"),
    (2017, 9, "Horizon Zero Dawn", 89, "Guerrilla Games", "Action RPG", "PC / PS4"),
    (2017, 10, "Prey", 84, "Arkane Studios", "Immersive Sim", "PC / Consoles"),

    # 2016
    (2016, 1, "Uncharted 4: A Thief's End", 93, "Naughty Dog", "Ação / Aventura", "PS4 / PC"),
    (2016, 2, "Inside", 93, "Playdead", "Puzzle / Plataforma", "PC / Consoles"),
    (2016, 3, "Overwatch", 91, "Blizzard Entertainment", "Hero Shooter", "PC / Consoles"),
    (2016, 4, "The Witcher 3: Blood and Wine", 92, "CD Projekt Red", "Action RPG", "PC / Consoles"),
    (2016, 5, "Stardew Valley", 89, "ConcernedApe", "Simulação / RPG", "PC / Consoles"),
    (2016, 6, "Dark Souls III", 89, "FromSoftware", "Action RPG", "PC / Consoles"),
    (2016, 7, "Titanfall 2", 89, "Respawn Entertainment", "FPS", "PC / Consoles"),
    (2016, 8, "Forza Horizon 3", 91, "Playground Games", "Corrida", "PC / Xbox"),
    (2016, 9, "Doom", 85, "id Software", "FPS", "PC / Consoles"),
    (2016, 10, "Dishonored 2", 88, "Arkane Studios", "Immersive Sim", "PC / Consoles"),

    # 2015
    (2015, 1, "Grand Theft Auto V", 96, "Rockstar North", "Mundo Aberto", "PC / Consoles"),
    (2015, 2, "The Witcher 3: Wild Hunt", 93, "CD Projekt Red", "Action RPG", "PC / Consoles"),
    (2015, 3, "Metal Gear Solid V: The Phantom Pain", 93, "Kojima Productions", "Stealth / Ação", "PC / Consoles"),
    (2015, 4, "Bloodborne", 92, "FromSoftware", "Action RPG", "PS4"),
    (2015, 5, "Undertale", 92, "Toby Fox", "RPG", "PC / Consoles"),
    (2015, 6, "Pillars of Eternity", 89, "Obsidian Entertainment", "CRPG", "PC / Consoles"),
    (2015, 7, "Rocket League", 86, "Psyonix", "Esporte / Arcade", "PC / Consoles"),
    (2015, 8, "Ori and the Blind Forest", 88, "Moon Studios", "Metroidvania", "PC / Consoles"),
    (2015, 9, "Cities: Skylines", 85, "Colossal Order", "City Builder", "PC / Consoles"),
    (2015, 10, "Life Is Strange", 85, "Dontnod", "Aventura Narrativa", "PC / Consoles"),
]


def _ensure_table(conn: sqlite3.Connection):
    with closing(conn.cursor()) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS MetacriticTopGames (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER NOT NULL,
                rank INTEGER DEFAULT 0,
                title TEXT NOT NULL,
                score INTEGER DEFAULT 0,
                developer TEXT DEFAULT '',
                genre TEXT DEFAULT '',
                platform TEXT DEFAULT '',
                is_installed INTEGER DEFAULT 0,
                library_entry TEXT DEFAULT '',
                UNIQUE(year, title)
            );
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_mc_year ON MetacriticTopGames(year DESC, rank ASC);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_mc_installed ON MetacriticTopGames(is_installed);")
    conn.commit()


def initMetacriticDatabase(conn: sqlite3.Connection, userGamesList: Optional[List[str]] = None):
    """Seeds MetacriticTopGames table and matches entries against userGamesList (Playnite prioritized)."""
    _ensure_table(conn)
    user_games = list(userGamesList or [])
    idx = buildLibraryMatchIndex(user_games) if user_games else None
    with closing(conn.cursor()) as cur:
        for year, rank, title, score, dev, genre, plat in METACRITIC_TOP10_CATALOG:
            is_inst, found = matchGameInIndex(title, idx) if idx else (False, None)
            cur.execute("""
                INSERT INTO MetacriticTopGames (year, rank, title, score, developer, genre, platform, is_installed, library_entry)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(year, title) DO UPDATE SET
                    rank = excluded.rank,
                    score = excluded.score,
                    developer = excluded.developer,
                    genre = excluded.genre,
                    platform = excluded.platform,
                    is_installed = CASE WHEN ? THEN excluded.is_installed ELSE MetacriticTopGames.is_installed END,
                    library_entry = CASE WHEN ? THEN excluded.library_entry ELSE MetacriticTopGames.library_entry END;
            """, (
                year, rank, title, score, dev, genre, plat,
                1 if is_inst else 0, found or "",
                1 if user_games else 0, 1 if user_games else 0
            ))
    conn.commit()
    logger.info(f"MetacriticTopGames synced with {len(METACRITIC_TOP10_CATALOG)} titles.")


def resyncMetacriticWithLibrary(conn: sqlite3.Connection, userGamesList: List[str]) -> Dict[str, int]:
    """Re-matches all rows in MetacriticTopGames (seeded + custom) against userGamesList."""
    _ensure_table(conn)
    initMetacriticDatabase(conn, userGamesList=None)
    total = 0
    matched = 0
    idx = buildLibraryMatchIndex(userGamesList or [])
    with closing(conn.cursor()) as cur:
        cur.execute("SELECT id, title FROM MetacriticTopGames")
        rows = cur.fetchall()
        total = len(rows)
        for rid, title in rows:
            is_inst, entry = matchGameInIndex(title, idx)
            if is_inst:
                matched += 1
            cur.execute(
                "UPDATE MetacriticTopGames SET is_installed = ?, library_entry = ? WHERE id = ?",
                (1 if is_inst else 0, entry or "", rid)
            )
    conn.commit()
    return {"total": total, "installed": matched}


def upsertMetacriticGame(conn: sqlite3.Connection, item: Dict, userGamesList: Optional[List[str]] = None) -> Tuple[bool, Optional[str]]:
    _ensure_table(conn)
    title = (item.get("title") or "").strip()
    if not title:
        raise ValueError("O título do jogo é obrigatório.")
    year = int(item.get("year") or 2025)
    rank = int(item.get("rank") or 1)
    score = max(0, min(100, int(item.get("score") or 90)))
    dev = (item.get("developer") or "").strip()
    genre = (item.get("genre") or "").strip()
    plat = (item.get("platform") or "").strip()

    is_inst, entry = isGotyInstalledInLibrary(title, userGamesList or [])
    with closing(conn.cursor()) as cur:
        cur.execute("""
            INSERT INTO MetacriticTopGames (year, rank, title, score, developer, genre, platform, is_installed, library_entry)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(year, title) DO UPDATE SET
                rank = excluded.rank,
                score = excluded.score,
                developer = excluded.developer,
                genre = excluded.genre,
                platform = excluded.platform,
                is_installed = excluded.is_installed,
                library_entry = excluded.library_entry;
        """, (year, rank, title, score, dev, genre, plat, 1 if is_inst else 0, entry or ""))
    conn.commit()
    return is_inst, entry


def _row_to_dict(r) -> Dict:
    return {
        "id": r[0],
        "year": r[1],
        "rank": r[2],
        "title": r[3],
        "score": r[4],
        "developer": r[5],
        "genre": r[6],
        "platform": r[7],
        "is_installed": bool(r[8]),
        "library_entry": r[9] or "",
    }


def getMetacriticYears(conn: sqlite3.Connection) -> List[int]:
    _ensure_table(conn)
    with closing(conn.cursor()) as cur:
        cur.execute("SELECT DISTINCT year FROM MetacriticTopGames ORDER BY year DESC")
        return [int(r[0]) for r in cur.fetchall()]


def getAllMetacriticGames(conn: sqlite3.Connection, year: Optional[int] = None, only_installed: bool = False) -> List[Dict]:
    _ensure_table(conn)
    conds = []
    params = []
    if year:
        conds.append("year = ?")
        params.append(int(year))
    if only_installed:
        conds.append("is_installed = 1")
    where = (" WHERE " + " AND ".join(conds)) if conds else ""
    sql = (
        f"SELECT id, year, rank, title, score, developer, genre, platform, is_installed, library_entry "
        f"FROM MetacriticTopGames{where} ORDER BY year DESC, rank ASC, score DESC"
    )
    with closing(conn.cursor()) as cur:
        cur.execute(sql, tuple(params))
        return [_row_to_dict(r) for r in cur.fetchall()]


def getRandomMetacriticGame(conn: sqlite3.Connection, year: Optional[int] = None, only_installed: bool = True) -> Optional[Dict]:
    pool = getAllMetacriticGames(conn, year=year, only_installed=only_installed)
    if not pool and only_installed:
        return None
    if not pool:
        pool = getAllMetacriticGames(conn, year=year, only_installed=False)
    return random.choice(pool) if pool else None
