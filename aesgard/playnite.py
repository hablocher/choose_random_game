# -*- coding: utf-8 -*-
"""
Playnite integration module for Choose Random Game.
Supports reading games from Playnite and launching them via the playnite:// URI protocol.
"""
import os
import json
import logging
import webbrowser

logger = logging.getLogger(__name__)
PLAYNITE_PREFIX = "playnite:"

def getDefaultPlaynitePath():
    """Detect default Playnite installation/library paths."""
    candidates = [
        r"%LOCALAPPDATA%\Playnite",
        os.path.expandvars(r"%APPDATA%\Playnite"),
        os.path.expandvars(r"%LOCALAPPDATA%\Playnite"),
        r"C:\Program Files\Playnite",
        r"C:\Program Files (x86)\Playnite",
    ]
    for path in candidates:
        if os.path.exists(path) and (
            os.path.exists(os.path.join(path, "library")) or 
            os.path.exists(os.path.join(path, "Playnite.DesktopApp.exe"))
        ):
            return path
    return ""

def loadPlayniteGames(playnitePath, onlyInstalled=True, exportJsonPath=None):
    """
    Loads Playnite games. 
    Checks for an exported JSON file first (fastest and immune to file locks).
    Falls back to checking the export in the project folder or Playnite library directory.
    
    Returns a list of dicts: [{'id': ..., 'name': ..., 'cover': ..., 'is_installed': ...}]
    """
    games = []
    
    # 1. Look for pre-exported JSON in project directory or specified path
    potential_json_paths = []
    if exportJsonPath and os.path.exists(exportJsonPath):
        potential_json_paths.append(exportJsonPath)
        
    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    potential_json_paths.extend([
        os.path.join(project_dir, "playnite_games.json"),
        os.path.join(playnitePath, "playnite_games.json") if playnitePath else "",
        os.path.join(playnitePath, "library", "playnite_games.json") if playnitePath else "",
    ])
    
    loaded_from_json = False
    for json_file in potential_json_paths:
        if json_file and os.path.exists(json_file):
            try:
                with open(json_file, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                    for item in data:
                        is_installed = item.get("IsInstalled", item.get("is_installed", True))
                        if onlyInstalled and not is_installed:
                            continue
                        games.append({
                            "id": item.get("Id", item.get("id", "")),
                            "name": item.get("Name", item.get("name", "Unknown")),
                            "cover": item.get("CoverImage", item.get("cover", "")),
                            "icon": item.get("Icon", item.get("icon", "")),
                            "is_installed": is_installed,
                            "platform": item.get("Platform", item.get("platform", "")),
                            "source": item.get("Source", item.get("source", "Playnite")),
                        })
                    if games:
                        logger.info(f"Loaded {len(games)} games from Playnite export: {json_file}")
                        loaded_from_json = True
                        break
            except Exception as e:
                logger.warning(f"Error reading Playnite JSON export ({json_file}): {e}")

    # 2. If no games loaded, attempt auto-export from Playnite LiteDB
    if not games and playnitePath:
        target_json = os.path.join(project_dir, "playnite_games.json")
        res = exportPlayniteLibrary(playnitePath=playnitePath, outputFile=target_json, onlyInstalled=onlyInstalled)
        if res.get("success") and os.path.exists(target_json):
            try:
                with open(target_json, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                    for item in data:
                        is_installed = item.get("IsInstalled", item.get("is_installed", True))
                        if onlyInstalled and not is_installed:
                            continue
                        games.append({
                            "id": item.get("Id", item.get("id", "")),
                            "name": item.get("Name", item.get("name", "Unknown")),
                            "cover": item.get("CoverImage", item.get("cover", "")),
                            "icon": item.get("Icon", item.get("icon", "")),
                            "is_installed": is_installed,
                            "platform": item.get("Platform", item.get("platform", "")),
                            "source": item.get("Source", item.get("source", "Playnite")),
                        })
                    logger.info(f"Auto-export loaded {len(games)} games from Playnite.")
            except Exception as se:
                logger.warning(f"Failed to read auto-exported Playnite JSON: {se}")

    return games

def exportPlayniteLibrary(playnitePath=None, outputFile=None, onlyInstalled=False, timeout=120) -> dict:
    """
    Executes the Playnite library export via export_playnite_library.ps1.
    Reads LiteDB database (games.db) and generates playnite_games.json.
    
    Returns:
        dict: {'success': bool, 'count': int, 'file': str, 'error': str, 'message': str}
    """
    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    target_path = playnitePath or getDefaultPlaynitePath()

    if not target_path or not os.path.isdir(target_path):
        return {
            "success": False,
            "error": f"Pasta do Playnite não encontrada: '{target_path}'. Configure o caminho correto nas configurações.",
            "count": 0
        }

    db_path = os.path.join(target_path, "library", "games.db")
    dll_path = os.path.join(target_path, "LiteDB.dll")
    script_path = os.path.join(project_dir, "export_playnite_library.ps1")

    if not os.path.isfile(db_path):
        return {
            "success": False,
            "error": f"Banco de dados do Playnite (games.db) não encontrado em:\n{db_path}",
            "count": 0
        }
    if not os.path.isfile(dll_path):
        return {
            "success": False,
            "error": f"LiteDB.dll não encontrado em:\n{dll_path}",
            "count": 0
        }
    if not os.path.isfile(script_path):
        return {
            "success": False,
            "error": f"Script de exportação não encontrado em:\n{script_path}",
            "count": 0
        }

    target_json = outputFile or os.path.join(project_dir, "playnite_games.json")

    cmd = [
        "powershell", "-ExecutionPolicy", "Bypass", "-File", script_path,
        "-PlaynitePath", target_path,
        "-OutputFile", target_json
    ]
    if onlyInstalled:
        cmd.append("-OnlyInstalled")

    logger.info(f"Iniciando exportação da biblioteca Playnite via PowerShell: {cmd}")
    try:
        import subprocess
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace"
        )
        stdout = res.stdout or ""
        stderr = res.stderr or ""
        logger.info(f"Playnite export process finished. Return code: {res.returncode}")
        if stdout:
            logger.debug(f"Playnite export stdout:\n{stdout.strip()}")
        if stderr:
            logger.warning(f"Playnite export stderr:\n{stderr.strip()}")

        if os.path.isfile(target_json) and os.path.getsize(target_json) > 10:
            with open(target_json, "r", encoding="utf-8-sig", errors="ignore") as f:
                data = json.load(f)
                count = len(data) if isinstance(data, list) else 0

            return {
                "success": True,
                "count": count,
                "file": target_json,
                "message": f"Sucesso! {count:,} jogos foram exportados para '{os.path.basename(target_json)}'."
            }
        else:
            err_msg = stderr.strip() or stdout.strip() or "Arquivo playnite_games.json não foi gerado ou está vazio."
            return {
                "success": False,
                "error": f"Erro durante a exportação: {err_msg}",
                "count": 0
            }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": f"A exportação excedeu o tempo limite de {timeout} segundos. O Playnite pode estar em uso ou demorou para responder.",
            "count": 0
        }
    except Exception as e:
        logger.exception("Exceção ao executar script de exportação do Playnite")
        return {
            "success": False,
            "error": str(e),
            "count": 0
        }

loadPlayniteLibrary = loadPlayniteGames

def formatPlayniteEntries(games, includeInstalledFlag=False):
    """Formats Playnite games into choose_random_game string entries or (entry, is_installed) tuples."""
    entries = []
    for g in games:
        # Format: playnite:Game Name:GameId
        entry = f"{PLAYNITE_PREFIX}{g['name']}:{g['id']}"
        if includeInstalledFlag:
            entries.append((entry, 1 if g.get("is_installed") else 0))
        else:
            entries.append(entry)
    return entries

def launchPlayniteGame(gameId, uriPrefix="playnite://playnite/start/", gameName=None):
    """Launches a game via Playnite URI protocol."""
    uri = f"{uriPrefix.rstrip('/')}/{gameId}"
    if gameName:
        logger.info(f"Launching Playnite game '{gameName}' (ID {gameId}) via {uri}")
    else:
        logger.info(f"Launching Playnite game ID {gameId} via {uri}")
    try:
        os.startfile(uri)
        return True
    except Exception as e:
        logger.error(f"Error launching Playnite game via URI: {e}")
        try:
            webbrowser.open(uri)
            return True
        except Exception as we:
            logger.error(f"Fallback launch failed: {we}")
            return False

def installPlayniteGame(gameId: str, playnitePath: str = None, uriPrefix: str = "playnite://playnite/start/") -> bool:
    """
    Prompts Playnite to install the game via playnite://playnite/start/<id>.
    In Playnite, triggering 'start' for an uninstalled game automatically delegates
    to the installation handler (opening the store launcher such as Epic, Amazon, Steam, GOG, etc.).
    Note: 'playnite://playnite/install/<id>' is not a valid Playnite URI command and causes
    Playnite to drop the request with 'Unknown URI command install'.
    """
    base_prefix = uriPrefix.rstrip('/') if uriPrefix else "playnite://playnite/start"
    uri = f"{base_prefix}/{gameId}"
    logger.info(f"Triggering Playnite install for ID {gameId} via {uri}")
    try:
        os.startfile(uri)
        return True
    except Exception as e:
        logger.error(f"Error triggering Playnite install via URI: {e}")
        # Fallback to direct Playnite CLI execution
        target_path = playnitePath or getDefaultPlaynitePath()
        if target_path:
            exe_path = os.path.join(target_path, "Playnite.DesktopApp.exe")
            if os.path.isfile(exe_path):
                try:
                    import subprocess
                    subprocess.Popen([exe_path, "--start", gameId])
                    return True
                except Exception as pe:
                    logger.error(f"Error starting Playnite executable directly: {pe}")
        try:
            import webbrowser
            webbrowser.open(uri)
            return True
        except Exception as we:
            logger.error(f"Fallback install launch failed: {we}")
            return False

def getPlayniteGameFolder(gameId: str, playnitePath: str = None) -> str:
    """
    Resolves the installation or ROM folder for a Playnite game ID.
    Checks playnite_games.json first (instant), then falls back to a read-only
    LiteDB lookup in library/games.db when available.
    """
    if not gameId:
        return ""

    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    target_path = playnitePath or getDefaultPlaynitePath()

    # 1. Fast lookup in exported JSON (if InstallDirectory / RomDir is present)
    json_candidates = [
        os.path.join(project_dir, "playnite_games.json"),
        os.path.join(target_path, "playnite_games.json") if target_path else "",
        os.path.join(target_path, "library", "playnite_games.json") if target_path else "",
    ]
    for json_file in json_candidates:
        if json_file and os.path.isfile(json_file):
            try:
                with open(json_file, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                for item in data:
                    if str(item.get("Id", item.get("id", ""))).lower() == gameId.lower():
                        inst_dir = item.get("InstallDirectory") or item.get("install_directory") or ""
                        rom_dir = item.get("RomDir") or item.get("rom_dir") or ""
                        for candidate in (inst_dir, rom_dir):
                            if candidate and os.path.isdir(candidate):
                                return candidate
                        break
            except Exception as e:
                logger.debug(f"Error checking JSON for Playnite folder ({json_file}): {e}")

    # 2. Read-only LiteDB fallback via PowerShell (short timeout, never kills Playnite)
    if not target_path:
        return ""
    db_path = os.path.join(target_path, "library", "games.db")
    dll_path = os.path.join(target_path, "LiteDB.dll")
    if not (os.path.isfile(db_path) and os.path.isfile(dll_path)):
        return ""

    ps_script = (
        f"Add-Type -Path '{dll_path.replace(chr(39), chr(39)*2)}'; "
        f"$db = New-Object LiteDB.LiteDatabase('Filename={db_path.replace(chr(39), chr(39)*2)};ReadOnly=true'); "
        f"try {{ "
        f"$col = $db.GetCollection('Game'); "
        f"$g = $col.FindById([Guid]'{gameId}'); "
        f"if ($g) {{ "
        f"if ($g['InstallDirectory'] -and $g['InstallDirectory'].AsString) {{ Write-Output $g['InstallDirectory'].AsString }} "
        f"elseif ($g['Roms'] -and $g['Roms'].IsArray -and $g['Roms'].AsArray.Count -gt 0) {{ "
        f"$rp = $g['Roms'].AsArray[0]['Path'].AsString; "
        f"if ($rp) {{ $rp = $rp.Replace('{{InstallDir}}', ''); Write-Output $rp }} "
        f"}} }} "
        f"}} finally {{ $db.Dispose() }}"
    )
    try:
        import subprocess
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=5,
            errors="replace"
        )
        out = (res.stdout or "").strip()
        if out:
            out_path = out.splitlines()[0].strip()
            if os.path.isdir(out_path):
                return out_path
            if os.path.isfile(out_path):
                return os.path.dirname(out_path)
    except Exception as e:
        logger.debug(f"Playnite LiteDB folder lookup failed for {gameId}: {e}")

    return ""


def getPlayniteCoverPath(playnitePath, coverImageOrGameId, libraryFilesDir="library/files"):
    """
    Finds the cover image path in Playnite's library files directory.
    Supports:
    - Direct relative path: 'guid/image.jpg'
    - Game ID directory: '00054f73-755c-41a4-81b5-a5e4d2e189ca' (inspects directory for portrait cover)
    - Image GUID directly
    """
    if not playnitePath or not coverImageOrGameId:
        return None

    base_dir = os.path.join(playnitePath, libraryFilesDir.replace("/", os.sep))
    direct_path = os.path.join(base_dir, coverImageOrGameId)

    # 1. Direct file match
    if os.path.isfile(direct_path):
        return direct_path

    # 2. Game folder match: inspect images inside and prioritize portrait cover art
    if os.path.isdir(direct_path):
        try:
            from PIL import Image as PilImage
            candidates = []
            for f in os.listdir(direct_path):
                f_lower = f.lower()
                if f_lower.endswith(('.jpg', '.jpeg', '.png', '.webp')):
                    full_f = os.path.join(direct_path, f)
                    try:
                        with PilImage.open(full_f) as im:
                            w, h = im.size
                            is_portrait = (h >= w)
                            candidates.append((is_portrait, h * w, full_f))
                    except Exception:
                        candidates.append((False, 0, full_f))
            
            if candidates:
                # Sort: prioritize portrait covers, then highest resolution
                candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
                return candidates[0][2]
        except Exception as e:
            logger.debug(f"Error resolving cover from Playnite folder {direct_path}: {e}")

    return None

