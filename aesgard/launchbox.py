# -*- coding: utf-8 -*-
"""
LaunchBox metadata and cover art resolver for eXoDOS / MS-DOS games.

Resolution order:
1. Local LaunchBox media folder (<root>/Images/MS-DOS/<Category>/)
   indexed via <root>/Data/Platforms/MS-DOS.xml (folder -> Title + DatabaseID).
2. Read-only lookup in <root>/Metadata/LaunchBox.Metadata.db (GameImages table)
   with optional download from LaunchBox Games Database CDN.
"""
import json
import os
import re
import sqlite3
import logging
import threading
import urllib.parse
import xml.etree.ElementTree as ET
from io import BytesIO
from typing import Dict, Optional, Tuple

import requests
from PIL import Image

logger = logging.getLogger(__name__)

LAUNCHBOX_CDN_BASE = "https://images.launchbox-app.com"

COVER_PRIORITY = (
    "Box - Front",
    "Box - Front - Reconstructed",
    "Box - 3D",
    "Poster",
    "Steam Poster",
    "GOG Poster",
    "Screenshot - Game Title",
    "Screenshot - Gameplay",
)

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif")

REGION_PRIORITY = {
    "": 0,
    "world": 1,
    "north america": 2,
    "united states": 2,
    "europe": 3,
}

_LOCK = threading.Lock()
_CACHE_ROOT: Optional[str] = None
_XML_BY_FOLDER: Optional[Dict[str, dict]] = None
_XML_BY_TITLE: Optional[Dict[str, dict]] = None
_LOCAL_IMAGES: Optional[Dict[str, Dict[str, str]]] = None  # category -> {stem: full_path}


_DISK_CACHE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "covers_cache",
    "launchbox_index.json",
)


def clearLaunchBoxCache(remove_disk_cache: bool = True):
    """Clears in-memory LaunchBox XML and local image indexes (and optional disk cache)."""
    global _CACHE_ROOT, _XML_BY_FOLDER, _XML_BY_TITLE, _LOCAL_IMAGES
    with _LOCK:
        _CACHE_ROOT = None
        _XML_BY_FOLDER = None
        _XML_BY_TITLE = None
        _LOCAL_IMAGES = None
    if remove_disk_cache and os.path.isfile(_DISK_CACHE_PATH):
        try:
            os.remove(_DISK_CACHE_PATH)
        except Exception:
            pass


def _sanitize_lb_filename(title: str) -> str:
    """Matches LaunchBox filename sanitization (invalid Windows chars -> '_')."""
    if not title:
        return ""
    s = re.sub(r'[\\/:*?"<>|]', "_", title.strip())
    return s.lower().strip()


def _strip_variant_suffix(stem: str) -> str:
    """Strips trailing LaunchBox numbering such as '-01', '-02', etc."""
    return re.sub(r"-\d{2}$", "", stem).lower().strip()


def findLaunchBoxRoot(config=None) -> str:
    """
    Returns the LaunchBox root folder (containing Data/, Images/, Metadata/).
    Uses config.launchboxRoot if configured; otherwise walks up from config.EXODOSLocation.
    """
    if config is not None:
        explicit = (getattr(config, "launchboxRoot", "") or "").strip()
        if explicit and os.path.isdir(explicit):
            return explicit

    exodos_loc = ""
    if config is not None:
        exodos_loc = (getattr(config, "EXODOSLocation", "") or "").strip()

    if exodos_loc:
        curr = os.path.abspath(exodos_loc)
        for _ in range(5):
            if (
                os.path.isfile(os.path.join(curr, "Metadata", "LaunchBox.Metadata.db"))
                or os.path.isfile(os.path.join(curr, "Data", "Platforms", "MS-DOS.xml"))
                or os.path.isdir(os.path.join(curr, "Images", "MS-DOS"))
            ):
                return curr
            parent = os.path.dirname(curr)
            if parent == curr:
                break
            curr = parent

    return ""


def _ensure_loaded(root: str):
    """Lazily builds MS-DOS.xml and local image folder indexes for the given root."""
    global _CACHE_ROOT, _XML_BY_FOLDER, _XML_BY_TITLE, _LOCAL_IMAGES
    if not root:
        return

    with _LOCK:
        if _CACHE_ROOT == root and _XML_BY_FOLDER is not None and _LOCAL_IMAGES is not None:
            return

        xml_path = os.path.join(root, "Data", "Platforms", "MS-DOS.xml")
        xml_sig = ""
        if os.path.isfile(xml_path):
            try:
                st = os.stat(xml_path)
                xml_sig = f"{st.st_mtime_ns}:{st.st_size}"
            except Exception:
                xml_sig = ""

        # Fast path: load pre-built disk index if root and MS-DOS.xml signature match
        if os.path.isfile(_DISK_CACHE_PATH):
            try:
                with open(_DISK_CACHE_PATH, "r", encoding="utf-8") as cf:
                    cached = json.load(cf)
                if (
                    isinstance(cached, dict)
                    and cached.get("root") == root
                    and cached.get("xml_sig") == xml_sig
                    and isinstance(cached.get("xml_by_folder"), dict)
                    and isinstance(cached.get("local_images"), dict)
                ):
                    _CACHE_ROOT = root
                    _XML_BY_FOLDER = cached["xml_by_folder"]
                    _XML_BY_TITLE = cached.get("xml_by_title", {})
                    _LOCAL_IMAGES = cached["local_images"]
                    logger.info(
                        f"LaunchBox: loaded disk cache ({len(_XML_BY_FOLDER)} folders, "
                        f"{sum(len(v) for v in _LOCAL_IMAGES.values())} local images)."
                    )
                    return
            except Exception as e:
                logger.debug(f"LaunchBox: ignoring stale disk cache: {e}")

        xml_by_folder: Dict[str, dict] = {}
        xml_by_title: Dict[str, dict] = {}

        if os.path.isfile(xml_path):
            try:
                count = 0
                for _, elem in ET.iterparse(xml_path, events=("end",)):
                    if elem.tag != "Game":
                        continue
                    title = (elem.findtext("Title") or "").strip()
                    db_id_raw = (elem.findtext("DatabaseID") or "").strip()
                    root_folder = (elem.findtext("RootFolder") or "").strip()
                    app_path = (elem.findtext("ApplicationPath") or "").strip()
                    release_date = (elem.findtext("ReleaseDate") or "").strip()

                    db_id = None
                    if db_id_raw.isdigit():
                        db_id = int(db_id_raw)

                    meta = {
                        "title": title,
                        "database_id": db_id,
                        "year": release_date[:4] if len(release_date) >= 4 else "",
                        "genres": (elem.findtext("Genre") or "").strip(),
                        "developer": (elem.findtext("Developer") or "").strip(),
                        "publisher": (elem.findtext("Publisher") or "").strip(),
                    }

                    folder_key = ""
                    if root_folder:
                        folder_key = os.path.basename(root_folder.replace("\\", "/").rstrip("/")).lower()
                    elif app_path:
                        parent = os.path.dirname(app_path.replace("\\", "/"))
                        folder_key = os.path.basename(parent.rstrip("/")).lower()

                    if folder_key and folder_key not in xml_by_folder:
                        xml_by_folder[folder_key] = meta
                    if title:
                        xml_by_title[_sanitize_lb_filename(title)] = meta
                        xml_by_title[title.lower()] = meta

                    elem.clear()
                    count += 1
                logger.info(f"LaunchBox: indexed {count} games from MS-DOS.xml ({len(xml_by_folder)} folders).")
            except Exception as e:
                logger.warning(f"LaunchBox: failed parsing MS-DOS.xml: {e}")

        local_images: Dict[str, Dict[str, str]] = {}
        msdos_img_root = os.path.join(root, "Images", "MS-DOS")
        if os.path.isdir(msdos_img_root):
            total_files = 0
            for cat in COVER_PRIORITY:
                cat_dir = os.path.join(msdos_img_root, cat)
                if not os.path.isdir(cat_dir):
                    continue
                cat_map: Dict[str, str] = {}
                try:
                    for dirpath, _, filenames in os.walk(cat_dir):
                        for fn in filenames:
                            ext = os.path.splitext(fn)[1].lower()
                            if ext not in IMAGE_EXTENSIONS:
                                continue
                            stem = os.path.splitext(fn)[0]
                            base_key = _strip_variant_suffix(stem)
                            if not base_key:
                                continue
                            full_path = os.path.join(dirpath, fn)
                            # Prefer '-01' or first discovered file
                            if base_key not in cat_map or stem.lower().endswith("-01"):
                                cat_map[base_key] = full_path
                            total_files += 1
                except Exception as e:
                    logger.debug(f"LaunchBox: error scanning '{cat_dir}': {e}")
                local_images[cat] = cat_map
            logger.info(f"LaunchBox: indexed {total_files} local MS-DOS cover/screenshot files.")

        _CACHE_ROOT = root
        _XML_BY_FOLDER = xml_by_folder
        _XML_BY_TITLE = xml_by_title
        _LOCAL_IMAGES = local_images

        # Persist index to disk so subsequent app launches are instant (<0.1s)
        try:
            os.makedirs(os.path.dirname(_DISK_CACHE_PATH), exist_ok=True)
            with open(_DISK_CACHE_PATH, "w", encoding="utf-8") as cf:
                json.dump(
                    {
                        "root": root,
                        "xml_sig": xml_sig,
                        "xml_by_folder": xml_by_folder,
                        "xml_by_title": xml_by_title,
                        "local_images": local_images,
                    },
                    cf,
                    ensure_ascii=False,
                )
        except Exception as e:
            logger.debug(f"LaunchBox: could not save disk cache: {e}")


def _extract_folder_and_title(gameEntry: str) -> Tuple[str, str]:
    """Extracts lowercased eXoDOS folder name and fallback title from a gameEntry."""
    if not gameEntry:
        return "", ""
    raw = gameEntry[7:] if gameEntry.lower().startswith("exodos:") else gameEntry
    clean = raw.replace("\\", "/").rstrip("/")
    folder = os.path.basename(clean).strip()
    return folder.lower(), folder


def getLaunchBoxGameMeta(gameEntry: str, config=None) -> Optional[dict]:
    """Looks up LaunchBox MS-DOS.xml metadata for an eXoDOS game entry."""
    root = findLaunchBoxRoot(config)
    if not root:
        return None
    _ensure_loaded(root)

    folder_key, raw_title = _extract_folder_and_title(gameEntry)
    if _XML_BY_FOLDER and folder_key in _XML_BY_FOLDER:
        return _XML_BY_FOLDER[folder_key]
    if _XML_BY_TITLE:
        san = _sanitize_lb_filename(raw_title)
        if san in _XML_BY_TITLE:
            return _XML_BY_TITLE[san]
        if raw_title.lower() in _XML_BY_TITLE:
            return _XML_BY_TITLE[raw_title.lower()]
    return None


def findLaunchBoxLocalCover(gameEntry: str, config=None) -> Optional[str]:
    """Finds the best local LaunchBox cover image path for an eXoDOS game."""
    root = findLaunchBoxRoot(config)
    if not root:
        return None
    _ensure_loaded(root)

    if not _LOCAL_IMAGES:
        return None

    meta = getLaunchBoxGameMeta(gameEntry, config)
    folder_key, raw_title = _extract_folder_and_title(gameEntry)

    candidates = []
    if meta and meta.get("title"):
        candidates.append(_sanitize_lb_filename(meta["title"]))
        candidates.append(meta["title"].lower().strip())
    if raw_title:
        candidates.append(_sanitize_lb_filename(raw_title))
    if folder_key:
        candidates.append(folder_key)

    # Deduplicate while preserving order
    seen = set()
    keys = []
    for k in candidates:
        if k and k not in seen:
            seen.add(k)
            keys.append(k)

    for cat in COVER_PRIORITY:
        cat_map = _LOCAL_IMAGES.get(cat)
        if not cat_map:
            continue
        for k in keys:
            path = cat_map.get(k)
            if path and os.path.isfile(path):
                return path

    return None


def _query_metadata_db_image_filename(db_path: str, database_id: Optional[int], title: str) -> Optional[str]:
    """Queries LaunchBox.Metadata.db (read-only) for the best cover FileName."""
    if not os.path.isfile(db_path):
        return None

    norm_path = os.path.abspath(db_path).replace("\\", "/")
    uri = f"file:{urllib.parse.quote(norm_path, safe='/:')}?mode=ro"

    conn = None
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        cur = conn.cursor()

        target_id = database_id
        if target_id is None and title:
            cur.execute(
                "SELECT DatabaseID FROM Games WHERE Platform = 'MS-DOS' AND lower(Name) = ? LIMIT 1",
                (title.lower().strip(),),
            )
            row = cur.fetchone()
            if row:
                target_id = row[0]

        if target_id is None:
            return None

        cur.execute(
            "SELECT FileName, Type, Region FROM GameImages WHERE DatabaseId = ?",
            (target_id,),
        )
        rows = cur.fetchall()
        if not rows:
            return None

        type_rank = {t: idx for idx, t in enumerate(COVER_PRIORITY)}
        scored = []
        for filename, img_type, region in rows:
            if img_type not in type_rank or not filename:
                continue
            r_key = (region or "").strip().lower()
            r_score = REGION_PRIORITY.get(r_key, 9)
            scored.append((type_rank[img_type], r_score, filename))

        if not scored:
            return None
        scored.sort(key=lambda x: (x[0], x[1]))
        return scored[0][2]
    except Exception as e:
        logger.debug(f"LaunchBox.Metadata.db lookup failed: {e}")
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetchLaunchBoxRemoteCover(gameEntry: str, config=None, timeout: int = 5) -> Optional[Image.Image]:
    """Resolves a cover filename from LaunchBox.Metadata.db and downloads it from LaunchBox CDN."""
    root = findLaunchBoxRoot(config)
    if not root:
        return None

    db_path = os.path.join(root, "Metadata", "LaunchBox.Metadata.db")
    if not os.path.isfile(db_path):
        return None

    meta = getLaunchBoxGameMeta(gameEntry, config)
    db_id = meta.get("database_id") if meta else None
    title = meta.get("title", "") if meta else _extract_folder_and_title(gameEntry)[1]

    filename = _query_metadata_db_image_filename(db_path, db_id, title)
    if not filename:
        return None

    url = f"{LAUNCHBOX_CDN_BASE}/{filename.lstrip('/')}"
    try:
        headers = {"User-Agent": "ChooseRandomGame/2.0"}
        resp = requests.get(url, headers=headers, timeout=timeout)
        if resp.status_code == 200 and len(resp.content) > 1000:
            img = Image.open(BytesIO(resp.content))
            img.load()
            return img
    except Exception as e:
        logger.debug(f"LaunchBox CDN download failed for '{filename}': {e}")

    return None


def resolveLaunchBoxCover(gameEntry: str, config=None, fetchOnline: bool = True) -> Optional[Image.Image]:
    """
    Full LaunchBox cover resolution for eXoDOS games:
    1. Local file from <root>/Images/MS-DOS/<Category>/
    2. Optional CDN download via <root>/Metadata/LaunchBox.Metadata.db
    """
    if config is not None and not getattr(config, "launchboxCoversEnabled", True):
        return None

    local_path = findLaunchBoxLocalCover(gameEntry, config)
    if local_path:
        try:
            img = Image.open(local_path)
            img.load()
            return img
        except Exception as e:
            logger.debug(f"LaunchBox: failed opening local cover '{local_path}': {e}")

    if fetchOnline:
        return fetchLaunchBoxRemoteCover(gameEntry, config)

    return None


def findLaunchBoxScreenshots(gameEntry: str, config=None, max_count: int = 4) -> list:
    """Returns up to `max_count` local gameplay/title screenshot paths for an eXoDOS game."""
    root = findLaunchBoxRoot(config)
    if not root:
        return []
    _ensure_loaded(root)
    if not _LOCAL_IMAGES:
        return []

    meta = getLaunchBoxGameMeta(gameEntry, config)
    folder_key, raw_title = _extract_folder_and_title(gameEntry)
    keys = []
    if meta and meta.get("title"):
        keys.append(_sanitize_lb_filename(meta["title"]))
    if raw_title:
        keys.append(_sanitize_lb_filename(raw_title))
    if folder_key:
        keys.append(folder_key)

    found = []
    seen = set()
    for cat in ("Screenshot - Gameplay", "Screenshot - Game Title"):
        cat_map = _LOCAL_IMAGES.get(cat)
        if not cat_map:
            continue
        for k in keys:
            p = cat_map.get(k)
            if p and p not in seen and os.path.isfile(p):
                seen.add(p)
                found.append(p)
                if len(found) >= max_count:
                    return found
    return found
