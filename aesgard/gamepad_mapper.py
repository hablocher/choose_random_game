# -*- coding: utf-8 -*-
"""
Native Gamepad-to-Keyboard Mapper for classic games (eXoDOS, DOSBox, etc.).
Uses pygame.joystick for input and Win32 SendInput with hardware scan codes
so DOSBox and older DirectInput/SDL games reliably recognize key presses.
"""
import ctypes
import json
import logging
import os
import threading
import time
from typing import Dict, List, Optional, Set

logger = logging.getLogger(__name__)

# Hardware scan codes (US layout, Set 1) — extended flag needed for arrow keys
KEY_SCANCODES: Dict[str, tuple] = {
    "NONE": (0x00, False),
    "UP": (0x48, True),
    "DOWN": (0x50, True),
    "LEFT": (0x4B, True),
    "RIGHT": (0x4D, True),
    "CTRL": (0x1D, False),
    "ALT": (0x38, False),
    "SHIFT": (0x2A, False),
    "SPACE": (0x39, False),
    "ENTER": (0x1C, False),
    "ESC": (0x01, False),
    "TAB": (0x0F, False),
    "BACKSPACE": (0x0E, False),
    "A": (0x1E, False),
    "B": (0x30, False),
    "C": (0x2E, False),
    "D": (0x20, False),
    "E": (0x12, False),
    "F": (0x21, False),
    "Q": (0x10, False),
    "R": (0x13, False),
    "S": (0x1F, False),
    "W": (0x11, False),
    "X": (0x2D, False),
    "Y": (0x15, False),
    "Z": (0x2C, False),
    "1": (0x02, False),
    "2": (0x03, False),
    "3": (0x04, False),
    "4": (0x05, False),
    "F1": (0x3B, False),
    "F2": (0x3C, False),
    "F3": (0x3D, False),
    "F4": (0x3E, False),
    "F5": (0x3F, False),
    "F6": (0x40, False),
    "F7": (0x41, False),
    "F8": (0x42, False),
    "F9": (0x43, False),
    "F10": (0x44, False),
}

# Friendly labels for standard Xbox / XInput button indices
BUTTON_LABELS: Dict[str, str] = {
    "0": "A (botão 0)",
    "1": "B (botão 1)",
    "2": "X (botão 2)",
    "3": "Y (botão 3)",
    "4": "LB (botão 4)",
    "5": "RB (botão 5)",
    "6": "Select / Back (botão 6)",
    "7": "Start (botão 7)",
}

DEFAULT_BUTTON_MAP: Dict[str, str] = {
    "0": "CTRL",
    "1": "ALT",
    "2": "SPACE",
    "3": "ENTER",
    "4": "SHIFT",
    "5": "TAB",
    "6": "F1",
    "7": "ESC",
}

SUPPORTED_KEYS: List[str] = sorted(k for k in KEY_SCANCODES.keys())

_PROFILE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "gamepad_profile.json"
)

# Win32 SendInput structs (only used on Windows)
_INPUT_KEYBOARD = 1
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_SCANCODE = 0x0008

if os.name == "nt":
    _PUL = ctypes.POINTER(ctypes.c_ulong)

    class _KeyBdInput(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.c_ushort),
            ("wScan", ctypes.c_ushort),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", _PUL),
        ]

    class _HardwareInput(ctypes.Structure):
        _fields_ = [
            ("uMsg", ctypes.c_ulong),
            ("wParamL", ctypes.c_short),
            ("wParamH", ctypes.c_ushort),
        ]

    class _MouseInput(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long),
            ("dy", ctypes.c_long),
            ("mouseData", ctypes.c_ulong),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", _PUL),
        ]

    class _InputI(ctypes.Union):
        _fields_ = [
            ("ki", _KeyBdInput),
            ("mi", _MouseInput),
            ("hi", _HardwareInput),
        ]

    class _Input(ctypes.Structure):
        _fields_ = [
            ("type", ctypes.c_ulong),
            ("ii", _InputI),
        ]


def _send_scancode(key_name: str, key_up: bool = False):
    """Sends a hardware scan code key event via Win32 SendInput."""
    if os.name != "nt":
        return
    info = KEY_SCANCODES.get((key_name or "").upper())
    if not info or info[0] == 0:
        return
    scancode, extended = info
    flags = _KEYEVENTF_SCANCODE
    if extended:
        flags |= _KEYEVENTF_EXTENDEDKEY
    if key_up:
        flags |= _KEYEVENTF_KEYUP
    extra = ctypes.c_ulong(0)
    ii = _InputI()
    ii.ki = _KeyBdInput(0, scancode, flags, 0, ctypes.pointer(extra))
    inp = _Input(_INPUT_KEYBOARD, ii)
    ctypes.windll.user32.SendInput(1, ctypes.pointer(inp), ctypes.sizeof(inp))


def load_gamepad_profile(path: str = _PROFILE_PATH) -> Dict:
    """Loads button mapping & deadzone from gamepad_profile.json with safe defaults."""
    data = {
        "deadzone": 0.35,
        "buttons": dict(DEFAULT_BUTTON_MAP),
    }
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                dz = float(raw.get("deadzone", 0.35))
                data["deadzone"] = max(0.10, min(0.80, dz))
                btns = raw.get("buttons")
                if isinstance(btns, dict):
                    for k, v in btns.items():
                        val = str(v).upper()
                        if val in KEY_SCANCODES:
                            data["buttons"][str(k)] = val
        except Exception as exc:
            logger.warning(f"[GAMEPAD] Failed reading profile '{path}': {exc}")
    return data


def save_gamepad_profile(buttons: Dict[str, str], deadzone: float = 0.35, path: str = _PROFILE_PATH) -> bool:
    """Persists button mapping & deadzone to JSON."""
    payload = {
        "deadzone": round(max(0.10, min(0.80, float(deadzone))), 2),
        "buttons": {str(k): str(v).upper() for k, v in buttons.items() if str(v).upper() in KEY_SCANCODES},
    }
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        logger.info("[GAMEPAD] Saved gamepad profile.")
        return True
    except Exception as exc:
        logger.warning(f"[GAMEPAD] Failed saving profile: {exc}")
        return False


def get_connected_controllers() -> List[str]:
    """Returns names of currently detected joysticks/gamepads."""
    names = []
    try:
        import pygame
        if not pygame.get_init():
            pygame.init()
        if not pygame.joystick.get_init():
            pygame.joystick.init()
        for i in range(pygame.joystick.get_count()):
            js = pygame.joystick.Joystick(i)
            names.append(js.get_name())
    except Exception as exc:
        logger.debug(f"[GAMEPAD] Controller scan failed: {exc}")
    return names


class GamepadMapper:
    """Background daemon that translates gamepad inputs into keyboard scan codes."""
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._held_keys: Set[str] = set()
        profile = load_gamepad_profile()
        self.button_map: Dict[str, str] = profile["buttons"]
        self.deadzone: float = profile["deadzone"]

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def reload_profile(self, deadzone: Optional[float] = None):
        profile = load_gamepad_profile()
        with self._lock:
            self.button_map = profile["buttons"]
            self.deadzone = max(0.10, min(0.80, deadzone if deadzone is not None else profile["deadzone"]))

    def start(self) -> bool:
        if self.is_running():
            return True
        self.reload_profile()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="GamepadMapper", daemon=True)
        self._thread.start()
        logger.info(f"[GAMEPAD] Mapper started (deadzone={self.deadzone:.2f}).")
        return True

    def stop(self):
        if not self.is_running() and not self._held_keys:
            return
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self._release_all()
        logger.info("[GAMEPAD] Mapper stopped.")

    def _release_all(self):
        with self._lock:
            for k in list(self._held_keys):
                try:
                    _send_scancode(k, key_up=True)
                except Exception:
                    pass
            self._held_keys.clear()

    def _apply_desired_keys(self, desired: Set[str]):
        with self._lock:
            to_press = desired - self._held_keys
            to_release = self._held_keys - desired
            for k in to_release:
                _send_scancode(k, key_up=True)
            for k in to_press:
                _send_scancode(k, key_up=False)
            self._held_keys = desired

    def _run_loop(self):
        try:
            import pygame
            if not pygame.get_init():
                pygame.init()
            if not pygame.joystick.get_init():
                pygame.joystick.init()
        except Exception as exc:
            logger.warning(f"[GAMEPAD] pygame unavailable: {exc}")
            return

        joysticks = []
        last_scan = 0.0

        try:
            while not self._stop_event.is_set():
                now = time.monotonic()
                if not joysticks and (now - last_scan) >= 2.0:
                    last_scan = now
                    try:
                        pygame.event.pump()
                        count = pygame.joystick.get_count()
                        if count > 0:
                            joysticks = [pygame.joystick.Joystick(i) for i in range(count)]
                            for js in joysticks:
                                logger.info(f"[GAMEPAD] Connected: {js.get_name()}")
                    except Exception:
                        pass
                else:
                    try:
                        pygame.event.pump()
                    except Exception:
                        pass

                desired: Set[str] = set()
                with self._lock:
                    dz = self.deadzone
                    bmap = dict(self.button_map)

                for js in list(joysticks):
                    try:
                        # Left analog stick -> arrow keys
                        if js.get_numaxes() >= 2:
                            ax = js.get_axis(0)
                            ay = js.get_axis(1)
                            if ax < -dz:
                                desired.add("LEFT")
                            elif ax > dz:
                                desired.add("RIGHT")
                            if ay < -dz:
                                desired.add("UP")
                            elif ay > dz:
                                desired.add("DOWN")

                        # D-Pad hat -> arrow keys
                        if js.get_numhats() >= 1:
                            hx, hy = js.get_hat(0)
                            if hx < 0:
                                desired.add("LEFT")
                            elif hx > 0:
                                desired.add("RIGHT")
                            if hy > 0:
                                desired.add("UP")
                            elif hy < 0:
                                desired.add("DOWN")

                        # Configured buttons
                        n_btn = js.get_numbuttons()
                        for btn_str, key_name in bmap.items():
                            if not key_name or key_name == "NONE":
                                continue
                            idx = int(btn_str)
                            if idx < n_btn and js.get_button(idx):
                                desired.add(key_name)
                    except Exception:
                        joysticks.clear()
                        break

                self._apply_desired_keys(desired)
                time.sleep(0.008)  # ~120 Hz responsive polling
        finally:
            self._release_all()


_MAPPER_INSTANCE: Optional[GamepadMapper] = None


def get_gamepad_mapper() -> GamepadMapper:
    global _MAPPER_INSTANCE
    if _MAPPER_INSTANCE is None:
        _MAPPER_INSTANCE = GamepadMapper()
    return _MAPPER_INSTANCE


_GAME_PROFILES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "gamepad_profiles.json"
)


def _normalize_game_profile_key(game_entry: str) -> str:
    return (game_entry or "").strip().lower()


def load_profile_for_game(game_entry: str) -> Optional[Dict[str, str]]:
    """Loads a saved per-game gamepad button mapping override, if any."""
    key = _normalize_game_profile_key(game_entry)
    if not key or not os.path.isfile(_GAME_PROFILES_PATH):
        return None
    try:
        with open(_GAME_PROFILES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get(key), dict):
            return {str(k): str(v).upper() for k, v in data[key].items()}
    except Exception as exc:
        logger.debug(f"[GAMEPAD] Failed loading per-game profile: {exc}")
    return None


def save_profile_for_game(game_entry: str, button_map: Dict[str, str]) -> bool:
    """Saves a per-game gamepad button mapping override to gamepad_profiles.json."""
    key = _normalize_game_profile_key(game_entry)
    if not key:
        return False
    data: Dict[str, dict] = {}
    if os.path.isfile(_GAME_PROFILES_PATH):
        try:
            with open(_GAME_PROFILES_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
        except Exception:
            data = {}
    data[key] = {str(k): str(v).upper() for k, v in button_map.items()}
    try:
        with open(_GAME_PROFILES_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as exc:
        logger.warning(f"[GAMEPAD] Failed saving per-game profile: {exc}")
        return False
