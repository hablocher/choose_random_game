# -*- coding: utf-8 -*-
"""
Stream privacy & leak-prevention helpers for Canino Gaming.
- Detects whether OBS Studio is running (blocks sensitive ConfigDialog).
- Redacts usernames, machine names, local user paths, IPs, emails, and secrets
  from logs and popups shown outside the configuration window.
"""
import getpass
import logging
import os
import re
import socket
import subprocess
from typing import Tuple

logger = logging.getLogger(__name__)

_RE_WIN_USERS = re.compile(r'([A-Za-z]:[\\/]+Users[\\/]+)([^\\/\s\'":;]+)', re.IGNORECASE)
_RE_ONEDRIVE = re.compile(r'([A-Za-z]:[\\/]+OneDrive[^\\/\s\'":;]*)', re.IGNORECASE)
_RE_EMAIL = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
_RE_IPV4 = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
_RE_TOKEN = re.compile(r'(?i)(oauth:|bearer\s+|token["\']?\s*[:=]\s*["\']?|password["\']?\s*[:=]\s*["\']?)([^\s"\',;]+)')
_RE_QUERY_SECRET = re.compile(r'([?&](?:api_?key|access_?token|token|auth|code|sig|signature|key|secret)=)([^&\s"\']+)', re.IGNORECASE)
_RE_ABS_WIN_PATH = re.compile(r'\b[A-Za-z]:[\\/][^\s\'"]+')


def _get_machine_identifiers() -> Tuple[str, ...]:
    candidates = set()
    for val in (
        os.environ.get("USERNAME", ""),
        os.environ.get("COMPUTERNAME", ""),
        os.environ.get("USERDOMAIN", ""),
        os.environ.get("USER", ""),
        os.path.basename((os.environ.get("USERPROFILE", "") or "").rstrip("/\\")),
        os.path.basename((os.environ.get("HOMEPATH", "") or "").rstrip("/\\")),
    ):
        cleaned = (val or "").strip()
        if len(cleaned) >= 3:
            candidates.add(cleaned)
    try:
        u = (getpass.getuser() or "").strip()
        if len(u) >= 3:
            candidates.add(u)
    except Exception:
        pass
    try:
        h = (socket.gethostname() or "").strip()
        if len(h) >= 3:
            candidates.add(h)
    except Exception:
        pass
    # Sort longest first so partial names don't break longer matches
    return tuple(sorted(candidates, key=len, reverse=True))


_IDENTIFIERS = _get_machine_identifiers()


def redact_sensitive_text(text: str, redact_paths: bool = False) -> str:
    """
    Masks personal/machine-identifying strings before displaying text in the UI
    or in-app log console during a livestream.
    """
    if not text:
        return ""
    out = str(text)

    # 1. Secrets / OAuth tokens / passwords / query secrets
    out = _RE_TOKEN.sub(r'\1[REDIGIDO]', out)
    out = _RE_QUERY_SECRET.sub(r'\1[REDIGIDO]', out)

    # 2. Emails
    out = _RE_EMAIL.sub('[EMAIL]', out)

    # 3. C:\Users\<name> and OneDrive paths
    out = _RE_WIN_USERS.sub(r'\1[USUÁRIO]', out)
    out = _RE_ONEDRIVE.sub(r'[ONEDRIVE]', out)

    # 4. IPv4 addresses (keep localhost / 127.0.0.1 legible as local service)
    def _ip_sub(match):
        ip = match.group(0)
        if ip.startswith("127."):
            return ip
        return "[IP]"

    out = _RE_IPV4.sub(_ip_sub, out)

    # 5. Machine/user identifiers anywhere in text
    for ident in _IDENTIFIERS:
        out = re.sub(re.escape(ident), "[PRIVADO]", out, flags=re.IGNORECASE)

    # 6. Optional full Windows path redaction (for popups)
    if redact_paths:
        out = _RE_ABS_WIN_PATH.sub("[CAMINHO]", out)

    return out


def safe_display_filename(path: str) -> str:
    """Returns only the basename of a file path so directories aren't leaked on stream."""
    if not path:
        return ""
    return os.path.basename(str(path).rstrip("/\\"))


def is_obs_running() -> bool:
    """
    Returns True if OBS Studio or Streamlabs Desktop is currently running on Windows.
    Uses a fast read-only tasklist query with no extra dependencies.
    """
    if os.name != "nt":
        return False
    obs_names = (
        "obs64.exe",
        "obs32.exe",
        "obs.exe",
        "streamlabs obs.exe",
        "streamlabs desktop.exe",
        "obs-studio-hook.exe",
    )
    try:
        res = subprocess.run(
            ["tasklist", "/NH", "/FO", "CSV"],
            capture_output=True,
            text=True,
            timeout=3,
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0 and res.stdout:
            out_low = res.stdout.lower()
            return any(f'"{name}"' in out_low for name in obs_names)
    except Exception as exc:
        logger.debug(f"Could not check OBS process status: {exc}")
    return False


_WDA_EXCLUDEFROMCAPTURE = 0x00000011


def exclude_window_from_capture(widget) -> bool:
    """
    Asks Windows 10/11 DWM to exclude a window from screen capture / OBS.
    Fails silently and returns False on unsupported OS versions.
    """
    if os.name != "nt" or widget is None:
        return False
    try:
        import ctypes
        hwnd = int(widget.winId())
        if not hwnd:
            return False
        ok = bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, _WDA_EXCLUDEFROMCAPTURE))
        if ok:
            logger.debug("[PRIVACY] Applied WDA_EXCLUDEFROMCAPTURE to sensitive window.")
        return ok
    except Exception as exc:
        logger.debug(f"[PRIVACY] Could not apply capture exclusion: {exc}")
        return False
