# -*- coding: utf-8 -*-
"""
Gentle post-launch window focus helper for Canino Gaming.
Watches briefly for a newly opened game window after launching and brings it
to the foreground using standard Win32 APIs (never forcing or using hacks).
All errors are caught cleanly, logged, and stop the watcher safely.
"""
import ctypes
import logging
import os
import threading
import time
from typing import Optional, Set

logger = logging.getLogger(__name__)

_SW_RESTORE = 9
_IGNORED_WINDOW_TITLES = (
    "program manager",
    "windows input experience",
    "settings",
    "microsoft text input application",
    "canino gaming",
)


def _list_visible_hwnds() -> Set[int]:
    """Returns currently visible top-level window handles on Windows."""
    if os.name != "nt":
        return set()
    hwnds: Set[int] = set()
    user32 = ctypes.windll.user32
    my_pid = os.getpid()

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def _cb(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == my_pid:
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = (buf.value or "").strip()
            if not title or any(ign in title.lower() for ign in _IGNORED_WINDOW_TITLES):
                return True
            hwnds.add(int(hwnd))
        except Exception:
            pass
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return hwnds


def _get_window_title(hwnd: int) -> str:
    try:
        user32 = ctypes.windll.user32
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return (buf.value or "").strip()
    except Exception:
        return ""


def _bring_to_front_gentle(hwnd: int) -> bool:
    """Brings a window to the foreground gently (restores only if minimized)."""
    try:
        user32 = ctypes.windll.user32
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, _SW_RESTORE)
        user32.BringWindowToTop(hwnd)
        ok = bool(user32.SetForegroundWindow(hwnd))
        return ok
    except Exception as exc:
        logger.warning(f"[FOCUS] Error bringing window {hwnd} to front: {exc}")
        return False


def snapshot_existing_windows() -> Set[int]:
    """Captures visible top-level windows right before launching a game."""
    try:
        return _list_visible_hwnds()
    except Exception as exc:
        logger.debug(f"[FOCUS] Window snapshot failed: {exc}")
        return set()


def bring_new_game_window_to_front(
    game_title: str,
    before_hwnds: Optional[Set[int]] = None,
    timeout_seconds: float = 20.0,
    poll_interval: float = 0.8,
    return_to_hwnd: Optional[int] = None,
) -> Optional[threading.Thread]:
    """
    Starts a daemon thread that polls up to `timeout_seconds` for a newly opened
    window after game launch, bringing it gently to the foreground if found.
    If `return_to_hwnd` is provided, also waits gently for that game window to close
    and brings the app window back to the foreground to avoid exposing the desktop.
    Returns None immediately if disabled (timeout <= 0) or on non-Windows OS.
    """
    if os.name != "nt":
        return None
    try:
        timeout = float(timeout_seconds or 0.0)
    except Exception:
        timeout = 0.0
    if timeout <= 0:
        logger.debug("[FOCUS] Window focus watcher disabled (timeout <= 0).")
        return None

    baseline = set(before_hwnds or ())
    clean_hint = (game_title or "").strip().lower()

    def _watcher():
        deadline = time.monotonic() + timeout
        logger.info(f"[FOCUS] Watching up to {timeout:.0f}s for window of '{game_title}'...")
        chosen = None
        try:
            while time.monotonic() < deadline:
                time.sleep(poll_interval)
                current = _list_visible_hwnds()
                new_hwnds = current - baseline
                if not new_hwnds:
                    continue

                # Prefer a window whose title contains the game hint
                if clean_hint:
                    tokens = [t for t in clean_hint.replace(":", " ").replace("-", " ").split() if len(t) >= 3]
                    for hwnd in new_hwnds:
                        wt = _get_window_title(hwnd).lower()
                        if any(tok in wt for tok in tokens):
                            chosen = hwnd
                            break
                if chosen is None:
                    chosen = next(iter(new_hwnds))

                wtitle = _get_window_title(chosen)
                ok = _bring_to_front_gentle(chosen)
                logger.info(f"[FOCUS] Detected new window '{wtitle}' (hwnd={chosen}), SetForegroundWindow={ok}.")
                break
            else:
                logger.info(f"[FOCUS] Timeout ({timeout:.0f}s) reached for '{game_title}'; stopping watcher cleanly.")
                return

            # Wait gently for the game window to close, then restore focus to the app
            if chosen and return_to_hwnd:
                user32 = ctypes.windll.user32
                while user32.IsWindow(chosen) and user32.IsWindowVisible(chosen):
                    time.sleep(1.5)
                if user32.IsWindow(return_to_hwnd):
                    restored = _bring_to_front_gentle(return_to_hwnd)
                    logger.info(f"[FOCUS] Game window closed; returned focus to app (ok={restored}).")
        except Exception as exc:
            logger.warning(f"[FOCUS] Watcher stopped safely after error for '{game_title}': {exc}")

    t = threading.Thread(target=_watcher, name="GameWindowFocus", daemon=True)
    t.start()
    return t
