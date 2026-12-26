# -*- coding: utf-8 -*-
"""
Reusable live ranking halls for OpenCritic and Steam Top 250.
Cross-references downloaded rankings against the user's active library
(always prioritizing Playnite entries).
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

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    )
}

_TABLES = {
    "opencritic": "OpenCriticHall",
    "steam250": "Steam250Hall",
}


def _table_name(source_key: str) -> str:
    if source_key not in _TABLES:
        raise ValueError(f"Unknown ranking hall source: {source_key}")
    return _TABLES[source_key]


def ensure_hall_table(conn: sqlite3.Connection, source_key: str):
    tbl = _table_name(source_key)
    with closing(conn.cursor()) as cur:
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {tbl} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER NOT NULL,
                rank INTEGER DEFAULT 0,
                title TEXT NOT NULL,
                score TEXT DEFAULT '',
                extra TEXT DEFAULT '',
                is_installed INTEGER DEFAULT 0,
                library_entry TEXT DEFAULT '',
                fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(year, title)
            );
        """)
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{tbl}_year ON {tbl}(year DESC, rank ASC);")
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{tbl}_inst ON {tbl}(is_installed);")
    conn.commit()


def fetch_opencritic_year(year: int, limit: int = 20, timeout: float = 8.0) -> List[Dict]:
    """Fetches top games for a given year directly from opencritic.com/browse/all/{year}."""
    url = f"https://opencritic.com/browse/all/{int(year)}"
    try:
        logger.info(f"[OPENCRITIC] Fetching year={year} from {url}")
        resp = requests.get(url, headers=_HEADERS, timeout=timeout)
        if resp.status_code != 200 or not resp.text:
            logger.warning(f"[OPENCRITIC] HTTP {resp.status_code} for year={year}.")
            return []
        titles = re.findall(r'class="game-name[^"]*"[^>]*>\s*<a[^>]*>([^<]+)</a>', resp.text)
        scores = re.findall(r'inner-orb[^>]*>\s*(\d{1,3})\s*<', resp.text)
        results = []
        seen = set()
        for idx, raw_title in enumerate(titles):
            title = html.unescape(raw_title).strip()
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())
            # OpenCritic often emits 2 orbs (top critic + recommended); take first matching
            score = scores[idx] if idx < len(scores) else ""
            results.append({
                "year": int(year),
                "rank": len(results) + 1,
                "title": title,
                "score": score,
                "extra": "OpenCritic",
            })
            if len(results) >= limit:
                break
        return results
    except Exception as exc:
        logger.warning(f"Error fetching OpenCritic for {year}: {exc}")
        return []


def fetch_steam250_year(year: int, limit: int = 250, timeout: float = 10.0) -> List[Dict]:
    """Fetches Steam Top 250 for a given year (or year=0 for All-Time /top250)."""
    url = "https://steam250.com/top250" if int(year) == 0 else f"https://steam250.com/{int(year)}"
    try:
        logger.info(f"[STEAM250] Fetching year={year} from {url}")
        resp = requests.get(url, headers=_HEADERS, timeout=timeout)
        if resp.status_code != 200 or not resp.text:
            logger.warning(f"[STEAM250] HTTP {resp.status_code} for year={year}.")
            return []
        matches = re.findall(
            r'class=title><div><a[^>]*club\.steam250\.com/app/(\d+)[^>]*>([^<]+)</a>',
            resp.text,
        )
        results = []
        seen = set()
        for app_id, raw_title in matches:
            title = html.unescape(raw_title).strip()
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())
            results.append({
                "year": int(year),
                "rank": len(results) + 1,
                "title": title,
                "score": f"#{len(results) + 1}",
                "extra": f"AppID {app_id}",
            })
            if len(results) >= limit:
                break
        return results
    except Exception as exc:
        logger.warning(f"Error fetching Steam 250 for year={year}: {exc}")
        return []


def sync_hall_from_web(
    conn: sqlite3.Connection,
    source_key: str,
    year: int,
    userGamesList: List[str]
) -> Dict:
    ensure_hall_table(conn, source_key)
    tbl = _table_name(source_key)
    items = (
        fetch_opencritic_year(year)
        if source_key == "opencritic"
        else fetch_steam250_year(year)
    )
    if not items:
        return {"success": False, "total": 0, "installed": 0}

    idx = buildLibraryMatchIndex(userGamesList or [])
    matched = 0
    with closing(conn.cursor()) as cur:
        cur.execute(f"DELETE FROM {tbl} WHERE year = ?", (int(year),))
        for it in items:
            is_inst, entry = matchGameInIndex(it["title"], idx)
            if is_inst:
                matched += 1
            cur.execute(f"""
                INSERT OR REPLACE INTO {tbl}
                (year, rank, title, score, extra, is_installed, library_entry, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                it["year"], it["rank"], it["title"], it["score"], it["extra"],
                1 if is_inst else 0, entry or ""
            ))
    conn.commit()
    return {"success": True, "total": len(items), "installed": matched}


def resync_hall_with_library(
    conn: sqlite3.Connection,
    source_key: str,
    userGamesList: List[str]
) -> Dict[str, int]:
    ensure_hall_table(conn, source_key)
    tbl = _table_name(source_key)
    total = 0
    matched = 0
    idx = buildLibraryMatchIndex(userGamesList or [])
    with closing(conn.cursor()) as cur:
        cur.execute(f"SELECT id, title FROM {tbl}")
        rows = cur.fetchall()
        total = len(rows)
        for rid, title in rows:
            is_inst, entry = matchGameInIndex(title, idx)
            if is_inst:
                matched += 1
            cur.execute(
                f"UPDATE {tbl} SET is_installed = ?, library_entry = ? WHERE id = ?",
                (1 if is_inst else 0, entry or "", rid)
            )
    conn.commit()
    return {"total": total, "installed": matched}


def get_hall_years(conn: sqlite3.Connection, source_key: str) -> List[int]:
    ensure_hall_table(conn, source_key)
    tbl = _table_name(source_key)
    with closing(conn.cursor()) as cur:
        cur.execute(f"SELECT DISTINCT year FROM {tbl} ORDER BY year DESC")
        return [int(r[0]) for r in cur.fetchall()]


def get_hall_games(
    conn: sqlite3.Connection,
    source_key: str,
    year: Optional[int] = None,
    only_installed: bool = False
) -> List[Dict]:
    ensure_hall_table(conn, source_key)
    tbl = _table_name(source_key)
    conds = []
    params = []
    if year is not None:
        conds.append("year = ?")
        params.append(int(year))
    if only_installed:
        conds.append("is_installed = 1")
    where = (" WHERE " + " AND ".join(conds)) if conds else ""
    with closing(conn.cursor()) as cur:
        cur.execute(
            f"SELECT id, year, rank, title, score, extra, is_installed, library_entry "
            f"FROM {tbl}{where} ORDER BY year DESC, rank ASC",
            tuple(params)
        )
        return [
            {
                "id": r[0],
                "year": r[1],
                "rank": r[2],
                "title": r[3],
                "score": r[4] or "",
                "extra": r[5] or "",
                "is_installed": bool(r[6]),
                "library_entry": r[7] or "",
            }
            for r in cur.fetchall()
        ]


def get_random_hall_game(
    conn: sqlite3.Connection,
    source_key: str,
    year: Optional[int] = None,
    only_installed: bool = True
) -> Optional[Dict]:
    pool = get_hall_games(conn, source_key, year=year, only_installed=only_installed)
    if not pool:
        return None
    return random.choice(pool)
