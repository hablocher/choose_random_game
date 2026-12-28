# -*- coding: utf-8 -*-
"""
Canino Gaming - Ponto de Entrada Principal.
Inspirado na obra Caninos Brancos (White Fang) de Jack London.
Agrega jogos de pastas locais, atalhos, eXoDOS (instalados) e Playnite.
Inicia o Painel Selvagem do Canino Gaming.
"""
import sys
import logging

from aesgard.gameutil import scanAllSources, chooseGame
from aesgard.util import writeListToFile, LogException
from aesgard.database import init as databaseInit, importContentToDatabase, syncGotyGames
from aesgard.ui import showChoosedGame
from aesgard.config import Config

logging.basicConfig(
    level=logging.INFO,
    format='[%(levelname)s] %(asctime)s - %(name)s: %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger("canino_gaming")

def run(argv):
    config = Config()
    config.read_config(argv)
    
    # 1. Initialize Database
    try:
        databaseInit(
            config.DatabaseServer, 
            config.DatabaseUser, 
            config.DatabasePassword, 
            config.DatabaseName, 
            config.DatabaseType,
            table_name=config.DatabaseTableName
        )
    except Exception as e:
        LogException("Error initializing database!", e)
        return
        
    # 2. Unified scan of ALL active sources (Playnite, Local folders, Shortcuts, eXoDOS)
    scanned_items = scanAllSources(
        config=config,
        includeUninstalled=(not getattr(config, 'playniteOnlyInstalled', True))
    )
    content = [entry for entry, _ in scanned_items]
    logger.info(f"Unified source scan found {len(content)} games.")

    if not content:
        print("No games found! Please check your choose_random_game.ini configuration.")
        return

    # 3. Write debug lists to disk if configured
    if config.createFiles:
        writeListToFile(config.pathToSave + config.gamesFoundFileName, content)
        
    # 4. Batch import games to database with accurate installation status
    if config.importContentToDatabase:
        importContentToDatabase(scanned_items)

    # 7. Initial random selection
    choosedGame = chooseGame(content, sampleSize=config.randomSampleSize)
        
    print("==================================================")
    print(f"🐺 CANINO GAMING • {len(content)} presas no território!")
    print(f"PRESA ESCOLHIDA ----------> {choosedGame} <----------")
    print("==================================================")

    # 8. Sync GOTY collection with user's library
    try:
        syncGotyGames(content)
    except Exception as e:
        logger.warning(f"Error syncing GOTY database: {e}")

    # 9. Display Modern Gaming Dashboard (with crash log + fallback to Tkinter if needed)
    try:
        from aesgard.dashboard import showDashboard
        showDashboard(choosedGame, [], content, config)
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        logger.error(f"Could not start PyQt6 Dashboard, using fallback UI: {e}")
        try:
            os.makedirs("logs", exist_ok=True)
            crash_path = os.path.join("logs", "crash.log")
            from aesgard.privacy import redact_sensitive_text
            with open(crash_path, "a", encoding="utf-8") as cf:
                cf.write(f"\n=== CRASH ===\n{redact_sensitive_text(tb, redact_paths=True)}\n")
            logger.error(f"Full crash traceback saved to {crash_path}")
        except Exception:
            pass
        showChoosedGame(choosedGame, [], content=content)

if __name__ == '__main__':
    run(sys.argv)
