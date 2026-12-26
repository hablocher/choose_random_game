# -*- coding: utf-8 -*-
"""
Database persistence module for Choose Random Game.
Supports SQLite, MySQL, and Microsoft SQL Server with parameterized queries.
"""
import os
import logging
import sqlite3 as sl
from contextlib import closing

logger = logging.getLogger(__name__)

SERVER = ""
USER = ""
PASSWORD = ""
DATABASE = ""
DBTYPE = "sqlite"
TABLE_NAME = "GamesChoosed"

FIELD_ID = 0
FIELD_GAMENAME = 1
FIELD_TIMESPLAYED = 2
FIELD_LASTTIMEPLAYED = 3
FIELD_FINISHED = 4
FIELD_FAVORITE = 5

_INTEGRITY_CHECKED = False


def _detect_source(game_name: str) -> str:
    """Classifies a raw gameName entry into its source key."""
    s = (game_name or "").lower()
    if s.startswith("playnite:"):
        return "playnite"
    if s.startswith("exodos:"):
        return "exodos"
    if s.startswith("link::"):
        return "link"
    return "local"


def _clean_display_name_db(game_name: str) -> str:
    """Lightweight display-name derivation safe for SQLite layer (no GUI imports)."""
    if not game_name:
        return ""
    s = str(game_name)
    if s.startswith("playnite:") or s.startswith("steam:"):
        parts = s.split(":")
        if len(parts) >= 2:
            return parts[1].strip()
    if s.startswith("link::"):
        base = os.path.basename(s[6:])
        return os.path.splitext(base)[0].strip()
    if s.startswith("exodos:"):
        return os.path.basename(s[7:].rstrip("/\\")).strip()
    return os.path.basename(s.rstrip("/\\")).strip() or s


def _resolve_sqlite_db_path(db_name: str) -> str:
    """Ensures SQLite database path is always absolute, immune to os.chdir."""
    target = db_name if (db_name and db_name.endswith(".db")) else "Games.db"
    if os.path.isabs(target):
        return target
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, target)

def init(server, user, password, database, dbtype, table_name="GamesChoosed"):
    global SERVER, USER, PASSWORD, DATABASE, DBTYPE, TABLE_NAME, _INTEGRITY_CHECKED
    SERVER = server or ""
    USER = user or ""
    PASSWORD = password or ""
    DBTYPE = (dbtype or "sqlite").lower()
    if DBTYPE == "sqlite":
        DATABASE = _resolve_sqlite_db_path(database)
    else:
        DATABASE = database or ""
    # Sanitize table name to alphanumeric/underscore
    cleaned_table = "".join(c for c in (table_name or "GamesChoosed") if c.isalnum() or c == "_")
    TABLE_NAME = cleaned_table or "GamesChoosed"
    _INTEGRITY_CHECKED = False

def opencon():
    """Opens a database connection according to the configured DBTYPE."""
    global _INTEGRITY_CHECKED
    if "mysql" == DBTYPE:
        import pymysql
        return pymysql.connect(
            host=SERVER,
            user=USER,
            password=PASSWORD,
            database=DATABASE,
            autocommit=True
        )

    if "mssql" == DBTYPE:
        import pymssql
        return pymssql.connect(
            server=SERVER,
            user=USER,
            password=PASSWORD,
            database=DATABASE
        )

    # Default to sqlite (strictly absolute path to avoid directory shifts)
    db_path = _resolve_sqlite_db_path(DATABASE)
    conn = sl.connect(db_path)
    
    # Performance PRAGMAs for SQLite
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA cache_size = -64000;")
        conn.execute("PRAGMA temp_store = MEMORY;")
    except Exception:
        pass

    if not _INTEGRITY_CHECKED:
        if not tablesExists(conn):
            with conn:
                conn.execute(f"""
                    CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                        id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                        gameName TEXT UNIQUE,
                        timesPlayed INTEGER DEFAULT 0,
                        lastTimePlayed DATETIME,
                        finished INTEGER DEFAULT 0,
                        favorite INTEGER DEFAULT 0,
                        installed INTEGER DEFAULT 1,
                        source TEXT,
                        display_name TEXT,
                        is_deleted INTEGER DEFAULT 0,
                        deleted_at DATETIME,
                        deleted_reason TEXT,
                        last_seen_at DATETIME,
                        user_rating INTEGER DEFAULT 0,
                        play_status TEXT DEFAULT 'backlog',
                        tags TEXT DEFAULT ''
                    );
                """)
                _createIndexes(conn)
        else:
            ensureDatabaseIntegrity(conn)
        _INTEGRITY_CHECKED = True
    return conn

def ensureDatabaseIntegrity(conn):
    """
    Consolidates historical duplicates, migrates soft-delete & metadata columns,
    removes redundant indexes, and ensures performance indexes exist.
    """
    if DBTYPE != "sqlite":
        return
    try:
        cursor = conn.cursor()
        # 0. Check and migrate columns if absent
        cursor.execute(f"PRAGMA table_info({TABLE_NAME});")
        columns = [col[1] for col in cursor.fetchall()]

        migrations = [
            ("installed", "INTEGER DEFAULT 1"),
            ("source", "TEXT"),
            ("display_name", "TEXT"),
            ("is_deleted", "INTEGER DEFAULT 0"),
            ("deleted_at", "DATETIME"),
            ("deleted_reason", "TEXT"),
            ("last_seen_at", "DATETIME"),
            ("user_rating", "INTEGER DEFAULT 0"),
            ("play_status", "TEXT DEFAULT 'backlog'"),
            ("tags", "TEXT DEFAULT ''"),
        ]
        migrated_any = False
        for col_name, col_def in migrations:
            if col_name not in columns:
                logger.info(f"Migrating {TABLE_NAME}: adding '{col_name}' column...")
                cursor.execute(f"ALTER TABLE {TABLE_NAME} ADD COLUMN {col_name} {col_def};")
                migrated_any = True
        if migrated_any:
            conn.commit()

        # Backfill NULL is_deleted -> 0
        cursor.execute(f"UPDATE {TABLE_NAME} SET is_deleted = 0 WHERE is_deleted IS NULL")

        # Backfill source column quickly using SQL CASE
        cursor.execute(f"""
            UPDATE {TABLE_NAME}
            SET source = CASE
                WHEN LOWER(gameName) LIKE 'playnite:%' THEN 'playnite'
                WHEN LOWER(gameName) LIKE 'exodos:%' THEN 'exodos'
                WHEN LOWER(gameName) LIKE 'link::%' THEN 'link'
                ELSE 'local'
            END
            WHERE source IS NULL OR source = ''
        """)

        # Backfill display_name only for rows missing it
        cursor.execute(f"SELECT id, gameName FROM {TABLE_NAME} WHERE display_name IS NULL OR display_name = ''")
        missing_names = cursor.fetchall()
        if missing_names:
            cursor.executemany(
                f"UPDATE {TABLE_NAME} SET display_name = ? WHERE id = ?",
                [(_clean_display_name_db(gn), rid) for rid, gn in missing_names]
            )
        conn.commit()

        # 1. Check if duplicate records exist
        cursor.execute(f"""
            SELECT COUNT(*) 
            FROM (
                SELECT LOWER(gameName) 
                FROM {TABLE_NAME} 
                GROUP BY LOWER(gameName) 
                HAVING COUNT(*) > 1
            )
        """)
        has_dups = cursor.fetchone()[0] > 0

        if has_dups:
            logger.info(f"Consolidating duplicate records in {TABLE_NAME}...")
            cursor.execute(f"""
                UPDATE {TABLE_NAME}
                SET timesPlayed = sub.max_played,
                    lastTimePlayed = sub.max_last,
                    favorite = sub.max_fav,
                    finished = sub.max_fin,
                    installed = sub.max_inst,
                    is_deleted = sub.min_del
                FROM (
                    SELECT LOWER(gameName) as l_name,
                           MAX(timesPlayed) as max_played,
                           MAX(lastTimePlayed) as max_last,
                           MAX(favorite) as max_fav,
                           MAX(finished) as max_fin,
                           MAX(installed) as max_inst,
                           MIN(COALESCE(is_deleted, 0)) as min_del
                    FROM {TABLE_NAME}
                    GROUP BY LOWER(gameName)
                ) sub
                WHERE LOWER({TABLE_NAME}.gameName) = sub.l_name
            """)
            cursor.execute(f"""
                DELETE FROM {TABLE_NAME}
                WHERE id NOT IN (
                    SELECT MIN(id)
                    FROM {TABLE_NAME}
                    GROUP BY LOWER(gameName)
                )
            """)
            conn.commit()
            logger.info("Successfully consolidated historical duplicates.")

        # 2. Drop redundant duplicate unique index if present
        cursor.execute("DROP INDEX IF EXISTS idx_games_gamename;")
        conn.commit()

        # 3. Ensure all performance indexes exist
        _createIndexes(conn)
        cursor.close()
    except Exception as e:
        logger.warning(f"Database integrity check warning: {e}")

def _createIndexes(conn):
    """Creates performance indexes for gameName, source, soft-delete, installed status, and ordering."""
    if DBTYPE != "sqlite":
        return
    try:
        cursor = conn.cursor()
        cursor.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_gameName ON {TABLE_NAME}(LOWER(gameName));")
        cursor.execute(f"CREATE INDEX IF NOT EXISTS idx_games_installed ON {TABLE_NAME}(installed);")
        cursor.execute(f"CREATE INDEX IF NOT EXISTS idx_games_source ON {TABLE_NAME}(source);")
        cursor.execute(f"CREATE INDEX IF NOT EXISTS idx_games_deleted ON {TABLE_NAME}(is_deleted);")
        cursor.execute(f"CREATE INDEX IF NOT EXISTS idx_games_favorite ON {TABLE_NAME}(favorite);")
        cursor.execute(f"CREATE INDEX IF NOT EXISTS idx_games_timesPlayed ON {TABLE_NAME}(timesPlayed);")
        cursor.execute(f"CREATE INDEX IF NOT EXISTS idx_games_deleted_inst_order ON {TABLE_NAME}(is_deleted, installed, favorite DESC, timesPlayed ASC, gameName ASC);")
        conn.commit()
        cursor.close()
    except Exception as e:
        logger.warning(f"Error creating performance indexes: {e}")

def tablesExists(con):
    cursor = con.cursor()
    try:
        cursor.execute(f"SELECT COUNT(*) FROM {TABLE_NAME}")
        return True
    except Exception:
        return False
    finally:
        cursor.close()

def _get_placeholder():
    """Returns parameter placeholder based on DBTYPE (? for SQLite, %s for MySQL/MSSQL)."""
    return "%s" if DBTYPE in ("mysql", "mssql") else "?"

def findGameInfo(choosedGame):
    """
    Finds a game row in the database.
    Returns the row dictionary/tuple or None:
    (id, gameName, timesPlayed, lastTimePlayed, finished, favorite, installed)
    """
    if not choosedGame:
        return None
    if isinstance(choosedGame, (tuple, list)):
        choosedGame = choosedGame[0] if len(choosedGame) > 0 else ""
    if not choosedGame:
        return None
    ph = _get_placeholder()
    sql = f"SELECT id, gameName, timesPlayed, lastTimePlayed, finished, favorite, installed FROM {TABLE_NAME} WHERE gameName = {ph}"
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(sql, (choosedGame,))
        row = cursor.fetchone()
        cursor.close()
        return row
    except Exception as e:
        logger.error(f"Error querying game info: {e}")
        return None
    finally:
        if conn:
            conn.close()

def insertGameInfo(choosedGame):
    """
    Inserts or updates play count, last played timestamp, and installed status for the chosen game.
    """
    ph = _get_placeholder()
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        
        # Check if already exists
        row = findGameInfo(choosedGame)
        if row is None:
            if DBTYPE == "sqlite":
                insert_sql = f"INSERT OR IGNORE INTO {TABLE_NAME} (gameName, timesPlayed, finished, lastTimePlayed, favorite, installed) VALUES (?, 1, 0, CURRENT_TIMESTAMP, 0, 1)"
                cursor.execute(insert_sql, (choosedGame,))
            else:
                insert_sql = f"INSERT INTO {TABLE_NAME} (gameName, timesPlayed, finished, lastTimePlayed, favorite, installed) VALUES ({ph}, 1, 0, CURRENT_TIMESTAMP, 0, 1)"
                cursor.execute(insert_sql, (choosedGame,))
        else:
            update_sql = f"UPDATE {TABLE_NAME} SET timesPlayed = timesPlayed + 1, lastTimePlayed = CURRENT_TIMESTAMP, installed = 1 WHERE gameName = {ph}"
            cursor.execute(update_sql, (choosedGame,))
            
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
    except Exception as e:
        logger.error(f"Error updating game info in database: {e}")
    finally:
        if conn:
            conn.close()

def setFinished(choosedGame, finished=1):
    """Sets the finished (completed) flag for a game."""
    if isinstance(choosedGame, (tuple, list)):
        choosedGame = choosedGame[0] if len(choosedGame) > 0 else ""
    ph = _get_placeholder()
    sql = f"UPDATE {TABLE_NAME} SET finished = {ph} WHERE gameName = {ph}"
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(sql, (finished, choosedGame))
        if cursor.rowcount == 0:
            insert_sql = f"INSERT INTO {TABLE_NAME} (gameName, timesPlayed, finished, lastTimePlayed, favorite, installed) VALUES ({ph}, 0, {ph}, NULL, 0, 1)"
            cursor.execute(insert_sql, (choosedGame, finished))
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        logger.info(f"Marked game '{choosedGame}' finished={finished}")
    except Exception as e:
        logger.error(f"Error updating finished status: {e}")
    finally:
        if conn:
            conn.close()

def setFavorite(choosedGame, favorite=1):
    """Sets the favorite flag for a game."""
    if isinstance(choosedGame, (tuple, list)):
        choosedGame = choosedGame[0] if len(choosedGame) > 0 else ""
    ph = _get_placeholder()
    sql = f"UPDATE {TABLE_NAME} SET favorite = {ph} WHERE gameName = {ph}"
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(sql, (favorite, choosedGame))
        if cursor.rowcount == 0:
            insert_sql = f"INSERT INTO {TABLE_NAME} (gameName, timesPlayed, finished, lastTimePlayed, favorite, installed) VALUES ({ph}, 0, 0, NULL, {ph}, 1)"
            cursor.execute(insert_sql, (choosedGame, favorite))
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        logger.info(f"Marked game '{choosedGame}' favorite={favorite}")
    except Exception as e:
        logger.error(f"Error updating favorite status: {e}")
    finally:
        if conn:
            conn.close()

def importContentToDatabase(content, defaultInstalled=1):
    """
    Efficiently batch-imports/updates games in the database.
    Items in content can be either:
      - a string: "gameName" (installed status defaults to defaultInstalled)
      - a tuple/list: ("gameName", is_installed)
    """
    if not content:
        return
        
    ph = _get_placeholder()
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        
        # Normalize items to (name, is_installed)
        normalized = []
        for item in content:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                normalized.append((str(item[0]), 1 if item[1] else 0))
            else:
                normalized.append((str(item), 1 if defaultInstalled else 0))

        if DBTYPE == "sqlite":
            rows_to_insert = [
                (name, inst, _detect_source(name), _clean_display_name_db(name))
                for name, inst in normalized
            ]
            sql_insert = (
                f"INSERT OR IGNORE INTO {TABLE_NAME} "
                f"(gameName, timesPlayed, finished, lastTimePlayed, favorite, installed, source, display_name, is_deleted, last_seen_at) "
                f"VALUES (?, 0, 0, NULL, 0, ?, ?, ?, 0, CURRENT_TIMESTAMP)"
            )
            cursor.executemany(sql_insert, rows_to_insert)
            sql_update = (
                f"UPDATE {TABLE_NAME} "
                f"SET installed = ?, source = ?, display_name = ?, last_seen_at = CURRENT_TIMESTAMP "
                f"WHERE gameName = ? AND COALESCE(is_deleted, 0) = 0"
            )
            cursor.executemany(
                sql_update,
                [(inst, src, dname, name) for name, inst, src, dname in rows_to_insert]
            )
        else:
            for name, inst in normalized:
                check_sql = f"SELECT id FROM {TABLE_NAME} WHERE gameName = {ph}"
                cursor.execute(check_sql, (name,))
                if cursor.fetchone() is None:
                    ins_sql = f"INSERT INTO {TABLE_NAME} (gameName, timesPlayed, finished, lastTimePlayed, favorite, installed) VALUES ({ph}, 0, 0, NULL, 0, {ph})"
                    cursor.execute(ins_sql, (name, inst))
                else:
                    upd_sql = f"UPDATE {TABLE_NAME} SET installed = {ph} WHERE gameName = {ph}"
                    cursor.execute(upd_sql, (inst, name))
                    
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        logger.info(f"Batch imported/updated {len(content)} games into database.")
    except Exception as e:
        if conn and hasattr(conn, 'rollback'):
            conn.rollback()
        logger.error(f"Error in importContentToDatabase: {e}")
    finally:
        if conn:
            conn.close()

def getDatabaseStats():
    """
    Returns aggregated statistics from database for active (is_deleted = 0) games
    plus deleted_count and actionable_backlog.
    """
    stats = {
        "total_games": 0,
        "total_played": 0,
        "finished_count": 0,
        "favorite_count": 0,
        "unplayed_count": 0,
        "installed_count": 0,
        "uninstalled_count": 0,
        "deleted_count": 0,
        "actionable_backlog": 0,
        "completion_rate": 0.0
    }
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        
        cursor.execute(f"""
            SELECT 
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 THEN COALESCE(timesPlayed, 0) ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND finished = 1 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND favorite = 1 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND COALESCE(timesPlayed, 0) = 0 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND installed = 1 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND installed = 0 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 1 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND installed = 1 AND COALESCE(timesPlayed, 0) = 0 THEN 1 ELSE 0 END), 0)
            FROM {TABLE_NAME}
        """)
        row = cursor.fetchone()
        if row:
            stats["total_games"] = row[0] or 0
            stats["total_played"] = row[1] or 0
            stats["finished_count"] = row[2] or 0
            stats["favorite_count"] = row[3] or 0
            stats["unplayed_count"] = row[4] or 0
            stats["installed_count"] = row[5] or 0
            stats["uninstalled_count"] = row[6] or 0
            stats["deleted_count"] = row[7] or 0
            stats["actionable_backlog"] = row[8] or 0

        if stats["total_games"] > 0:
            stats["completion_rate"] = round((stats["finished_count"] / stats["total_games"]) * 100, 1)

        cursor.close()
    except Exception as e:
        logger.error(f"Error getting database stats: {e}")
    finally:
        if conn:
            conn.close()
    return stats

def getSourceSummary():
    """
    Returns per-source counts for active and logically deleted games,
    including a DOSBox sub-count for 'local'.
    """
    summary = []
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(f"""
            SELECT
                COALESCE(NULLIF(source, ''), 'local') AS src,
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 THEN 1 ELSE 0 END), 0) AS active,
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 1 THEN 1 ELSE 0 END), 0) AS deleted,
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND installed = 1 THEN 1 ELSE 0 END), 0) AS installed,
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND installed = 0 THEN 1 ELSE 0 END), 0) AS uninstalled,
                COALESCE(SUM(CASE WHEN COALESCE(is_deleted, 0) = 0 AND COALESCE(timesPlayed, 0) > 0 THEN 1 ELSE 0 END), 0) AS played
            FROM {TABLE_NAME}
            GROUP BY src
            ORDER BY active DESC, total DESC
        """)
        for row in cursor.fetchall():
            summary.append({
                "source": row[0],
                "total": row[1] or 0,
                "active": row[2] or 0,
                "deleted": row[3] or 0,
                "installed": row[4] or 0,
                "uninstalled": row[5] or 0,
                "played": row[6] or 0,
            })

        cursor.execute(
            f"SELECT COUNT(*) FROM {TABLE_NAME} "
            f"WHERE COALESCE(NULLIF(source, ''), 'local') = 'local' "
            f"AND COALESCE(is_deleted, 0) = 0 "
            f"AND LOWER(gameName) LIKE '%dosbox%'"
        )
        dosbox_active = (cursor.fetchone() or [0])[0] or 0
        for item in summary:
            if item["source"] == "local":
                item["dosbox_active"] = dosbox_active
        cursor.close()
    except Exception as e:
        logger.error(f"Error computing source summary: {e}")
    finally:
        if conn:
            conn.close()
    return summary


def getInstalledGamesSet():
    """Returns a set of all active gameNames where installed = 1."""
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(f"SELECT gameName FROM {TABLE_NAME} WHERE installed = 1 AND COALESCE(is_deleted, 0) = 0")
        return {r[0] for r in cursor.fetchall()}
    except Exception as e:
        logger.error(f"Error fetching installed games set: {e}")
        return set()
    finally:
        if conn:
            conn.close()

def getUninstalledGamesSet():
    """Returns a set of all active gameNames where installed = 0."""
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(f"SELECT gameName FROM {TABLE_NAME} WHERE installed = 0 AND COALESCE(is_deleted, 0) = 0")
        return {r[0] for r in cursor.fetchall()}
    except Exception as e:
        logger.error(f"Error fetching uninstalled games set: {e}")
        return set()
    finally:
        if conn:
            conn.close()

def getFavoriteGamesSet():
    """Returns a set of all active gameNames where favorite = 1."""
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(f"SELECT gameName FROM {TABLE_NAME} WHERE favorite = 1 AND COALESCE(is_deleted, 0) = 0")
        return {r[0] for r in cursor.fetchall()}
    except Exception as e:
        logger.error(f"Error fetching favorite games set: {e}")
        return set()
    finally:
        if conn:
            conn.close()

def getPlayedGamesSet():
    """Returns a set of all active gameNames where timesPlayed > 0."""
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(f"SELECT gameName FROM {TABLE_NAME} WHERE timesPlayed > 0 AND COALESCE(is_deleted, 0) = 0")
        return {r[0] for r in cursor.fetchall()}
    except Exception as e:
        logger.error(f"Error fetching played games set: {e}")
        return set()
    finally:
        if conn:
            conn.close()

def findGamesInfoBatch(gameNames):
    """
    Finds game rows for multiple games in a single query.
    Returns dict: {gameName: (id, gameName, timesPlayed, lastTimePlayed, finished, favorite, installed)}
    """
    if not gameNames:
        return {}
    clean_names = [g[0] if isinstance(g, (tuple, list)) else g for g in gameNames]
    ph = _get_placeholder()
    placeholders = ",".join([ph] * len(clean_names))
    sql = f"SELECT id, gameName, timesPlayed, lastTimePlayed, finished, favorite, installed FROM {TABLE_NAME} WHERE gameName IN ({placeholders})"
    conn = None
    results = {}
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(sql, tuple(clean_names))
        for row in cursor.fetchall():
            results[row[1]] = row
        cursor.close()
    except Exception as e:
        logger.error(f"Error querying batch game info: {e}")
    finally:
        if conn:
            conn.close()
    return results

def _build_games_where(searchQuery="", statusFilter="all", sourceFilter="all"):
    """Builds parameterized WHERE clause for active or logically deleted games."""
    ph = _get_placeholder()
    conditions = []
    params = []

    sf = (statusFilter or "all").strip().lower()
    is_deleted_view = sf in ("deleted", "removidos", "🗑️ removidos", "lixeira")

    if is_deleted_view:
        conditions.append("COALESCE(is_deleted, 0) = 1")
    else:
        conditions.append("COALESCE(is_deleted, 0) = 0")
        if sf in ("installed", "instalados", "instalado", "apenas instalados"):
            conditions.append("installed = 1")
        elif sf in ("uninstalled", "não instalados", "nao instalados", "desinstalados", "não instalado"):
            conditions.append("installed = 0")
        elif sf in ("unplayed", "não jogados", "nao jogados", "nao_jogados"):
            conditions.append("COALESCE(timesPlayed, 0) = 0")
        elif sf in ("backlog", "backlog acionável", "backlog acionavel"):
            conditions.append("installed = 1 AND COALESCE(timesPlayed, 0) = 0")
        elif sf in ("played", "jogados"):
            conditions.append("COALESCE(timesPlayed, 0) > 0")
        elif sf in ("finished", "zerados", "zerado"):
            conditions.append("finished = 1")
        elif sf in ("favorite", "favorites", "favoritos", "favorito", "⭐ favoritos"):
            conditions.append("favorite = 1")
        elif sf in ("playing", "jogando", "jogando agora"):
            conditions.append("COALESCE(play_status, 'backlog') = 'playing'")
        elif sf in ("paused", "pausado", "pausados"):
            conditions.append("COALESCE(play_status, 'backlog') = 'paused'")
        elif sf in ("dropped", "dropado", "dropados"):
            conditions.append("COALESCE(play_status, 'backlog') = 'dropped'")

    src = (sourceFilter or "all").strip().lower()
    if src in ("playnite",):
        conditions.append(f"source = {ph}")
        params.append("playnite")
    elif src in ("exodos", "exodos retrô", "exodos retro"):
        conditions.append(f"source = {ph}")
        params.append("exodos")
    elif src in ("link", "atalhos", "atalho", "desktop"):
        conditions.append(f"source = {ph}")
        params.append("link")
    elif src in ("local", "pastas locais", "pasta local"):
        conditions.append(f"source = {ph}")
        params.append("local")

    if searchQuery and searchQuery.strip():
        conditions.append(
            f"(gameName LIKE {ph} OR COALESCE(display_name, '') LIKE {ph} OR COALESCE(tags, '') LIKE {ph})"
        )
        term = f"%{searchQuery.strip()}%"
        params.extend([term, term, term])

    return (" WHERE " + " AND ".join(conditions)) if conditions else "", params, is_deleted_view


def countGamesList(searchQuery="", statusFilter="all", sourceFilter="all", filterText=None) -> int:
    """Returns total count of games matching filters."""
    if filterText is not None:
        searchQuery = filterText
    where_clause, params, _ = _build_games_where(searchQuery, statusFilter, sourceFilter)
    sql = f"SELECT COUNT(*) FROM {TABLE_NAME}{where_clause}"
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(sql, tuple(params))
        row = cursor.fetchone()
        cursor.close()
        return int(row[0]) if row else 0
    except Exception as e:
        logger.error(f"Error counting games list: {e}")
        return 0
    finally:
        if conn:
            conn.close()


def getGamesList(searchQuery="", statusFilter="all", limit=1000, offset=0, filterText=None, sourceFilter="all"):
    """
    Retrieves filtered games from database.
    Returns tuples:
      (id, gameName, timesPlayed, lastTimePlayed, finished, favorite, installed,
       source, deleted_at, deleted_reason, user_rating, play_status, tags)
    """
    if filterText is not None:
        searchQuery = filterText
    where_clause, params, is_deleted_view = _build_games_where(searchQuery, statusFilter, sourceFilter)
    order_clause = (
        "ORDER BY deleted_at DESC, timesPlayed DESC, gameName ASC"
        if is_deleted_view
        else "ORDER BY favorite DESC, timesPlayed ASC, gameName ASC"
    )
    sql = f"""
        SELECT id, gameName, timesPlayed, lastTimePlayed, finished, favorite, installed,
               COALESCE(source, 'local'), deleted_at, deleted_reason,
               COALESCE(user_rating, 0), COALESCE(play_status, 'backlog'), COALESCE(tags, '')
        FROM {TABLE_NAME}
        {where_clause}
        {order_clause}
        LIMIT {int(limit)} OFFSET {int(offset)}
    """

    try:
        with closing(opencon()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(sql, tuple(params))
            return cursor.fetchall()
    except Exception as e:
        logger.error(f"Error querying games list: {e}")
        return []


def getGamesByPlayStatus(play_status: str) -> set[str]:
    """Returns active gameNames matching the given play_status."""
    ph = _get_placeholder()
    try:
        with closing(opencon()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(
                f"SELECT gameName FROM {TABLE_NAME} "
                f"WHERE COALESCE(play_status, 'backlog') = {ph} AND COALESCE(is_deleted, 0) = 0",
                (str(play_status).strip().lower(),)
            )
            return {r[0] for r in cursor.fetchall()}
    except Exception as e:
        logger.error(f"Error fetching games by play_status '{play_status}': {e}")
        return set()


def setGameUserMeta(choosedGame, user_rating=None, play_status=None, tags=None) -> bool:
    """Updates personal rating (0-5), play_status, and freeform tags for a game."""
    if isinstance(choosedGame, (tuple, list)):
        choosedGame = choosedGame[0] if len(choosedGame) > 0 else ""
    if not choosedGame:
        return False
    ph = _get_placeholder()
    sets = []
    params = []
    if user_rating is not None:
        sets.append(f"user_rating = {ph}")
        params.append(max(0, min(5, int(user_rating))))
    if play_status is not None:
        sets.append(f"play_status = {ph}")
        params.append(str(play_status).strip().lower())
    if tags is not None:
        sets.append(f"tags = {ph}")
        params.append(str(tags).strip())
    if not sets:
        return False
    params.append(choosedGame)
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(f"UPDATE {TABLE_NAME} SET {', '.join(sets)} WHERE gameName = {ph}", tuple(params))
        ok = cursor.rowcount > 0
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        return ok
    except Exception as e:
        logger.error(f"Error updating user metadata for '{choosedGame}': {e}")
        return False
    finally:
        if conn:
            conn.close()


def getGameUserMeta(choosedGame) -> dict:
    """Returns {'user_rating': int, 'play_status': str, 'tags': str} for a game."""
    default = {"user_rating": 0, "play_status": "backlog", "tags": ""}
    if isinstance(choosedGame, (tuple, list)):
        choosedGame = choosedGame[0] if len(choosedGame) > 0 else ""
    if not choosedGame:
        return default
    ph = _get_placeholder()
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT COALESCE(user_rating, 0), COALESCE(play_status, 'backlog'), COALESCE(tags, '') "
            f"FROM {TABLE_NAME} WHERE gameName = {ph}",
            (choosedGame,)
        )
        row = cursor.fetchone()
        cursor.close()
        if row:
            return {"user_rating": int(row[0] or 0), "play_status": row[1] or "backlog", "tags": row[2] or ""}
        return default
    except Exception as e:
        logger.debug(f"Error fetching user metadata for '{choosedGame}': {e}")
        return default
    finally:
        if conn:
            conn.close()


def mergeLegacyShortcutDuplicates() -> dict:
    """
    Merges legacy 'link::...' rows that lack .lnk/.url extension into the matching
    '.lnk'/'.url' row (preserving max timesPlayed, lastTimePlayed, favorite, finished,
    user_rating, and non-empty tags). Legacy rows are soft-deleted with reason='duplicate_merged'.
    """
    result = {"merged_count": 0, "preserved_plays": 0}
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT id, gameName, COALESCE(timesPlayed, 0), lastTimePlayed, "
            f"COALESCE(finished, 0), COALESCE(favorite, 0), COALESCE(user_rating, 0), COALESCE(tags, '') "
            f"FROM {TABLE_NAME} WHERE LOWER(gameName) LIKE 'link::%' AND COALESCE(is_deleted, 0) = 0"
        )
        rows = cursor.fetchall()
        with_ext = {}
        without_ext = []
        for row in rows:
            gn_lower = row[1].lower()
            if gn_lower.endswith(".lnk") or gn_lower.endswith(".url"):
                base = gn_lower.rsplit(".", 1)[0]
                with_ext[base] = row
            else:
                without_ext.append(row)

        for leg in without_ext:
            leg_id, leg_name, leg_tp, leg_last, leg_fin, leg_fav, leg_rat, leg_tags = leg
            target = with_ext.get(leg_name.lower())
            if not target:
                continue
            tgt_id, _, tgt_tp, tgt_last, tgt_fin, tgt_fav, tgt_rat, tgt_tags = target
            new_tp = max(leg_tp, tgt_tp)
            new_last = max(filter(None, [leg_last, tgt_last]), default=None)
            new_fin = max(leg_fin, tgt_fin)
            new_fav = max(leg_fav, tgt_fav)
            new_rat = max(leg_rat, tgt_rat)
            merged_tags = ", ".join(sorted({t.strip() for t in (leg_tags + "," + tgt_tags).split(",") if t.strip()}))
            cursor.execute(
                f"UPDATE {TABLE_NAME} SET timesPlayed = ?, lastTimePlayed = ?, finished = ?, favorite = ?, "
                f"user_rating = ?, tags = ? WHERE id = ?",
                (new_tp, new_last, new_fin, new_fav, new_rat, merged_tags, tgt_id)
            )
            cursor.execute(
                f"UPDATE {TABLE_NAME} SET is_deleted = 1, deleted_at = CURRENT_TIMESTAMP, "
                f"deleted_reason = 'duplicate_merged' WHERE id = ?",
                (leg_id,)
            )
            result["merged_count"] += 1
            result["preserved_plays"] += leg_tp

        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
    except Exception as e:
        if conn and hasattr(conn, 'rollback'):
            conn.rollback()
        logger.error(f"Error merging legacy shortcut duplicates: {e}")
        result["error"] = str(e)
    finally:
        if conn:
            conn.close()
    return result


def listDatabaseBackups(backup_dir=None) -> list:
    """Returns list of available Games_backup_*.db files sorted newest first."""
    if not backup_dir:
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        backup_dir = os.path.join(project_dir, "saves_backup")
    if not os.path.isdir(backup_dir):
        return []
    files = []
    for f in os.listdir(backup_dir):
        if f.startswith("Games_backup_") and f.endswith(".db"):
            full = os.path.join(backup_dir, f)
            files.append((os.path.getmtime(full), full, f, os.path.getsize(full)))
    files.sort(key=lambda x: x[0], reverse=True)
    return [{"path": p, "name": n, "size_bytes": sz} for _, p, n, sz in files]


def restoreDatabaseBackup(backup_path: str) -> dict:
    """Safely restores Games.db from a backup file after creating a safety backup first."""
    if DBTYPE != "sqlite":
        return {"success": False, "error": "Restauração automática disponível apenas para SQLite."}
    if not backup_path or not os.path.isfile(backup_path):
        return {"success": False, "error": "Arquivo de backup não encontrado."}
    global _INTEGRITY_CHECKED
    try:
        safety_backup = backupDatabaseFile()
        dst_path = _resolve_sqlite_db_path(DATABASE)
        src_conn = sl.connect(backup_path)
        dst_conn = sl.connect(dst_path)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()
        _INTEGRITY_CHECKED = False
        return {"success": True, "safety_backup": safety_backup, "restored_from": backup_path}
    except Exception as e:
        logger.error(f"Error restoring database backup: {e}")
        return {"success": False, "error": str(e)}


def setGameInstalled(choosedGame, installed=1) -> bool:
    """Updates the installed flag for a game (used after install finishes)."""
    if isinstance(choosedGame, (tuple, list)):
        choosedGame = choosedGame[0] if len(choosedGame) > 0 else ""
    if not choosedGame:
        return False
    ph = _get_placeholder()
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(
            f"UPDATE {TABLE_NAME} SET installed = {ph}, last_seen_at = CURRENT_TIMESTAMP WHERE gameName = {ph}",
            (1 if installed else 0, choosedGame)
        )
        ok = cursor.rowcount > 0
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        return ok
    except Exception as e:
        logger.error(f"Error updating installed status for '{choosedGame}': {e}")
        return False
    finally:
        if conn:
            conn.close()


def softDeleteGames(gameNames, reason="manual") -> int:
    """Logically removes games (preserves timesPlayed, lastTimePlayed, favorite, finished)."""
    clean = [g[0] if isinstance(g, (tuple, list)) else g for g in (gameNames or []) if g]
    if not clean:
        return 0
    ph = _get_placeholder()
    conn = None
    affected = 0
    try:
        conn = opencon()
        cursor = conn.cursor()
        batch_size = 500
        for i in range(0, len(clean), batch_size):
            batch = clean[i:i + batch_size]
            placeholders = ",".join([ph] * len(batch))
            cursor.execute(
                f"UPDATE {TABLE_NAME} SET is_deleted = 1, deleted_at = CURRENT_TIMESTAMP, deleted_reason = {ph} "
                f"WHERE gameName IN ({placeholders}) AND COALESCE(is_deleted, 0) = 0",
                tuple([reason] + batch)
            )
            affected += cursor.rowcount or 0
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        logger.info(f"Soft-deleted {affected} games (reason={reason}).")
        return affected
    except Exception as e:
        if conn and hasattr(conn, 'rollback'):
            conn.rollback()
        logger.error(f"Error soft-deleting games: {e}")
        return 0
    finally:
        if conn:
            conn.close()


def softDeleteGame(gameName, reason="manual") -> bool:
    return softDeleteGames([gameName], reason=reason) > 0


def restoreGames(gameNames) -> int:
    """Restores logically deleted games back to active status."""
    clean = [g[0] if isinstance(g, (tuple, list)) else g for g in (gameNames or []) if g]
    if not clean:
        return 0
    ph = _get_placeholder()
    conn = None
    affected = 0
    try:
        conn = opencon()
        cursor = conn.cursor()
        batch_size = 500
        for i in range(0, len(clean), batch_size):
            batch = clean[i:i + batch_size]
            placeholders = ",".join([ph] * len(batch))
            cursor.execute(
                f"UPDATE {TABLE_NAME} SET is_deleted = 0, deleted_at = NULL, deleted_reason = NULL "
                f"WHERE gameName IN ({placeholders})",
                tuple(batch)
            )
            affected += cursor.rowcount or 0
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        logger.info(f"Restored {affected} logically deleted games.")
        return affected
    except Exception as e:
        if conn and hasattr(conn, 'rollback'):
            conn.rollback()
        logger.error(f"Error restoring games: {e}")
        return 0
    finally:
        if conn:
            conn.close()


def restoreGame(gameName) -> bool:
    return restoreGames([gameName]) > 0


def hardDeleteGames(gameNames) -> int:
    """Physically deletes games from GamesChoosed permanently."""
    clean = [g[0] if isinstance(g, (tuple, list)) else g for g in (gameNames or []) if g]
    if not clean:
        return 0
    ph = _get_placeholder()
    conn = None
    affected = 0
    try:
        conn = opencon()
        cursor = conn.cursor()
        batch_size = 500
        for i in range(0, len(clean), batch_size):
            batch = clean[i:i + batch_size]
            placeholders = ",".join([ph] * len(batch))
            cursor.execute(
                f"DELETE FROM {TABLE_NAME} WHERE gameName IN ({placeholders})",
                tuple(batch)
            )
            affected += cursor.rowcount or 0
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        logger.info(f"Physically deleted {affected} games.")
        return affected
    except Exception as e:
        if conn and hasattr(conn, 'rollback'):
            conn.rollback()
        logger.error(f"Error physically deleting games: {e}")
        return 0
    finally:
        if conn:
            conn.close()


def hardDeleteGame(gameName) -> bool:
    return hardDeleteGames([gameName]) > 0


def cleanDeletedWithoutHistory() -> int:
    """Physically removes logically deleted rows that have no play/favorite/finished history."""
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(
            f"DELETE FROM {TABLE_NAME} "
            f"WHERE COALESCE(is_deleted, 0) = 1 "
            f"AND COALESCE(timesPlayed, 0) = 0 "
            f"AND COALESCE(finished, 0) = 0 "
            f"AND COALESCE(favorite, 0) = 0"
        )
        removed = cursor.rowcount or 0
        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()
        logger.info(f"Physically cleaned {removed} logically deleted games with no history.")
        return removed
    except Exception as e:
        if conn and hasattr(conn, 'rollback'):
            conn.rollback()
        logger.error(f"Error cleaning deleted games without history: {e}")
        return 0
    finally:
        if conn:
            conn.close()


def backupDatabaseFile(backup_dir=None) -> str:
    """Creates a safe online SQLite backup copy in saves_backup/. Returns backup path or ''."""
    if DBTYPE != "sqlite":
        return ""
    import datetime
    src_path = _resolve_sqlite_db_path(DATABASE)
    if not os.path.isfile(src_path):
        return ""
    if not backup_dir:
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        backup_dir = os.path.join(project_dir, "saves_backup")
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dst_path = os.path.join(backup_dir, f"Games_backup_{ts}.db")
    src_conn = sl.connect(src_path)
    dst_conn = sl.connect(dst_path)
    try:
        src_conn.backup(dst_conn)
        return dst_path
    finally:
        dst_conn.close()
        src_conn.close()


def _normalize_scanned_items(scanned_items):
    dedup = {}
    for item in scanned_items or []:
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            name, is_inst = str(item[0]), 1 if item[1] else 0
        else:
            name, is_inst = str(item), 1
        if not name:
            continue
        key = name.lower()
        if key not in dedup or (is_inst == 1 and dedup[key][1] == 0):
            dedup[key] = (name, is_inst)
    return dedup


def previewRebuildFromSources(scanned_items) -> dict:
    """Dry-run analysis comparing scanned sources against current GamesChoosed."""
    dedup = _normalize_scanned_items(scanned_items)
    summary = {
        "scanned_total": len(dedup),
        "new_count": 0,
        "updated_count": 0,
        "restored_count": 0,
        "soft_delete_count": 0,
        "preserved_history_count": 0,
        "already_deleted_count": 0,
    }
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT gameName, COALESCE(timesPlayed, 0), COALESCE(finished, 0), COALESCE(favorite, 0), COALESCE(is_deleted, 0) "
            f"FROM {TABLE_NAME}"
        )
        existing = {}
        for gn, tp, fin, fav, is_del in cursor.fetchall():
            existing[gn.lower()] = (tp, fin, fav, is_del)
        cursor.close()

        for key in dedup:
            if key not in existing:
                summary["new_count"] += 1
            else:
                _, _, _, is_del = existing[key]
                if is_del:
                    summary["restored_count"] += 1
                else:
                    summary["updated_count"] += 1

        for key, (tp, fin, fav, is_del) in existing.items():
            if key not in dedup:
                if is_del:
                    summary["already_deleted_count"] += 1
                else:
                    summary["soft_delete_count"] += 1
                    if tp > 0 or fin > 0 or fav > 0:
                        summary["preserved_history_count"] += 1
    except Exception as e:
        logger.error(f"Error previewing database rebuild: {e}")
    finally:
        if conn:
            conn.close()
    return summary


def rebuildDatabaseFromSources(scanned_items, create_backup=True, vacuum=True) -> dict:
    """
    Safely rebuilds/reconciles GamesChoosed from all scanned sources:
    1. Creates an automatic online SQLite backup (optional, default True).
    2. Inserts new games, updates existing games, restores reappearing soft-deleted games.
    3. Marks active games missing from all sources as is_deleted = 1 (deleted_reason='source_missing')
       preserving ALL execution history, favorites, and finished flags.
    4. Runs VACUUM + ANALYZE to compact and reorganize the database.
    """
    backup_path = ""
    if create_backup and DBTYPE == "sqlite":
        try:
            backup_path = backupDatabaseFile()
        except Exception as be:
            logger.warning(f"Could not create pre-rebuild backup: {be}")

    dedup = _normalize_scanned_items(scanned_items)
    result = {
        "backup_path": backup_path,
        "scanned_total": len(dedup),
        "new_count": 0,
        "updated_count": 0,
        "restored_count": 0,
        "soft_delete_count": 0,
        "preserved_history_count": 0,
    }
    conn = None
    try:
        conn = opencon()
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT id, gameName, COALESCE(timesPlayed, 0), COALESCE(finished, 0), COALESCE(favorite, 0), COALESCE(is_deleted, 0) "
            f"FROM {TABLE_NAME}"
        )
        existing = {}
        for rid, gn, tp, fin, fav, is_del in cursor.fetchall():
            existing[gn.lower()] = (rid, gn, tp, fin, fav, is_del)

        inserts = []
        updates = []
        for key, (name, is_inst) in dedup.items():
            src = _detect_source(name)
            dname = _clean_display_name_db(name)
            if key not in existing:
                inserts.append((name, is_inst, src, dname))
                result["new_count"] += 1
            else:
                rid, _, _, _, _, is_del = existing[key]
                updates.append((is_inst, src, dname, rid))
                if is_del:
                    result["restored_count"] += 1
                else:
                    result["updated_count"] += 1

        soft_delete_ids = []
        for key, (rid, _, tp, fin, fav, is_del) in existing.items():
            if key not in dedup and not is_del:
                soft_delete_ids.append(rid)
                result["soft_delete_count"] += 1
                if tp > 0 or fin > 0 or fav > 0:
                    result["preserved_history_count"] += 1

        if inserts:
            cursor.executemany(
                f"INSERT OR IGNORE INTO {TABLE_NAME} "
                f"(gameName, timesPlayed, finished, lastTimePlayed, favorite, installed, source, display_name, is_deleted, last_seen_at) "
                f"VALUES (?, 0, 0, NULL, 0, ?, ?, ?, 0, CURRENT_TIMESTAMP)",
                inserts
            )

        if updates:
            cursor.executemany(
                f"UPDATE {TABLE_NAME} "
                f"SET installed = ?, source = ?, display_name = ?, "
                f"is_deleted = 0, deleted_at = NULL, deleted_reason = NULL, last_seen_at = CURRENT_TIMESTAMP "
                f"WHERE id = ?",
                updates
            )

        if soft_delete_ids:
            ph = _get_placeholder()
            batch_size = 500
            for i in range(0, len(soft_delete_ids), batch_size):
                batch = soft_delete_ids[i:i + batch_size]
                placeholders = ",".join([ph] * len(batch))
                cursor.execute(
                    f"UPDATE {TABLE_NAME} "
                    f"SET is_deleted = 1, deleted_at = CURRENT_TIMESTAMP, deleted_reason = 'source_missing' "
                    f"WHERE id IN ({placeholders})",
                    tuple(batch)
                )

        if hasattr(conn, 'commit'):
            conn.commit()
        cursor.close()

        if vacuum and DBTYPE == "sqlite":
            try:
                conn.execute("ANALYZE;")
                conn.execute("VACUUM;")
            except Exception as ve:
                logger.warning(f"VACUUM/ANALYZE warning: {ve}")

        logger.info(f"Database rebuild completed: {result}")
    except Exception as e:
        if conn and hasattr(conn, 'rollback'):
            conn.rollback()
        logger.error(f"Error rebuilding database: {e}")
        result["error"] = str(e)
    finally:
        if conn:
            conn.close()
    return result

def cleanOrphanGames(con, config, check_installed_func=None, progress_callback=None):
    """
    Marks games that are no longer installed/present as installed = 0 (NON-DESTRUCTIVE CLEANUP).
    Does NOT delete database records, preserving play counts, last played timestamps, and favorites.
    Calls check_installed_func(game_name) -> (is_installed, folder_not_empty, warning_message)
    Returns:
        dict with keys: 'total_checked', 'uninstalled_count', 'warnings_not_empty'
    """
    summary = {
        "total_checked": 0,
        "uninstalled_count": 0,
        "removed_count": 0,
        "warnings_not_empty": []
    }
    
    conn = con if con is not None else opencon()
    should_close = con is None

    try:
        cursor = conn.cursor()
        cursor.execute(f"SELECT id, gameName FROM {TABLE_NAME}")
        rows = cursor.fetchall()
        total_rows = len(rows)
        summary["total_checked"] = total_rows

        ids_to_mark_uninstalled = []
        for idx, row in enumerate(rows):
            record_id, game_name = row[0], row[1]
            try:
                is_installed, folder_not_empty, warning_msg = check_installed_func(game_name)
                if not is_installed:
                    ids_to_mark_uninstalled.append(record_id)
                    if folder_not_empty and warning_msg:
                        summary["warnings_not_empty"].append(warning_msg)
            except Exception as ex:
                logger.warning(f"Error checking status of '{game_name}': {ex}")

            if progress_callback and (idx % 200 == 0 or idx == total_rows - 1):
                progress_callback(idx + 1, total_rows)

        # Mark uninstalled records in batches (UPDATE instead of DELETE!)
        if ids_to_mark_uninstalled:
            ph = _get_placeholder()
            batch_size = 500
            for i in range(0, len(ids_to_mark_uninstalled), batch_size):
                batch = ids_to_mark_uninstalled[i:i + batch_size]
                placeholders = ",".join([ph] * len(batch))
                upd_sql = f"UPDATE {TABLE_NAME} SET installed = 0 WHERE id IN ({placeholders})"
                cursor.execute(upd_sql, tuple(batch))
            
            if hasattr(conn, 'commit'):
                conn.commit()

        summary["uninstalled_count"] = len(ids_to_mark_uninstalled)
        summary["removed_count"] = len(ids_to_mark_uninstalled)  # For backwards compatibility with callers
        cursor.close()
        logger.info(f"Marked {summary['uninstalled_count']} uninstalled games in database (records preserved).")
    except Exception as e:
        if conn and hasattr(conn, 'rollback'):
            conn.rollback()
        logger.error(f"Error marking uninstalled games in database: {e}")
    finally:
        if should_close and conn:
            conn.close()
            
    return summary

def syncGotyGames(userGamesList=None):
    """Initializes and syncs the GotyGames table with current installed games."""
    from aesgard.goty import initGotyDatabase
    conn = None
    try:
        conn = opencon()
        initGotyDatabase(conn, userGamesList=userGamesList)
    except Exception as e:
        logger.error(f"Error syncing GOTY games: {e}")
    finally:
        if conn:
            conn.close()

def getRandomGoty():
    """Gets a random Game of the Year from the database."""
    from aesgard.goty import getRandomGoty as fetchRandomGoty
    conn = None
    try:
        conn = opencon()
        return fetchRandomGoty(conn)
    except Exception as e:
        logger.error(f"Error fetching random GOTY: {e}")
        return None
    finally:
        if conn:
            conn.close()

def getAllGotys():
    """Gets all Game of the Year entries from the database."""
    from aesgard.goty import getAllGotys as fetchAllGotys
    conn = None
    try:
        conn = opencon()
        return fetchAllGotys(conn)
    except Exception as e:
        logger.error(f"Error fetching all GOTYs: {e}")
        return []
    finally:
        if conn:
            conn.close()

