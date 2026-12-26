# -*- coding: utf-8 -*-
"""
Steam Store public reviews integration with SQLite & in-memory caching.
Requires no API key and uses strict timeouts to keep the UI responsive.
"""
import logging
import sqlite3
from contextlib import closing
from typing import Dict, Optional
import requests

logger = logging.getLogger(__name__)

_STEAM_META_CACHE: Dict[str, Dict] = {}
_CACHE_INITIALIZED = False
_CACHE_LOADED = False
_REMOTE_DISABLED = False


def _get_db_path() -> str:
    from aesgard.database import _resolve_sqlite_db_path
    return _resolve_sqlite_db_path("Games.db")


def init_steam_meta_cache():
    global _CACHE_INITIALIZED
    if _CACHE_INITIALIZED:
        return
    try:
        with closing(sqlite3.connect(_get_db_path())) as conn, closing(conn.cursor()) as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS SteamMetaCache (
                    clean_title TEXT PRIMARY KEY,
                    app_id INTEGER,
                    steam_name TEXT,
                    positive_pct INTEGER DEFAULT -1,
                    total_reviews INTEGER DEFAULT 0,
                    review_desc TEXT DEFAULT '',
                    release_year TEXT DEFAULT '',
                    fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.commit()
        _CACHE_INITIALIZED = True
    except Exception as e:
        logger.debug(f"SteamMetaCache init error: {e}")


def preload_steam_meta_cache():
    global _CACHE_LOADED
    if _CACHE_LOADED:
        return
    init_steam_meta_cache()
    try:
        with closing(sqlite3.connect(_get_db_path())) as conn, closing(conn.cursor()) as cur:
            cur.execute(
                "SELECT clean_title, app_id, steam_name, positive_pct, total_reviews, review_desc, release_year "
                "FROM SteamMetaCache"
            )
            for row in cur.fetchall():
                if row[0]:
                    _STEAM_META_CACHE[row[0].lower()] = {
                        "app_id": row[1],
                        "steam_name": row[2] or "",
                        "positive_pct": int(row[3]) if row[3] is not None else -1,
                        "total_reviews": int(row[4] or 0),
                        "review_desc": row[5] or "",
                        "release_year": row[6] or "",
                    }
        _CACHE_LOADED = True
    except Exception as e:
        logger.debug(f"SteamMetaCache preload error: {e}")


def _clean_key(raw_title: str) -> str:
    from aesgard.hltb import clean_title_for_hltb
    return clean_title_for_hltb(raw_title).strip().lower()


def get_cached_steam_review(raw_title: str) -> Optional[Dict]:
    preload_steam_meta_cache()
    key = _clean_key(raw_title)
    if not key:
        return None
    return _STEAM_META_CACHE.get(key)


def fetch_steam_review(raw_title: str, timeout: float = 3.5) -> Dict:
    """
    Looks up a game's Steam user review score (%) via public Store API.
    Caches both hits and misses in SQLite + memory.
    """
    global _REMOTE_DISABLED
    preload_steam_meta_cache()
    key = _clean_key(raw_title)
    empty = {
        "app_id": None,
        "steam_name": "",
        "positive_pct": -1,
        "total_reviews": 0,
        "review_desc": "",
        "release_year": "",
    }
    if not key or len(key) < 2:
        return empty
    if key in _STEAM_META_CACHE:
        return _STEAM_META_CACHE[key]
    if _REMOTE_DISABLED:
        _STEAM_META_CACHE[key] = empty
        return empty

    data = dict(empty)
    try:
        headers = {"User-Agent": "CaninoGaming/2.0"}
        search_resp = requests.get(
            "https://store.steampowered.com/api/storesearch/",
            params={"term": key, "l": "english", "cc": "US"},
            headers=headers,
            timeout=timeout,
        )
        if search_resp.status_code != 200:
            _STEAM_META_CACHE[key] = empty
            return empty
        items = (search_resp.json() or {}).get("items") or []
        if items:
            best = items[0]
            app_id = best.get("id")
            data["app_id"] = app_id
            data["steam_name"] = best.get("name") or ""

            if app_id:
                rev_resp = requests.get(
                    f"https://store.steampowered.com/appreviews/{app_id}",
                    params={"json": 1, "language": "all", "purchase_type": "all", "num_per_page": 0},
                    headers=headers,
                    timeout=timeout,
                )
                if rev_resp.status_code == 200:
                    qs = (rev_resp.json() or {}).get("query_summary") or {}
                    total = int(qs.get("total_reviews") or 0)
                    pos = int(qs.get("total_positive") or 0)
                    if total > 0:
                        data["total_reviews"] = total
                        data["positive_pct"] = int(round((pos / total) * 100))
                        data["review_desc"] = qs.get("review_score_desc") or ""

        init_steam_meta_cache()
        with closing(sqlite3.connect(_get_db_path())) as conn, closing(conn.cursor()) as cur:
            cur.execute("""
                INSERT OR REPLACE INTO SteamMetaCache
                (clean_title, app_id, steam_name, positive_pct, total_reviews, review_desc, release_year, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                key, data["app_id"], data["steam_name"], data["positive_pct"],
                data["total_reviews"], data["review_desc"], data["release_year"]
            ))
            conn.commit()
    except requests.exceptions.ConnectionError:
        _REMOTE_DISABLED = True
        logger.warning("Steam Store API indisponível; buscas de nota Steam desativadas nesta sessão.")
    except Exception as e:
        logger.debug(f"Steam review lookup failed for '{key}': {e}")

    _STEAM_META_CACHE[key] = data
    return data


def format_steam_badge_style(positive_pct: int) -> str:
    if positive_pct < 0:
        return "background-color: #1e293b; color: #94a3b8; border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;"
    if positive_pct >= 80:
        bg, fg = "#065f46", "#6ee7b7"
    elif positive_pct >= 65:
        bg, fg = "#0c4a6e", "#7dd3fc"
    elif positive_pct >= 45:
        bg, fg = "#78350f", "#fde68a"
    else:
        bg, fg = "#7f1d1d", "#fca5a5"
    return f"background-color: {bg}; color: {fg}; border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;"
