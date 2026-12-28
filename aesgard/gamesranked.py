# -*- coding: utf-8 -*-
"""
GamesRanked integration module for Canino Gaming.
Fetches live rankings directly from https://gamesranked.app/ and cross-references
them with the user's active library (always prioritizing Playnite entries).
"""
import html
import logging
import random
import re
import sqlite3
from contextlib import closing
from typing import Dict, List, Optional

import requests

from aesgard.goty import buildLibraryMatchIndex, matchGameInIndex

logger = logging.getLogger(__name__)

GAMESRANKED_URL = "https://gamesranked.app/"


def _ensure_table(conn: sqlite3.Connection):
    with closing(conn.cursor()) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS GamesRankedGames (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rank INTEGER DEFAULT 0,
                title TEXT UNIQUE NOT NULL,
                developer TEXT DEFAULT '',
                genre TEXT DEFAULT '',
                score REAL DEFAULT 0.0,
                rating TEXT DEFAULT '',
                platforms TEXT DEFAULT '',
                is_installed INTEGER DEFAULT 0,
                library_entry TEXT DEFAULT '',
                fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_gr_rank ON GamesRankedGames(rank ASC);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_gr_installed ON GamesRankedGames(is_installed);")
    conn.commit()


def fetchGamesRankedFromWeb(limit: int = 200, timeout: float = 10.0) -> List[Dict]:
    """Fetches live ranked games directly from gamesranked.app HTML table."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
        )
    }
    try:
        logger.info(f"[GAMESRANKED] Fetching live ranking from {GAMESRANKED_URL}")
        resp = requests.get(GAMESRANKED_URL, headers=headers, timeout=timeout)
        if resp.status_code != 200 or not resp.text:
            logger.warning(f"[GAMESRANKED] HTTP {resp.status_code}.")
            return []

        tbody_idx = resp.text.find('<tbody id="rows">')
        chunk = resp.text[tbody_idx:] if tbody_idx >= 0 else resp.text
        end_idx = chunk.find("</tbody>")
        if end_idx > 0:
            chunk = chunk[:end_idx]

        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", chunk, re.S)
        results = []
        seen = set()
        for tr in rows:
            m_rank = re.search(r'<td class="rank">\s*(\d+)\s*</td>', tr)
            m_title = re.search(r"<span><b>([^<]+)</b>", tr)
            if not m_title:
                continue
            title = html.unescape(m_title.group(1)).strip()
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())

            m_dev = re.search(r"<small>by ([^<]+)</small>", tr)
            m_genre = re.search(r'<td class="col-genre"><span class="chip">([^<]+)</span>', tr)
            m_score = re.search(r'<td class="score"><span class="num">([\d.]+)</span>', tr)
            m_rating = re.search(r'<td class="col-rating"><span class="num">([^<]+)</span>', tr)
            plats = re.findall(r'<a class="badge p-[^"]+"[^>]*>([^<]+)</a>', tr)

            results.append({
                "rank": int(m_rank.group(1)) if m_rank else len(results) + 1,
                "title": title,
                "developer": html.unescape(m_dev.group(1)).strip() if m_dev else "",
                "genre": html.unescape(m_genre.group(1)).strip() if m_genre else "",
                "score": float(m_score.group(1)) if m_score else 0.0,
                "rating": html.unescape(m_rating.group(1)).strip() if m_rating else "",
                "platforms": ", ".join(plats),
            })
            if len(results) >= limit:
                break
        return results
    except Exception as exc:
        logger.warning(f"Error fetching GamesRanked: {exc}")
        return []


def syncGamesRankedFromWeb(conn: sqlite3.Connection, userGamesList: List[str], limit: int = 200) -> Dict:
    """Downloads latest ranking from gamesranked.app, persists it, and matches against library."""
    _ensure_table(conn)
    items = fetchGamesRankedFromWeb(limit=limit)
    if not items:
        return {"success": False, "total": 0, "installed": 0}

    idx = buildLibraryMatchIndex(userGamesList or [])
    matched = 0
    with closing(conn.cursor()) as cur:
        cur.execute("DELETE FROM GamesRankedGames")
        for it in items:
            is_inst, entry = matchGameInIndex(it["title"], idx)
            if is_inst:
                matched += 1
            cur.execute("""
                INSERT OR REPLACE INTO GamesRankedGames
                (rank, title, developer, genre, score, rating, platforms, is_installed, library_entry, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                it["rank"], it["title"], it["developer"], it["genre"],
                it["score"], it["rating"], it["platforms"],
                1 if is_inst else 0, entry or ""
            ))
    conn.commit()
    return {"success": True, "total": len(items), "installed": matched}


def resyncGamesRankedWithLibrary(conn: sqlite3.Connection, userGamesList: List[str]) -> Dict[str, int]:
    """Re-evaluates is_installed and library_entry for stored GamesRanked rows."""
    _ensure_table(conn)
    total = 0
    matched = 0
    idx = buildLibraryMatchIndex(userGamesList or [])
    with closing(conn.cursor()) as cur:
        cur.execute("SELECT id, title FROM GamesRankedGames")
        rows = cur.fetchall()
        total = len(rows)
        for rid, title in rows:
            is_inst, entry = matchGameInIndex(title, idx)
            if is_inst:
                matched += 1
            cur.execute(
                "UPDATE GamesRankedGames SET is_installed = ?, library_entry = ? WHERE id = ?",
                (1 if is_inst else 0, entry or "", rid)
            )
    conn.commit()
    return {"total": total, "installed": matched}


def _row_to_dict(r) -> Dict:
    return {
        "id": r[0],
        "rank": r[1],
        "title": r[2],
        "developer": r[3],
        "genre": r[4],
        "score": float(r[5] or 0.0),
        "rating": r[6] or "",
        "platforms": r[7] or "",
        "is_installed": bool(r[8]),
        "library_entry": r[9] or "",
    }


def getGamesRankedGenres(conn: sqlite3.Connection) -> List[str]:
    _ensure_table(conn)
    with closing(conn.cursor()) as cur:
        cur.execute(
            "SELECT DISTINCT genre FROM GamesRankedGames "
            "WHERE genre IS NOT NULL AND genre != '' ORDER BY genre ASC"
        )
        return [r[0] for r in cur.fetchall()]


def getAllGamesRanked(
    conn: sqlite3.Connection,
    genre: Optional[str] = None,
    only_installed: bool = False
) -> List[Dict]:
    _ensure_table(conn)
    conds = []
    params = []
    if genre:
        conds.append("genre = ?")
        params.append(genre)
    if only_installed:
        conds.append("is_installed = 1")
    where = (" WHERE " + " AND ".join(conds)) if conds else ""
    sql = (
        f"SELECT id, rank, title, developer, genre, score, rating, platforms, is_installed, library_entry "
        f"FROM GamesRankedGames{where} ORDER BY rank ASC"
    )
    with closing(conn.cursor()) as cur:
        cur.execute(sql, tuple(params))
        return [_row_to_dict(r) for r in cur.fetchall()]


def getRandomGamesRanked(
    conn: sqlite3.Connection,
    genre: Optional[str] = None,
    only_installed: bool = True
) -> Optional[Dict]:
    pool = getAllGamesRanked(conn, genre=genre, only_installed=only_installed)
    if not pool and only_installed:
        return None
    if not pool:
        pool = getAllGamesRanked(conn, genre=genre, only_installed=False)
    return random.choice(pool) if pool else None
