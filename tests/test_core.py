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

    def test_privacy_redaction_and_obs_detection(self):
        import socket
        from unittest.mock import patch, MagicMock
        from aesgard.privacy import redact_sensitive_text, safe_display_filename, is_obs_running

        user = os.environ.get("USERNAME") or "testuser"
        host = socket.gethostname()
        raw = f"Error at C:\\Users\\{user}\\Desktop\\secret.txt on {host} ip=192.168.1.15 email=me@example.com token=oauth:abc123"
        red = redact_sensitive_text(raw, redact_paths=True)
        self.assertNotIn(user.lower(), red.lower())
        self.assertNotIn(host.lower(), red.lower())
        self.assertNotIn("192.168.1.15", red)
        self.assertNotIn("me@example.com", red)
        self.assertNotIn("abc123", red)
        self.assertEqual(safe_display_filename(r"C:\Users\alice\backups\save.zip"), "save.zip")

        mock_res = MagicMock(returncode=0, stdout='"obs64.exe","1234","Console","1","200,000 K"\n')
        with patch("aesgard.privacy.os.name", "nt"), patch("aesgard.privacy.subprocess.run", return_value=mock_res):
            self.assertTrue(is_obs_running())
        mock_off = MagicMock(returncode=0, stdout='"explorer.exe","1234","Console","1","100,000 K"\n')
        with patch("aesgard.privacy.os.name", "nt"), patch("aesgard.privacy.subprocess.run", return_value=mock_off):
            self.assertFalse(is_obs_running())

    def test_gamepad_profile_and_scancodes(self):
        from aesgard.gamepad_mapper import (
            KEY_SCANCODES, DEFAULT_BUTTON_MAP, load_gamepad_profile, save_gamepad_profile
        )
        for key in ("UP", "DOWN", "LEFT", "RIGHT", "CTRL", "ALT", "SPACE", "ENTER", "ESC"):
            self.assertIn(key, KEY_SCANCODES)
            self.assertGreater(KEY_SCANCODES[key][0], 0)
        with tempfile.TemporaryDirectory(prefix="crg_gp_") as td:
            p = os.path.join(td, "gamepad_profile.json")
            custom = dict(DEFAULT_BUTTON_MAP)
            custom["0"] = "SPACE"
            self.assertTrue(save_gamepad_profile(custom, deadzone=0.45, path=p))
            loaded = load_gamepad_profile(path=p)
            self.assertEqual(loaded["buttons"]["0"], "SPACE")
            self.assertAlmostEqual(loaded["deadzone"], 0.45)

    def test_window_focus_disabled_and_safe(self):
        from unittest.mock import patch
        from aesgard.window_focus import bring_new_game_window_to_front
        # Disabled when timeout == 0
        self.assertIsNone(bring_new_game_window_to_front("TestGame", timeout_seconds=0))
        # Handles errors cleanly without raising
        with patch("aesgard.window_focus.os.name", "nt"), patch("aesgard.window_focus._list_visible_hwnds", side_effect=RuntimeError("boom")):
            t = bring_new_game_window_to_front("TestGame", before_hwnds=set(), timeout_seconds=0.5, poll_interval=0.05)
            self.assertIsNotNone(t)
            t.join(timeout=2.0)
            self.assertFalse(t.is_alive())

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


class TestExtendedModules(unittest.TestCase):
    def test_i18n_parity_and_pastel_transform(self):
        import json
        from aesgard.i18n import set_language, t, transform_qss_to_pastel_light

        with open("locales/pt_BR.json", encoding="utf-8") as f:
            pt = json.load(f)
        with open("locales/en_US.json", encoding="utf-8") as f:
            en = json.load(f)
        self.assertEqual(set(pt.keys()), set(en.keys()))

        set_language("en-US")
        self.assertEqual(t("nav.live_tools"), "🎥 Stream Tools")
        set_language("pt-BR")
        self.assertEqual(t("nav.live_tools"), "🎥 Ferramentas de Live")

        qss = "QWidget { background-color: #0b1420; color: #f0f6fc; padding: 8px; }"
        light = transform_qss_to_pastel_light(qss)
        self.assertIn("padding: 8px", light)
        self.assertNotIn("#0b1420", light.lower())

    def test_wolf3d_detail_clamping(self):
        from aesgard.wolf3d import set_wolf_3d_detail, get_wolf_3d_detail

        set_wolf_3d_detail(99)
        self.assertEqual(get_wolf_3d_detail(), 3)
        set_wolf_3d_detail(-5)
        self.assertEqual(get_wolf_3d_detail(), 1)
        set_wolf_3d_detail(2)
        self.assertEqual(get_wolf_3d_detail(), 2)

    def test_launchbox_helpers(self):
        from aesgard.launchbox import _sanitize_lb_filename, _strip_variant_suffix

        self.assertEqual(_sanitize_lb_filename("Crusader: No Remorse"), "crusader_ no remorse")
        self.assertEqual(_strip_variant_suffix("MegaRace-01"), "megarace")
        self.assertEqual(_strip_variant_suffix("Doom"), "doom")

    def test_live_features_poll_and_challenges(self):
        from aesgard.live_features import NIGHT_CHALLENGES, launch_poll_from_candidates

        self.assertGreaterEqual(len(NIGHT_CHALLENGES), 5)
        opts = launch_poll_from_candidates(["GameA", "GameB", "GameC", "GameD"])
        self.assertEqual(len(opts), 3)

    def test_exodos_generic_bat_ignored(self):
        from aesgard.gameutil import geteXoDOSGameDetails

        with tempfile.TemporaryDirectory() as tmp:
            game_dir = os.path.join(tmp, "CrusRemo")
            os.makedirs(game_dir)
            for fn in ("install.bat", "run.bat", "network.bat"):
                with open(os.path.join(game_dir, fn), "w", encoding="utf-8") as f:
                    f.write("@echo off\n")
            bat, title = geteXoDOSGameDetails(game_dir)
            self.assertIsNotNone(bat)
            self.assertEqual(title, "CrusRemo")

    def test_gamepad_per_game_profile_roundtrip(self):
        from aesgard import gamepad_mapper as gm

        orig_path = gm._GAME_PROFILES_PATH
        with tempfile.TemporaryDirectory() as tmp:
            gm._GAME_PROFILES_PATH = os.path.join(tmp, "gamepad_profiles.json")
            try:
                ok = gm.save_profile_for_game("exodos:G:/Doom", {"0": "CTRL", "1": "SPACE"})
                self.assertTrue(ok)
                loaded = gm.load_profile_for_game("exodos:G:/Doom")
                self.assertEqual(loaded, {"0": "CTRL", "1": "SPACE"})
                self.assertIsNone(gm.load_profile_for_game("exodos:G:/Unknown"))
            finally:
                gm._GAME_PROFILES_PATH = orig_path


if __name__ == "__main__":
    unittest.main()
