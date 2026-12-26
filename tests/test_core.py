# -*- coding: utf-8 -*-
"""
Core automated test suite for Canino Gaming.
Always runs against an isolated temporary SQLite database.
"""
import os
import sqlite3
import tempfile
import unittest

import aesgard.database as db
from aesgard.goty import extractEntryGameTitle, isGotyInstalledInLibrary
from aesgard.hltb import clean_title_for_hltb
from aesgard.gameutil import resolveGameFolder


class TestCoreDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory(prefix="crg_unit_")
        self.db_path = os.path.join(self.tmp_dir.name, "Games.db")
        db.init("", "", "", self.db_path, "sqlite")

        # Seed sample games across sources
        db.importContentToDatabase([
            ("playnite:Hollow Knight:abc-111", 1),
            ("playnite:Portal:abc-222", 0),
            ("exodos:G:/eXoDOS_Lite/eXo/eXoDOS/Doom", 1),
            ("link::C:/Desktop/TestGame", 1),
            ("link::C:/Desktop/TestGame.lnk", 1),
            ("d:/jogos/dosbox_quake", 1),
        ])
        db.insertGameInfo("link::C:/Desktop/TestGame")  # 1 play on legacy entry

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_soft_delete_restore_and_clean(self):
        self.assertTrue(db.softDeleteGame("playnite:Portal:abc-222", reason="manual"))
        self.assertTrue(db.softDeleteGame("link::C:/Desktop/TestGame", reason="manual"))
        self.assertEqual(db.countGamesList(statusFilter="deleted"), 2)

        # Clean without history removes only Portal (0 plays)
        removed = db.cleanDeletedWithoutHistory()
        self.assertEqual(removed, 1)
        self.assertEqual(db.countGamesList(statusFilter="deleted"), 1)

        # Restore TestGame
        self.assertTrue(db.restoreGame("link::C:/Desktop/TestGame"))
        self.assertEqual(db.countGamesList(statusFilter="deleted"), 0)

    def test_user_rating_status_and_tags(self):
        target = "playnite:Hollow Knight:abc-111"
        self.assertTrue(db.setGameUserMeta(target, user_rating=5, play_status="playing", tags="metroidvania, live"))
        meta = db.getGameUserMeta(target)
        self.assertEqual(meta["user_rating"], 5)
        self.assertEqual(meta["play_status"], "playing")
        self.assertEqual(meta["tags"], "metroidvania, live")
        # Filter by play_status & search by tag
        self.assertIn(target, db.getGamesByPlayStatus("playing"))
        rows = db.getGamesList(searchQuery="metroidvania", statusFilter="playing")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][10], 5)
        self.assertEqual(rows[0][11], "playing")
        self.assertEqual(rows[0][12], "metroidvania, live")

    def test_merge_legacy_shortcut_duplicates(self):
        res = db.mergeLegacyShortcutDuplicates()
        self.assertEqual(res["merged_count"], 1)
        self.assertEqual(res["preserved_plays"], 1)
        info = db.findGameInfo("link::C:/Desktop/TestGame.lnk")
        self.assertEqual(info[2], 1)  # play count preserved!
        self.assertEqual(db.countGamesList(statusFilter="deleted"), 1)

    def test_source_summary(self):
        summary = db.getSourceSummary()
        sources = {s["source"]: s for s in summary}
        self.assertEqual(sources["playnite"]["active"], 2)
        self.assertEqual(sources["exodos"]["active"], 1)
        self.assertEqual(sources["local"]["dosbox_active"], 1)

    def test_rebuild_preserves_history(self):
        items = [("playnite:Hollow Knight:abc-111", 1), ("playnite:NewGame:xyz-999", 1)]
        prev = db.previewRebuildFromSources(items)
        self.assertEqual(prev["new_count"], 1)
        self.assertEqual(prev["preserved_history_count"], 1)
        res = db.rebuildDatabaseFromSources(items, create_backup=False, vacuum=False)
        self.assertEqual(res["new_count"], 1)
        stats = db.getDatabaseStats()
        self.assertEqual(stats["total_games"], 2)
        self.assertEqual(stats["deleted_count"], 5)

    def test_backup_and_restore(self):
        bkp_dir = os.path.join(self.tmp_dir.name, "backups")
        bkp = db.backupDatabaseFile(backup_dir=bkp_dir)
        self.assertTrue(os.path.isfile(bkp))
        listed = db.listDatabaseBackups(backup_dir=bkp_dir)
        self.assertEqual(len(listed), 1)
        # Mutate DB, then restore
        db.hardDeleteGame("playnite:Hollow Knight:abc-111")
        self.assertIsNone(db.findGameInfo("playnite:Hollow Knight:abc-111"))
        res = db.restoreDatabaseBackup(bkp)
        self.assertTrue(res["success"])
        self.assertIsNotNone(db.findGameInfo("playnite:Hollow Knight:abc-111"))


class TestHelpers(unittest.TestCase):
    def test_goty_playnite_priority(self):
        self.assertEqual(
            extractEntryGameTitle("playnite:The Witcher 3: Wild Hunt:guid-123"),
            "The Witcher 3: Wild Hunt"
        )
        ok, entry = isGotyInstalledInLibrary(
            "Hollow Knight",
            ["d:/jogos/hollow knight", "link::C:/Desktop/Hollow Knight.lnk", "playnite:Hollow Knight:abc-1"]
        )
        self.assertTrue(ok)
        self.assertTrue(entry.startswith("playnite:"))

    def test_clean_title_for_hltb(self):
        self.assertEqual(
            clean_title_for_hltb("Legacy of Kain™ Soul Reaver 1&2 Remastered (USA)"),
            "Legacy of Kain Soul Reaver 1&2"
        )

    def test_resolve_game_folder(self):
        self.assertEqual(resolveGameFolder(os.getcwd()), os.getcwd())
        self.assertEqual(resolveGameFolder("Z:/__nonexistent_dir__"), "")

    def test_preindexed_matcher_and_halls(self):
        from unittest.mock import patch
        from aesgard.goty import buildLibraryMatchIndex, matchGameInIndex
        from aesgard.metacritic import initMetacriticDatabase, getAllMetacriticGames
        from aesgard.gamesranked import syncGamesRankedFromWeb, getAllGamesRanked
        from aesgard.ranking_halls import sync_hall_from_web, get_hall_games

        lib = [
            "d:/jogos/hollow knight",
            "playnite:Hollow Knight:abc-1",
            "playnite:Baldur's Gate 3:abc-2",
        ]
        idx = buildLibraryMatchIndex(lib)
        ok, entry = matchGameInIndex("Hollow Knight", idx)
        self.assertTrue(ok)
        self.assertEqual(entry, "playnite:Hollow Knight:abc-1")

        with tempfile.TemporaryDirectory(prefix="crg_hall_") as td:
            conn = sqlite3.connect(os.path.join(td, "test.db"))
            initMetacriticDatabase(conn, lib)
            inst_mc = getAllMetacriticGames(conn, only_installed=True)
            self.assertGreaterEqual(len(inst_mc), 2)

            with patch("aesgard.gamesranked.fetchGamesRankedFromWeb", return_value=[
                {"rank": 1, "title": "Baldur's Gate 3", "developer": "Larian", "genre": "RPG", "score": 97.1, "rating": "96%", "platforms": "Steam"}
            ]):
                res = syncGamesRankedFromWeb(conn, lib)
                self.assertTrue(res["success"])
                self.assertEqual(res["installed"], 1)
                self.assertEqual(len(getAllGamesRanked(conn, only_installed=True)), 1)

            with patch("aesgard.ranking_halls.fetch_opencritic_year", return_value=[
                {"year": 2024, "rank": 1, "title": "Hollow Knight", "score": "90", "extra": "OpenCritic"}
            ]):
                r_oc = sync_hall_from_web(conn, "opencritic", 2024, lib)
                self.assertTrue(r_oc["success"])
                self.assertEqual(r_oc["installed"], 1)
                self.assertEqual(len(get_hall_games(conn, "opencritic", year=2024, only_installed=True)), 1)
            conn.close()


if __name__ == "__main__":
    unittest.main()
