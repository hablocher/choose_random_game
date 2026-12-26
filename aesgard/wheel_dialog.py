"""
Wheel of Fortune (Roda da Fortuna) dialog for Choose Random Game.
Provides an interactive spinning wheel with smooth deceleration animation,
tick sounds (optional / visual ticks), and custom candidate slices.
"""

import math
import random
import threading
import logging
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPointF, QRectF
from PyQt6.QtGui import (
    QColor, QPainter, QBrush, QPen, QFont, QPainterPath,
    QLinearGradient, QRadialGradient, QPolygonF, QPixmap, QImage
)
from PyQt6.QtWidgets import (
    QDialog, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget,
    QSizePolicy, QCheckBox
)

from aesgard.ui import formatDisplayName, detectPlatform
from aesgard.sound import get_sound_manager

logger = logging.getLogger(__name__)


_WOLF_3D_DETAIL_LEVEL = 2  # 1 = Low, 2 = Medium (default), 3 = Ultra


def set_wolf_3d_detail(level: int):
    """Sets the global 3D wolf detail level (1=Low, 2=Medium, 3=Ultra)."""
    global _WOLF_3D_DETAIL_LEVEL
    try:
        _WOLF_3D_DETAIL_LEVEL = max(1, min(3, int(level)))
    except Exception:
        _WOLF_3D_DETAIL_LEVEL = 2


def get_wolf_3d_detail() -> int:
    return _WOLF_3D_DETAIL_LEVEL


def _subdivide_wolf_faces(verts: dict, faces: list, passes: int, skip_colors: set):
    """
    Subdivides triangular facets (1 -> 4) with subtle outward curvature on fur/skull
    so higher detail levels look genuinely richer and more sculpted.
    """
    if passes <= 0:
        return verts, faces

    cur_verts = dict(verts)
    cur_faces = list(faces)
    midpoint_cache = {}
    counter = 0

    def get_mid(k1: str, k2: str, organic: bool) -> str:
        nonlocal counter
        pair = (k1, k2) if k1 < k2 else (k2, k1)
        key_id = (pair, organic)
        if key_id in midpoint_cache:
            return midpoint_cache[key_id]
        a, b = cur_verts[k1], cur_verts[k2]
        mx, my, mz = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5
        if organic:
            # Tiny radial puff away from head center (0, 0.05, 0.05) for sculpted volume
            dx, dy, dz = mx, my - 0.05, mz - 0.05
            ln = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
            puff = 0.022 if passes == 1 else 0.015
            mx += (dx / ln) * puff
            my += (dy / ln) * puff
            mz += (dz / ln) * puff
        name = f"_sub_{counter}"
        counter += 1
        cur_verts[name] = (mx, my, mz)
        midpoint_cache[key_id] = name
        return name

    for _ in range(passes):
        next_faces = []
        midpoint_cache.clear()
        for (a, b, c), col in cur_faces:
            if any(col is sc for sc in skip_colors):
                next_faces.append(((a, b, c), col))
                continue
            # Keep ear tips, nose, mouth, and fangs crisp (no organic inflation on internal parts)
            organic = not (
                a.startswith(("j_floor", "palate", "l_ear_hollow", "r_ear_hollow", "l_ufang", "r_ufang", "l_lfang", "r_lfang"))
                or b.startswith(("j_floor", "palate", "l_ear_hollow", "r_ear_hollow", "l_ufang", "r_ufang", "l_lfang", "r_lfang"))
                or c.startswith(("j_floor", "palate", "l_ear_hollow", "r_ear_hollow", "l_ufang", "r_ufang", "l_lfang", "r_lfang"))
            )
            ab = get_mid(a, b, organic)
            bc = get_mid(b, c, organic)
            ca = get_mid(c, a, organic)
            next_faces.append(((a, ab, ca), col))
            next_faces.append(((ab, b, bc), col))
            next_faces.append(((ca, bc, c), col))
            next_faces.append(((ab, bc, ca), col))
        cur_faces = next_faces

    return cur_verts, cur_faces


def draw_3d_wolf(painter: QPainter, cx: float, cy: float, scale: float, yaw: float, detail_level: int = None):
    """Renders a detailed, high-polygon 3D rotating Arctic wolf head with an animated biting jaw."""
    level = _WOLF_3D_DETAIL_LEVEL if detail_level is None else max(1, min(3, int(detail_level)))
    cos_y, sin_y = math.cos(yaw), math.sin(yaw)
    pitch = 0.14 * math.sin(yaw * 0.65)
    cos_x, sin_x = math.cos(pitch), math.sin(pitch)

    # Snappy biting/chomping cycle synchronized with spin angle
    bite_wave = math.sin(yaw * 3.1)
    jaw_open = (max(0.0, bite_wave) ** 1.3) * 0.56  # radians of jaw drop (~0° to ~32°)
    cos_j, sin_j = math.cos(jaw_open), math.sin(jaw_open)

    # Hinge pivot for the lower jaw (inside back of muzzle)
    hinge_y, hinge_z = 0.20, 0.16

    def rotate(vx, vy, vz):
        x1 = vx * cos_y + vz * sin_y
        z1 = -vx * sin_y + vz * cos_y
        y2 = vy * cos_x - z1 * sin_x
        z2 = vy * sin_x + z1 * cos_x
        return x1, y2, z2

    def proj_rot(rx, ry, rz):
        persp = 3.3 / (3.3 - rz)
        return QPointF(cx + rx * scale * persp, cy + ry * scale * persp)

    def rot_jaw(vx, vy, vz):
        dy = vy - hinge_y
        dz = vz - hinge_z
        # +y is down and +z is forward, so +dz*sin_j drops the chin open downward
        ny = hinge_y + dy * cos_j + dz * sin_j
        nz = hinge_z - dy * sin_j + dz * cos_j
        return vx, ny, nz

    # Static cranium, ears, ruff, brow, cheeks, and upper muzzle (mirrored left/right)
    verts = {
        # Spine / midline
        "crown_top":     (0.0, -0.58, 0.04),
        "forehead":      (0.0, -0.40, 0.34),
        "brow_mid":      (0.0, -0.18, 0.44),
        "bridge_mid":    (0.0,  0.00, 0.68),
        "snout_tip":     (0.0,  0.14, 0.96),
        "nose_bot":      (0.0,  0.26, 0.92),
        "upper_lip_mid": (0.0,  0.30, 0.80),
        "palate_mid":    (0.0,  0.28, 0.50),
        "skull_back":    (0.0, -0.16, -0.62),
        "nape":          (0.0,  0.28, -0.56),
        "throat_back":   (0.0,  0.64, -0.26),

        # Left ear
        "l_ear_tip":     (-0.58, -1.04, -0.06),
        "l_ear_in":      (-0.24, -0.56,  0.10),
        "l_ear_out":     (-0.62, -0.46, -0.10),
        "l_ear_back":    (-0.44, -0.50, -0.34),
        "l_ear_hollow":  (-0.46, -0.68,  0.08),

        # Right ear
        "r_ear_tip":     ( 0.58, -1.04, -0.06),
        "r_ear_in":      ( 0.24, -0.56,  0.10),
        "r_ear_out":     ( 0.62, -0.46, -0.10),
        "r_ear_back":    ( 0.44, -0.50, -0.34),
        "r_ear_hollow":  ( 0.46, -0.68,  0.08),

        # Temples & brow ridges
        "l_temple":      (-0.42, -0.42,  0.18),
        "r_temple":      ( 0.42, -0.42,  0.18),
        "l_brow":        (-0.34, -0.24,  0.40),
        "r_brow":        ( 0.34, -0.24,  0.40),
        "l_eye_out":     (-0.42, -0.06,  0.30),
        "r_eye_out":     ( 0.42, -0.06,  0.30),

        # Cheeks & Arctic wolf ruff tufts
        "l_cheek_hi":    (-0.66, -0.08,  0.02),
        "r_cheek_hi":    ( 0.66, -0.08,  0.02),
        "l_ruff_up":     (-0.88,  0.10, -0.14),
        "r_ruff_up":     ( 0.88,  0.10, -0.14),
        "l_ruff_mid":    (-0.78,  0.34, -0.12),
        "r_ruff_mid":    ( 0.78,  0.34, -0.12),
        "l_cheek_front": (-0.46,  0.16,  0.34),
        "r_cheek_front": ( 0.46,  0.16,  0.34),
        "l_side_back":   (-0.56,  0.06, -0.42),
        "r_side_back":   ( 0.56,  0.06, -0.42),

        # Upper muzzle sides & nostrils
        "l_snout_hi":    (-0.22,  0.02,  0.66),
        "r_snout_hi":    ( 0.22,  0.02,  0.66),
        "l_nostril":     (-0.15,  0.18,  0.90),
        "r_nostril":     ( 0.15,  0.18,  0.90),
        "l_lip_mid":     (-0.26,  0.26,  0.64),
        "r_lip_mid":     ( 0.26,  0.26,  0.64),
        "l_lip_back":    (-0.34,  0.22,  0.32),
        "r_lip_back":    ( 0.34,  0.22,  0.32),

        # Upper canines (fangs) — base + sharp tip
        "l_ufang_in":    (-0.11,  0.27,  0.79),
        "l_ufang_out":   (-0.18,  0.26,  0.74),
        "l_ufang_tip":   (-0.14,  0.40,  0.77),
        "r_ufang_in":    ( 0.11,  0.27,  0.79),
        "r_ufang_out":   ( 0.18,  0.26,  0.74),
        "r_ufang_tip":   ( 0.14,  0.40,  0.77),
    }

    # Articulated lower jaw vertices (rotate dynamically around hinge)
    jaw_local = {
        "j_chin_tip":    (0.0,   0.38,  0.84),
        "j_chin_bot":    (0.0,   0.52,  0.68),
        "j_floor_mid":   (0.0,   0.34,  0.48),
        "j_throat":      (0.0,   0.58,  0.18),
        "j_l_front":     (-0.18, 0.38,  0.74),
        "j_r_front":     ( 0.18, 0.38,  0.74),
        "j_l_mid":       (-0.30, 0.34,  0.42),
        "j_r_mid":       ( 0.30, 0.34,  0.42),
        "j_l_back":      (-0.34, 0.28,  0.14),
        "j_r_back":      ( 0.34, 0.28,  0.14),
        "j_l_bot":       (-0.24, 0.50,  0.46),
        "j_r_bot":       ( 0.24, 0.50,  0.46),
        # Lower canines (fangs)
        "l_lfang_in":    (-0.08, 0.37,  0.77),
        "l_lfang_out":   (-0.14, 0.37,  0.72),
        "l_lfang_tip":   (-0.11, 0.27,  0.75),
        "r_lfang_in":    ( 0.08, 0.37,  0.77),
        "r_lfang_out":   ( 0.14, 0.37,  0.72),
        "r_lfang_tip":   ( 0.11, 0.27,  0.75),
    }
    for k, v in jaw_local.items():
        verts[k] = rot_jaw(*v)

    r3 = {k: rotate(*v) for k, v in verts.items()}
    p2 = {k: proj_rot(*v) for k, v in r3.items()}

    c_snow    = QColor("#f0f9ff")
    c_ice     = QColor("#e0f2fe")
    c_frost   = QColor("#bae6fd")
    c_sky     = QColor("#7dd3fc")
    c_cerul   = QColor("#38bdf8")
    c_blue    = QColor("#0ea5e9")
    c_deep    = QColor("#0284c7")
    c_slate   = QColor("#1e3a5f")
    c_dark    = QColor("#0f172a")
    c_ear_in  = QColor("#1e293b")
    c_nose    = QColor("#0b1120")
    c_mouth   = QColor("#450a0a")
    c_tongue  = QColor("#991b1b")
    c_fang    = QColor("#fefce8")

    faces = [
        # Forehead & crown
        (("crown_top", "forehead", "l_temple"), c_ice),
        (("crown_top", "r_temple", "forehead"), c_frost),
        (("forehead", "brow_mid", "l_brow"), c_snow),
        (("forehead", "r_brow", "brow_mid"), c_ice),
        (("forehead", "l_brow", "l_temple"), c_sky),
        (("forehead", "r_temple", "r_brow"), c_cerul),
        # Left ear
        (("l_ear_tip", "l_ear_in", "l_ear_hollow"), c_ear_in),
        (("l_ear_tip", "l_ear_hollow", "l_ear_out"), c_ear_in),
        (("l_ear_in", "l_ear_out", "l_ear_hollow"), c_dark),
        (("l_ear_tip", "l_ear_out", "l_ear_back"), c_cerul),
        (("l_ear_tip", "l_ear_back", "l_ear_in"), c_blue),
        (("l_ear_in", "l_ear_back", "crown_top"), c_slate),
        (("l_ear_in", "crown_top", "l_temple"), c_sky),
        (("l_ear_out", "l_temple", "l_cheek_hi"), c_blue),
        # Right ear
        (("r_ear_tip", "r_ear_hollow", "r_ear_in"), c_ear_in),
        (("r_ear_tip", "r_ear_out", "r_ear_hollow"), c_ear_in),
        (("r_ear_out", "r_ear_in", "r_ear_hollow"), c_dark),
        (("r_ear_tip", "r_ear_back", "r_ear_out"), c_blue),
        (("r_ear_tip", "r_ear_in", "r_ear_back"), c_deep),
        (("r_ear_in", "crown_top", "r_ear_back"), c_slate),
        (("r_ear_in", "r_temple", "crown_top"), c_cerul),
        (("r_ear_out", "r_cheek_hi", "r_temple"), c_deep),
        # Brow bridge & snout top
        (("brow_mid", "bridge_mid", "l_snout_hi"), c_snow),
        (("brow_mid", "r_snout_hi", "bridge_mid"), c_ice),
        (("brow_mid", "l_snout_hi", "l_brow"), c_ice),
        (("brow_mid", "r_brow", "r_snout_hi"), c_frost),
        (("bridge_mid", "snout_tip", "l_snout_hi"), c_snow),
        (("bridge_mid", "r_snout_hi", "snout_tip"), c_ice),
        # Nose tip
        (("snout_tip", "nose_bot", "l_nostril"), c_nose),
        (("snout_tip", "r_nostril", "nose_bot"), c_nose),
        (("snout_tip", "l_nostril", "l_snout_hi"), c_dark),
        (("snout_tip", "r_snout_hi", "r_nostril"), c_dark),
        (("nose_bot", "upper_lip_mid", "l_nostril"), c_dark),
        (("nose_bot", "r_nostril", "upper_lip_mid"), c_dark),
        # Upper muzzle sides
        (("l_brow", "l_snout_hi", "l_eye_out"), c_frost),
        (("r_brow", "r_eye_out", "r_snout_hi"), c_sky),
        (("l_snout_hi", "l_nostril", "l_lip_mid"), c_frost),
        (("r_snout_hi", "r_lip_mid", "r_nostril"), c_sky),
        (("l_snout_hi", "l_lip_mid", "l_cheek_front"), c_sky),
        (("r_snout_hi", "r_cheek_front", "r_lip_mid"), c_cerul),
        (("l_snout_hi", "l_cheek_front", "l_eye_out"), c_cerul),
        (("r_snout_hi", "r_eye_out", "r_cheek_front"), c_blue),
        (("l_nostril", "upper_lip_mid", "l_lip_mid"), c_frost),
        (("r_nostril", "r_lip_mid", "upper_lip_mid"), c_sky),
        (("l_lip_mid", "l_lip_back", "l_cheek_front"), c_cerul),
        (("r_lip_mid", "r_cheek_front", "r_lip_back"), c_blue),
        # Upper palate
        (("upper_lip_mid", "palate_mid", "l_lip_mid"), c_mouth),
        (("upper_lip_mid", "r_lip_mid", "palate_mid"), c_mouth),
        (("palate_mid", "l_lip_back", "l_lip_mid"), c_mouth),
        (("palate_mid", "r_lip_mid", "r_lip_back"), c_mouth),
        # Fluffy cheeks & side ruff tufts
        (("l_temple", "l_eye_out", "l_cheek_hi"), c_cerul),
        (("r_temple", "r_cheek_hi", "r_eye_out"), c_blue),
        (("l_eye_out", "l_cheek_front", "l_cheek_hi"), c_sky),
        (("r_eye_out", "r_cheek_hi", "r_cheek_front"), c_cerul),
        (("l_cheek_hi", "l_cheek_front", "l_ruff_up"), c_ice),
        (("r_cheek_hi", "r_ruff_up", "r_cheek_front"), c_frost),
        (("l_cheek_front", "l_ruff_mid", "l_ruff_up"), c_frost),
        (("r_cheek_front", "r_ruff_up", "r_ruff_mid"), c_sky),
        (("l_cheek_front", "l_lip_back", "l_ruff_mid"), c_sky),
        (("r_cheek_front", "r_ruff_mid", "r_lip_back"), c_cerul),
        # Back skull & neck ruff
        (("skull_back", "crown_top", "l_ear_back"), c_slate),
        (("skull_back", "r_ear_back", "crown_top"), c_slate),
        (("skull_back", "l_ear_back", "l_side_back"), c_dark),
        (("skull_back", "r_side_back", "r_ear_back"), c_dark),
        (("l_ear_back", "l_ear_out", "l_cheek_hi"), c_deep),
        (("r_ear_back", "r_cheek_hi", "r_ear_out"), c_slate),
        (("l_ear_back", "l_cheek_hi", "l_side_back"), c_slate),
        (("r_ear_back", "r_side_back", "r_cheek_hi"), c_dark),
        (("l_side_back", "l_cheek_hi", "l_ruff_up"), c_blue),
        (("r_side_back", "r_ruff_up", "r_cheek_hi"), c_deep),
        (("l_side_back", "l_ruff_up", "l_ruff_mid"), c_deep),
        (("r_side_back", "r_ruff_mid", "r_ruff_up"), c_slate),
        (("skull_back", "l_side_back", "nape"), c_dark),
        (("skull_back", "nape", "r_side_back"), c_dark),
        (("nape", "l_side_back", "throat_back"), c_dark),
        (("nape", "throat_back", "r_side_back"), c_dark),
        (("l_side_back", "l_ruff_mid", "throat_back"), c_slate),
        (("r_side_back", "throat_back", "r_ruff_mid"), c_slate),
        # Lower jaw
        (("j_chin_tip", "j_chin_bot", "j_l_front"), c_ice),
        (("j_chin_tip", "j_r_front", "j_chin_bot"), c_frost),
        (("j_chin_bot", "j_l_bot", "j_l_front"), c_sky),
        (("j_chin_bot", "j_r_front", "j_r_bot"), c_cerul),
        (("j_l_front", "j_l_bot", "j_l_mid"), c_sky),
        (("j_r_front", "j_r_mid", "j_r_bot"), c_cerul),
        (("j_l_mid", "j_l_bot", "j_l_back"), c_blue),
        (("j_r_mid", "j_r_back", "j_r_bot"), c_deep),
        (("j_chin_bot", "j_throat", "j_l_bot"), c_cerul),
        (("j_chin_bot", "j_r_bot", "j_throat"), c_blue),
        (("j_l_bot", "j_throat", "j_l_back"), c_deep),
        (("j_r_bot", "j_r_back", "j_throat"), c_slate),
        # Inner mouth floor & tongue
        (("j_chin_tip", "j_l_front", "j_floor_mid"), c_tongue),
        (("j_chin_tip", "j_floor_mid", "j_r_front"), c_tongue),
        (("j_l_front", "j_l_mid", "j_floor_mid"), c_mouth),
        (("j_r_front", "j_floor_mid", "j_r_mid"), c_mouth),
        (("j_l_mid", "j_l_back", "j_floor_mid"), c_mouth),
        (("j_r_mid", "j_floor_mid", "j_r_back"), c_mouth),
        # Cheek connectors
        (("l_lip_back", "j_l_back", "l_ruff_mid"), c_blue),
        (("r_lip_back", "r_ruff_mid", "j_r_back"), c_deep),
        # Sharp white fangs
        (("l_ufang_in", "l_ufang_out", "l_ufang_tip"), c_fang),
        (("r_ufang_in", "r_ufang_tip", "r_ufang_out"), c_fang),
        (("l_lfang_in", "l_lfang_tip", "l_lfang_out"), c_fang),
        (("r_lfang_in", "r_lfang_out", "r_lfang_tip"), c_fang),
    ]

    r3_dummy_check = None
    skip_subdiv = (c_fang, c_nose, c_mouth, c_tongue)
    subdiv_passes = 0 if level == 1 else (1 if level == 2 else 2)
    # Subdivide static cranium/muzzle/ears and jaw separately so the hinge animation stays airtight
    if subdiv_passes > 0:
        jaw_keys = set(jaw_local.keys())
        static_verts = {k: v for k, v in verts.items() if k not in jaw_keys}
        static_faces = [f for f in faces if all(k not in jaw_keys for k in f[0])]
        jaw_faces = [f for f in faces if any(k in jaw_keys for k in f[0])]
        # Subdivide only pure static faces and pure jaw faces; keep bridge connectors intact
        pure_jaw_faces = [f for f in jaw_faces if all(k in jaw_keys for k in f[0])]
        bridge_faces = [f for f in jaw_faces if not all(k in jaw_keys for k in f[0])]
        static_verts, static_faces = _subdivide_wolf_faces(static_verts, static_faces, subdiv_passes, skip_subdiv)
        jaw_sub_verts, pure_jaw_faces = _subdivide_wolf_faces(jaw_local, pure_jaw_faces, 1 if level >= 2 else 0, skip_subdiv)
        # Merge with distinct names
        verts = dict(static_verts)
        for k, v in jaw_sub_verts.items():
            verts[f"j_{k}" if k.startswith("_sub_") else k] = rot_jaw(*v)
        remapped_jaw = [
            (tuple(f"j_{k}" if k.startswith("_sub_") else k for k in tri), col)
            for tri, col in pure_jaw_faces
        ]
        faces = static_faces + remapped_jaw + bridge_faces

    r3 = {k: rotate(*v) for k, v in verts.items()}
    p2 = {k: proj_rot(*v) for k, v in r3.items()}

    lx, ly, lz = 0.35, -0.45, 0.82
    l_len = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / l_len, ly / l_len, lz / l_len

    draw_list = []
    for idx_f, (tri, base_col) in enumerate(faces):
        a, b, c_pt = r3[tri[0]], r3[tri[1]], r3[tri[2]]
        avg_z = (a[2] + b[2] + c_pt[2]) / 3.0
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c_pt[0] - a[0], c_pt[1] - a[1], c_pt[2] - a[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        n_len = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        dot = abs((nx * lx + ny * ly + nz * lz) / n_len)
        # Subtle deterministic facet variation so subdivided polygons read as rich sculpted fur
        micro = 1.0 + (((idx_f * 37) % 11) - 5) * 0.012 if level >= 2 else 1.0
        shade = max(0.38, min(1.22, (0.44 + dot * 0.72) * micro))
        is_fang = (base_col is c_fang)
        if is_fang:
            shade = 1.06
        col = QColor(
            min(255, int(base_col.red() * shade)),
            min(255, int(base_col.green() * shade)),
            min(255, int(base_col.blue() * shade)),
            248,
        )
        draw_list.append((avg_z, tri, col, is_fang))

    draw_list.sort(key=lambda item: item[0])

    painter.save()
    wire_alpha = 115 if level == 1 else (72 if level == 2 else 42)
    wire_w = 0.75 if level == 1 else (0.55 if level == 2 else 0.40)
    for _, tri, col, is_fang in draw_list:
        edge_col = QColor("#f8fafc") if is_fang else QColor(224, 242, 254, wire_alpha)
        painter.setPen(QPen(edge_col, wire_w))
        painter.setBrush(QBrush(col))
        painter.drawPolygon(QPolygonF([p2[k] for k in tri]))

    if cos_y > -0.25:
        for side in (-1.0, 1.0):
            inner_pt = rotate(side * 0.16, -0.05, 0.45)
            top_pt   = rotate(side * 0.27, -0.15, 0.41)
            outer_pt = rotate(side * 0.38, -0.12, 0.34)
            bot_pt   = rotate(side * 0.27, -0.03, 0.40)
            if inner_pt[2] > -0.15:
                socket = QPolygonF([proj_rot(*pt) for pt in (inner_pt, top_pt, outer_pt, bot_pt)])
                painter.setPen(QPen(QColor("#020617"), 1.6))
                painter.setBrush(QColor("#f59e0b"))
                painter.drawPolygon(socket)
                mid = rotate(side * 0.26, -0.09, 0.43)
                mp = proj_rot(*mid)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#fef08a"))
                painter.drawEllipse(mp, max(1.6, scale * 0.042), max(1.6, scale * 0.042))
    painter.restore()


class SpinningWheelWidget(QWidget):
    """Stylized Wheel of Fortune widget with clipped game covers, LED rim lights,
    winner glow, glass reflection, and smooth ease-out physics."""
    spinFinished = pyqtSignal(str)
    coverReady = pyqtSignal(int, str, object)  # (generation, game_entry, QImage)
    allCoversLoaded = pyqtSignal(int)          # (generation)

    # Caninos Brancos Arctic, Northern Lights & Klondike Gold palette
    PALETTE = [
        (QColor("#0ea5e9"), QColor("#0369a1")),
        (QColor("#10b981"), QColor("#047857")),
        (QColor("#f59e0b"), QColor("#b45309")),
        (QColor("#6366f1"), QColor("#3730a3")),
        (QColor("#06b6d4"), QColor("#0e7490")),
        (QColor("#14b8a6"), QColor("#0f766e")),
        (QColor("#d97706"), QColor("#92400e")),
        (QColor("#3b82f6"), QColor("#1d4ed8")),
        (QColor("#8b5cf6"), QColor("#5b21b6")),
        (QColor("#ec4899"), QColor("#9d174d")),
        (QColor("#38bdf8"), QColor("#075985")),
        (QColor("#34d399"), QColor("#065f46")),
    ]

    def __init__(self, candidates: list[str], parent=None):
        super().__init__(parent)
        self.candidates = list(candidates) if candidates else ["Jogo 1", "Jogo 2", "Jogo 3"]
        self.angle = 0.0  # Current rotation angle in degrees
        self.angular_velocity = 0.0
        self.is_spinning = False
        self._last_slice_idx = -1
        self._winner_idx = -1
        self._led_phase = 0
        self._wolf_3d_angle = 0.0
        self._cover_gen = 0
        self._covers: dict[str, QPixmap] = {}

        self.setMinimumSize(320, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.coverReady.connect(self._on_cover_ready)

        # Animation timer (approx 60 FPS)
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._step_spin)

        # Subtle idle LED marquee timer
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(260)
        self._idle_timer.timeout.connect(self._tick_leds)
        self._idle_timer.start()

        self._load_covers_async()

    def _tick_leds(self):
        self._led_phase = (self._led_phase + 1) % 24
        if not self.is_spinning:
            self.update()

    def _load_covers_async(self):
        """Loads and scales candidate cover art off the GUI thread."""
        self._cover_gen += 1
        gen = self._cover_gen
        targets = list(self.candidates)
        if not targets:
            return

        def _worker():
            try:
                from aesgard.gameutil import findGameIcon
            except Exception:
                self.allCoversLoaded.emit(gen)
                return
            for entry in targets:
                if gen != self._cover_gen:
                    return
                if entry in self._covers:
                    continue
                try:
                    pil_img = findGameIcon(entry, coverSize=(200, 200))
                    if pil_img is None:
                        continue
                    pil_img = pil_img.convert("RGBA")
                    raw = pil_img.tobytes("raw", "RGBA")
                    qimg = QImage(
                        raw, pil_img.size[0], pil_img.size[1],
                        QImage.Format.Format_RGBA8888
                    ).copy()  # detach from raw buffer
                    self.coverReady.emit(gen, entry, qimg)
                except Exception as exc:
                    logger.debug(f"Wheel cover load skipped for '{entry}': {exc}")
            if gen == self._cover_gen:
                self.allCoversLoaded.emit(gen)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_cover_ready(self, gen: int, entry: str, qimg):
        if gen != self._cover_gen or qimg is None:
            return
        pix = QPixmap.fromImage(qimg)
        self._covers[entry] = pix
        # Also create a silky soft-bokeh miniature once for zero-CPU animated background
        if hasattr(self.parent(), 'register_bg_cover'):
            self.parent().register_bg_cover(entry, pix)
        self.update()

    def set_candidates(self, candidates: list[str]):
        """Updates the wheel slices dynamically when not spinning."""
        if self.is_spinning:
            return
        self.candidates = list(candidates) if candidates else ["Jogo 1", "Jogo 2", "Jogo 3"]
        self._last_slice_idx = -1
        self._winner_idx = -1
        # Keep cached covers only for entries still on the wheel
        keep = set(self.candidates)
        self._covers = {k: v for k, v in self._covers.items() if k in keep}
        self._load_covers_async()
        self.update()

    def start_spin(self):
        if self.is_spinning:
            return
        self.is_spinning = True
        self._winner_idx = -1
        self._last_slice_idx = self._get_selected_index()
        # Random initial velocity between 28 and 42 degrees/frame + extra spins
        self.angular_velocity = random.uniform(28.0, 42.0)
        self.timer.start()

    def _get_selected_index(self) -> int:
        n = len(self.candidates)
        if n == 0:
            return 0
        slice_angle = 360.0 / n
        pointer_deg = 90.0
        rel_deg = (pointer_deg - self.angle) % 360.0
        return int(rel_deg // slice_angle) % n

    def _step_spin(self):
        if self.angular_velocity > 0.08:
            self.angle = (self.angle + self.angular_velocity) % 360.0
            self._wolf_3d_angle = (self._wolf_3d_angle + 0.14) % (2.0 * math.pi)
            self._led_phase = (self._led_phase + (2 if self.angular_velocity > 10 else 1)) % 24
            curr_idx = self._get_selected_index()
            if curr_idx != self._last_slice_idx:
                self._last_slice_idx = curr_idx
                try:
                    get_sound_manager().play("tick")
                except Exception:
                    pass
            # Exponential ease-out damping
            self.angular_velocity *= 0.982
            self.update()
        else:
            self.angular_velocity = 0.0
            self.timer.stop()
            self.is_spinning = False
            self._winner_idx = self._get_selected_index()
            self.update()
            try:
                get_sound_manager().play("reveal")
            except Exception:
                pass
            winner = self.get_selected_game()
            self.spinFinished.emit(winner)

    def get_selected_game(self) -> str:
        """The indicator arrow is at the top (90 deg in Qt drawPie coordinates)."""
        if not self.candidates:
            return ""
        return self.candidates[self._get_selected_index()]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w = self.width()
        h = self.height()
        size = max(180, min(w, h) - 52)
        cx = w / 2.0
        cy = h / 2.0 + 4.0
        radius = size / 2.0

        n = len(self.candidates)
        slice_angle = 360.0 / n if n > 0 else 360.0

        # 1. Soft Ambient Aurora Halo behind the wheel
        halo_grad = QRadialGradient(QPointF(cx, cy), radius + 34)
        halo_grad.setColorAt(0.72, QColor(56, 189, 248, 85))
        halo_grad.setColorAt(0.86, QColor(16, 185, 129, 45))
        halo_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(halo_grad))
        painter.drawEllipse(QPointF(cx, cy), radius + 34, radius + 34)

        # 2. Outer Dark Metallic Bezel
        bezel_r = radius + 16
        bezel_grad = QLinearGradient(cx - bezel_r, cy - bezel_r, cx + bezel_r, cy + bezel_r)
        bezel_grad.setColorAt(0.0, QColor("#1e293b"))
        bezel_grad.setColorAt(0.5, QColor("#070d16"))
        bezel_grad.setColorAt(1.0, QColor("#0f2238"))
        painter.setPen(QPen(QColor("#38bdf8"), 2.5))
        painter.setBrush(QBrush(bezel_grad))
        painter.drawEllipse(QPointF(cx, cy), bezel_r, bezel_r)

        # Inner recessed track ring
        painter.setPen(QPen(QColor("#020617"), 4))
        painter.setBrush(QBrush(QColor("#090f1a")))
        painter.drawEllipse(QPointF(cx, cy), radius + 4, radius + 4)

        # 3. Chasing LED Bulbs around the bezel
        led_count = 24
        for i in range(led_count):
            ang = math.radians(i * (360.0 / led_count))
            bx = cx + (radius + 10) * math.cos(ang)
            by = cy + (radius + 10) * math.sin(ang)

            is_lit = ((i + self._led_phase) % 3 == 0)
            if self._winner_idx >= 0 and not self.is_spinning:
                led_color = QColor("#fbbf24") if ((i + self._led_phase) % 2 == 0) else QColor("#34d399")
                is_lit = True
            elif is_lit:
                led_color = QColor("#38bdf8") if (i % 2 == 0) else QColor("#fbbf24")
            else:
                led_color = QColor("#1e293b")

            if is_lit:
                glow = QRadialGradient(QPointF(bx, by), 7)
                glow.setColorAt(0.0, QColor(led_color.red(), led_color.green(), led_color.blue(), 170))
                glow.setColorAt(1.0, QColor(led_color.red(), led_color.green(), led_color.blue(), 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(glow))
                painter.drawEllipse(QPointF(bx, by), 7, 7)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(led_color))
            painter.drawEllipse(QPointF(bx, by), 3.0 if is_lit else 2.2, 3.0 if is_lit else 2.2)

        # 4. Draw Wheel Slices (with clipped game covers!)
        rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        font_pt = max(7, min(10, int(radius / 18)))

        for i, cand in enumerate(self.candidates):
            start_deg = (self.angle + i * slice_angle) % 360.0
            c_light, c_dark = self.PALETTE[i % len(self.PALETTE)]
            is_winner_slice = (i == self._winner_idx and not self.is_spinning)

            slice_path = QPainterPath()
            slice_path.moveTo(cx, cy)
            slice_path.arcTo(rect, start_deg, slice_angle)
            slice_path.closeSubpath()

            # Base radial gradient fill
            mid_rad = math.radians(start_deg + slice_angle / 2.0)
            gx = cx + radius * 0.65 * math.cos(mid_rad)
            gy = cy - radius * 0.65 * math.sin(mid_rad)
            slice_grad = QRadialGradient(QPointF(gx, gy), radius * 0.9)
            slice_grad.setColorAt(0.0, c_light)
            slice_grad.setColorAt(1.0, c_dark)

            painter.save()
            painter.setClipPath(slice_path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(slice_grad))
            painter.drawPath(slice_path)

            # Draw game cover clipped inside slice!
            pix = self._covers.get(cand)
            if pix and not pix.isNull():
                painter.save()
                painter.translate(cx, cy)
                painter.rotate(-(start_deg + slice_angle / 2.0))
                # Position cover along outer 70% of slice radius
                cover_size = max(56, min(radius * 0.68, radius * math.radians(slice_angle) * 1.45))
                cover_rect = QRectF(radius * 0.34, -cover_size / 2.0, radius * 0.64, cover_size)
                painter.setOpacity(0.82)
                painter.drawPixmap(cover_rect, pix, QRectF(0, 0, pix.width(), pix.height()))
                painter.restore()

                # Dark gradient scrim so label text remains super legible
                scrim = QRadialGradient(QPointF(cx, cy), radius)
                scrim.setColorAt(0.22, QColor(7, 13, 22, 220))
                scrim.setColorAt(0.65, QColor(7, 13, 22, 115))
                scrim.setColorAt(1.0, QColor(7, 13, 22, 150))
                painter.setBrush(QBrush(scrim))
                painter.drawPath(slice_path)

            # Subtle inner color tint for cohesion
            if is_winner_slice:
                painter.setBrush(QColor(251, 191, 36, 48))
                painter.drawPath(slice_path)

            painter.restore()

            # Crisp slice border (gold glow on winner)
            border_color = QColor("#fbbf24") if is_winner_slice else QColor(226, 236, 245, 110)
            border_width = 3.2 if is_winner_slice else 1.5
            painter.setPen(QPen(border_color, border_width))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(slice_path)

            # Draw candidate title along slice radius with soft text shadow
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(-(start_deg + slice_angle / 2.0))

            label = formatDisplayName(cand)
            max_chars = 20 if radius >= 180 else 15
            if len(label) > max_chars:
                label = label[:max_chars - 2] + ".."

            font = QFont("Segoe UI", font_pt, QFont.Weight.ExtraBold)
            painter.setFont(font)
            text_rect = QRectF(radius * 0.27, -12, radius * 0.67, 24)
            # Shadow
            painter.setPen(QColor(0, 0, 0, 210))
            painter.drawText(text_rect.translated(1.2, 1.2), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
            # Main label
            painter.setPen(QColor("#fef08a") if is_winner_slice else QColor("#ffffff"))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
            painter.restore()

        # 5. Subtle Glass Specular Reflection Arc (upper-left arcade gloss)
        painter.save()
        gloss_path = QPainterPath()
        gloss_path.addEllipse(QPointF(cx, cy), radius, radius)
        painter.setClipPath(gloss_path)
        gloss_grad = QLinearGradient(cx, cy - radius, cx, cy)
        gloss_grad.setColorAt(0.0, QColor(255, 255, 255, 36))
        gloss_grad.setColorAt(0.55, QColor(255, 255, 255, 8))
        gloss_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(gloss_grad))
        painter.drawEllipse(QPointF(cx, cy - radius * 0.35), radius * 0.95, radius * 0.65)
        painter.restore()

        # 6. Inner Center Hub (metallic dome + neon ring + wolf badge)
        hub_r = radius * 0.21
        hub_shadow = QRadialGradient(QPointF(cx, cy + 3), hub_r + 8)
        hub_shadow.setColorAt(0.0, QColor(0, 0, 0, 170))
        hub_shadow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(hub_shadow))
        painter.drawEllipse(QPointF(cx, cy + 3), hub_r + 8, hub_r + 8)

        hub_grad = QRadialGradient(QPointF(cx - hub_r * 0.3, cy - hub_r * 0.3), hub_r * 1.4)
        hub_grad.setColorAt(0.0, QColor("#334155"))
        hub_grad.setColorAt(0.55, QColor("#0f172a"))
        hub_grad.setColorAt(1.0, QColor("#020617"))
        hub_border = QColor("#fbbf24") if (self._winner_idx >= 0 and not self.is_spinning) else QColor("#00f2fe")
        painter.setPen(QPen(hub_border, 3.2))
        painter.setBrush(QBrush(hub_grad))
        painter.drawEllipse(QPointF(cx, cy), hub_r, hub_r)

        # Inner hub ring
        painter.setPen(QPen(QColor(125, 211, 252, 90), 1.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), hub_r * 0.78, hub_r * 0.78)

        # Center emblem: 3D rotating low-poly wolf head while spinning, crisp badge when idle
        if self.is_spinning:
            self._draw_3d_wolf(painter, cx, cy, hub_r * 0.72, self._wolf_3d_angle)
        else:
            painter.setPen(QColor("#f0f9ff"))
            painter.setFont(QFont("Segoe UI Emoji", max(12, int(hub_r * 0.62))))
            painter.drawText(QRectF(cx - hub_r, cy - hub_r, hub_r * 2, hub_r * 2),
                             Qt.AlignmentFlag.AlignCenter, "🐺")

        # 7. Luxury 3D Top Pointer Arrow (with drop shadow & metallic gradient)
        ptr_shadow = QPolygonF([
            QPointF(cx, cy - radius + 18),
            QPointF(cx - 17, cy - radius - 14),
            QPointF(cx + 17, cy - radius - 14)
        ])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 140))
        painter.drawPolygon(ptr_shadow)

        pointer = QPolygonF([
            QPointF(cx, cy - radius + 14),
            QPointF(cx - 16, cy - radius - 16),
            QPointF(cx + 16, cy - radius - 16)
        ])
        ptr_grad = QLinearGradient(cx - 16, cy - radius - 16, cx + 16, cy - radius + 14)
        ptr_grad.setColorAt(0.0, QColor("#fbbf24"))
        ptr_grad.setColorAt(0.45, QColor("#ef4444"))
        ptr_grad.setColorAt(1.0, QColor("#991b1b"))
        painter.setPen(QPen(QColor("#fef08a"), 2.2))
        painter.setBrush(QBrush(ptr_grad))
        painter.drawPolygon(pointer)

        # Rivet pin on pointer base
        painter.setPen(QPen(QColor("#ffffff"), 1))
        painter.setBrush(QBrush(QColor("#fde68a")))
        painter.drawEllipse(QPointF(cx, cy - radius - 9), 3.2, 3.2)

    def _draw_3d_wolf(self, painter: QPainter, cx: float, cy: float, scale: float, yaw: float):
        """Renders the detailed 3D biting Arctic wolf head inside the wheel hub."""
        draw_3d_wolf(painter, cx, cy, scale, yaw)


class WheelPanelWidget(QFrame):
    """Embedded centerpiece Wheel of Fortune panel displayed directly on the main screen,
    with a calm After Dark 'Flying Toasters' inspired background using the slice covers."""
    winnerSelected = pyqtSignal(str)
    playRequested = pyqtSignal(str)
    refreshRequested = pyqtSignal()
    onlyInstalledToggled = pyqtSignal(bool)
    skipRequested = pyqtSignal(str)

    def __init__(self, candidates: list[str], parent=None):
        super().__init__(parent)
        self.candidates = list(candidates) if candidates else []
        self.winner = None
        self._history: list[str] = []
        self._history_idx = -1
        self._bg_paused = False
        self.setObjectName("WheelPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        # After Dark 'Flying Toasters' style floating covers state
        self._bg_covers: dict[str, QPixmap] = {}
        self._bg_order: list[str] = []
        self._flyers: list[dict] = []
        self._fly_rng = random.Random()
        self._bg_blink_phase = 0.0
        self._is_loading_covers = bool(self.candidates)
        self._loader_t = 0.0          # 0..4 perimeter progress around the 4 corners
        self._loader_wing_phase = 0.0
        self._music_player = None
        self._music_output = None

        # After Dark screensaver ambient particles (lazy-initialized)
        self._screensaver_override = None
        self._stars = []
        self._bubbles = []
        self._rain_cols = []
        self._ss_phase = 0.0

        self._bg_timer = QTimer(self)
        self._bg_timer.setInterval(40)  # smooth 25 FPS
        self._bg_timer.timeout.connect(self._step_bg)
        self._bg_timer.start()

        self._build_ui()

    def _spawn_flyer(self, entry: str, random_pos: bool = False) -> dict:
        w = max(self.width(), 720)
        h = max(self.height(), 560)
        depth = self._fly_rng.uniform(0.55, 1.0)  # parallax layer
        size = int(52 + 44 * depth)
        speed = 0.75 + 1.15 * depth  # gentle diagonal glide (top-right -> bottom-left)
        if random_pos:
            x = self._fly_rng.uniform(-size, w + size)
            y = self._fly_rng.uniform(-size, h + size)
        else:
            # Enter smoothly from top or right edge
            if self._fly_rng.random() < 0.5:
                x = self._fly_rng.uniform(w * 0.25, w + size * 1.4)
                y = -size - self._fly_rng.uniform(10, 90)
            else:
                x = w + self._fly_rng.uniform(10, 90)
                y = self._fly_rng.uniform(-size, h * 0.65)
        return {
            "entry": entry,
            "x": x,
            "y": y,
            "vx": -speed,
            "vy": speed * 0.68,
            "size": size,
            "depth": depth,
            "wing_phase": self._fly_rng.uniform(0.0, 2.0 * math.pi),
            "wing_speed": 0.14 + 0.08 * depth,
            "tilt": self._fly_rng.uniform(-6.0, 6.0),
        }

    def _pick_next_bg_entry(self, exclude_current=None) -> str:
        """Picks a cover from _bg_order not currently visible on another flyer."""
        if not self._bg_order:
            return exclude_current or ""
        in_use = {f["entry"] for f in self._flyers if f.get("entry") != exclude_current}
        unused = [e for e in self._bg_order if e not in in_use]
        if unused:
            return self._fly_rng.choice(unused)
        # Only fall back if there are fewer unique covers than flyers
        others = [e for e in self._bg_order if e != exclude_current]
        return self._fly_rng.choice(others or self._bg_order)

    def register_bg_cover(self, entry: str, pix: QPixmap):
        """Registers a crisp scaled cover for the Flying Covers animation (no duplicates when avoidable)."""
        if not pix or pix.isNull():
            return
        thumb = pix.scaled(
            110, 110,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation
        )
        self._bg_covers[entry] = thumb
        if entry not in self._bg_order:
            self._bg_order.append(entry)

        # Spawn at most ONE flyer per unique cover (up to configured wheelMaxFlyers)
        cfg = getattr(self.parent(), 'config', None)
        if cfg is None and hasattr(self.parent(), 'dashboard'):
            cfg = getattr(self.parent().dashboard, 'config', None)
        max_flyers = max(2, min(20, int(getattr(cfg, 'wheelMaxFlyers', 10)))) if cfg else 10
        already_flying = any(f["entry"] == entry for f in self._flyers)
        if not already_flying and len(self._flyers) < max_flyers:
            self._flyers.append(self._spawn_flyer(entry, random_pos=True))
            self._flyers.sort(key=lambda f: f["depth"])
            self.update()

    def _resolve_wheel_music_path(self) -> str:
        import os
        cfg = getattr(self.parent(), 'config', None)
        if cfg is None and hasattr(self.parent(), 'dashboard'):
            cfg = getattr(self.parent().dashboard, 'config', None)
        path = getattr(cfg, 'wheelMusicPath', '') if cfg else ''
        if not path:
            path = os.path.join("assets", "sounds", "roletrando.wav")
        if os.path.isfile(path):
            return os.path.abspath(path)
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        rel_candidate = os.path.join(project_dir, path)
        if os.path.isfile(rel_candidate):
            return os.path.abspath(rel_candidate)
        return ""

    def _play_spin_music(self):
        try:
            sm = get_sound_manager()
            if sm.is_muted():
                logger.info("[RODA] Audio muted — skipping spin music.")
                return
            music_path = self._resolve_wheel_music_path()
            if not music_path:
                logger.warning("[RODA] Wheel music file not found; skipping (configure in Config > Streamer).")
                return
            from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
            from PyQt6.QtCore import QUrl
            if self._music_player is None:
                self._music_output = QAudioOutput(self)
                self._music_player = QMediaPlayer(self)
                self._music_player.setAudioOutput(self._music_output)
            vol = max(0.0, min(1.0, sm.get_volume()))
            self._music_output.setVolume(vol)
            self._music_player.setSource(QUrl.fromLocalFile(music_path))
            self._music_player.play()
            logger.info(f"[RODA] Playing spin music: '{music_path}' (vol={vol:.2f})")
        except Exception as exc:
            logger.warning(f"[RODA] Could not play wheel music: {exc}")

    def _stop_spin_music(self):
        try:
            if self._music_player is not None:
                self._music_player.stop()
        except Exception:
            pass

    def stop_bg_animation(self):
        self._stop_spin_music()
        if hasattr(self, '_bg_timer') and self._bg_timer:
            self._bg_timer.stop()

    def _reset_bouncing_flyers(self):
        """Returns any bouncing winner flyer back into the normal diagonal stream."""
        for f in self._flyers:
            if f.get("bouncing"):
                f["bouncing"] = False
                spd = 0.75 + 1.15 * f["depth"]
                f["vx"] = -spd
                f["vy"] = spd * 0.68

    def _get_winner_speed(self) -> float:
        cfg = getattr(self.parent(), 'config', None)
        if cfg is None and hasattr(self.parent(), 'dashboard'):
            cfg = getattr(self.parent().dashboard, 'config', None)
        try:
            val = float(getattr(cfg, 'wheelWinnerSpeed', 10.0)) if cfg else 10.0
            return max(3.0, min(25.0, val))
        except Exception:
            return 10.0

    def _activate_winner_bounce(self, winner: str):
        """Detaches the winning flyer from the normal stream (spawning it if absent
        because of the 10-flyer cap), places it at a corner, and launches it fast
        and independently inside the panel."""
        if not winner:
            return
        w = max(self.width(), 400)
        h = max(self.height(), 300)

        # Ensure the winner cover exists in _bg_covers (pull from wheel cache if needed)
        if winner not in self._bg_covers:
            wheel_pix = self.wheel._covers.get(winner) if hasattr(self, 'wheel') else None
            if wheel_pix and not wheel_pix.isNull():
                self._bg_covers[winner] = wheel_pix.scaled(
                    110, 110,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation
                )
                if winner not in self._bg_order:
                    self._bg_order.append(winner)

        target_flyer = None
        for f in self._flyers:
            if f["entry"] == winner:
                target_flyer = f
            elif f.get("bouncing"):
                f["bouncing"] = False
                spd = 0.75 + 1.15 * f["depth"]
                f["vx"] = -spd
                f["vy"] = spd * 0.68

        if target_flyer is None:
            # Winner wasn't in the active 10-flyer flock (e.g. >10 slices) — spawn it now!
            target_flyer = self._spawn_flyer(winner, random_pos=False)
            target_flyer["depth"] = 1.0
            target_flyer["size"] = 96
            self._flyers.append(target_flyer)

        target_flyer["bouncing"] = True
        target_flyer["wing_speed"] = 0.28  # brisk energetic wingbeat
        pad_x = target_flyer["size"] * 0.92
        pad_y = target_flyer["size"] * 0.62
        min_x, max_x = pad_x, max(pad_x + 1, w - pad_x)
        min_y, max_y = pad_y, max(pad_y + 1, h - pad_y)
        corners = [
            (min_x, min_y, 1, 1),
            (max_x, min_y, -1, 1),
            (min_x, max_y, 1, -1),
            (max_x, max_y, -1, -1),
        ]
        cx, cy, dx, dy = self._fly_rng.choice(corners)
        target_flyer["x"] = cx
        target_flyer["y"] = cy
        base_angle = math.atan2(dy, dx) + self._fly_rng.uniform(-0.25, 0.25)
        base_spd = self._get_winner_speed()
        speed = base_spd * self._fly_rng.uniform(0.92, 1.12)
        target_flyer["vx"] = abs(math.cos(base_angle) * speed) * dx
        target_flyer["vy"] = abs(math.sin(base_angle) * speed) * dy
        logger.info(
            f"[RODA] Winner flyer bouncing: '{formatDisplayName(winner)}' "
            f"corner=({cx:.0f},{cy:.0f}) speed={speed:.2f} px/frame"
        )
        self.update()

    def retranslateUi(self):
        from aesgard.i18n import t
        if hasattr(self, 'lblWheelTitle'):
            self.lblWheelTitle.setText(t("wheel.title_full"))
        if hasattr(self, 'btnSpin') and not self.wheel.is_spinning and not self._is_loading_covers:
            self.btnSpin.setText(t("wheel.spin"))
        if hasattr(self, 'lblResult') and not self.wheel.is_spinning and not self.winner:
            self.lblResult.setText(t("wheel.result_idle"))
        if hasattr(self, 'btnPlayWinner'):
            self.btnPlayWinner.setText(t("wheel.play_winner"))
        if hasattr(self, 'btnRefresh'):
            self.btnRefresh.setText(t("wheel.new_slices"))
        if hasattr(self, 'btnSkip'):
            self.btnSkip.setText(t("wheel.skip"))
        if hasattr(self, 'btnPrev'):
            self.btnPrev.setText(t("wheel.prev"))
        if hasattr(self, 'chkOnlyInstalled'):
            self.chkOnlyInstalled.setText(t("wheel.only_installed"))
        if hasattr(self, 'btnPauseBg'):
            self.btnPauseBg.setText(t("wheel.bg_resume") if self._bg_paused else t("wheel.bg_pause"))
        if hasattr(self, 'lblCount'):
            self.lblCount.setText(t("wheel.slices_badge", count=len(self.candidates)))

    def _get_screensaver_mode(self) -> str:
        if self._screensaver_override:
            return self._screensaver_override
        p = self.parent()
        while p is not None:
            cfg = getattr(p, "config", None)
            if cfg is not None:
                return (getattr(cfg, "wheelScreensaver", "flying_toasters") or "flying_toasters").strip().lower()
            p = p.parent()
        return "flying_toasters"

    def set_screensaver_mode(self, mode: str):
        """Switches the active After Dark screensaver style immediately."""
        m = (mode or "flying_toasters").strip().lower()
        self._screensaver_override = m
        self._stars.clear()
        self._bubbles.clear()
        self._rain_cols.clear()
        w = max(self.width(), 720)
        h = max(self.height(), 560)
        for f in self._flyers:
            if f.get("bouncing") and self.winner and f["entry"] == self.winner:
                continue
            if m == "starfield":
                f["z"] = self._fly_rng.uniform(0.25, 1.0)
                f["sx"] = self._fly_rng.uniform(-1.0, 1.0)
                f["sy"] = self._fly_rng.uniform(-1.0, 1.0)
            elif m == "fish_tank":
                dir_sign = 1.0 if self._fly_rng.random() < 0.5 else -1.0
                f["vx"] = dir_sign * self._fly_rng.uniform(0.8, 1.7)
                f["vy"] = 0.0
                f["y"] = self._fly_rng.uniform(h * 0.12, h * 0.88)
            elif m == "bouncing_logos":
                ang = self._fly_rng.uniform(0.35, 1.2) + self._fly_rng.choice([0, math.pi * 0.5, math.pi, math.pi * 1.5])
                spd = self._fly_rng.uniform(1.8, 3.2)
                f["vx"] = math.cos(ang) * spd
                f["vy"] = math.sin(ang) * spd
                f["x"] = max(60, min(w - 60, f["x"]))
                f["y"] = max(60, min(h - 60, f["y"]))
            elif m == "matrix_rain":
                f["vx"] = 0.0
                f["vy"] = self._fly_rng.uniform(0.9, 2.0)
            else:  # flying_toasters
                spd = 0.75 + 1.15 * f["depth"]
                f["vx"] = -spd
                f["vy"] = spd * 0.68
        self.update()

    def _ensure_ss_particles(self, mode: str, w: int, h: int):
        if mode == "starfield" and not self._stars:
            self._stars = [
                [self._fly_rng.uniform(-1.0, 1.0), self._fly_rng.uniform(-1.0, 1.0), self._fly_rng.uniform(0.08, 1.0)]
                for _ in range(75)
            ]
        elif mode == "fish_tank" and not self._bubbles:
            self._bubbles = [
                [self._fly_rng.uniform(0, w), self._fly_rng.uniform(0, h), self._fly_rng.uniform(3, 9), self._fly_rng.uniform(0.5, 1.4)]
                for _ in range(28)
            ]
        elif mode == "matrix_rain" and not self._rain_cols:
            cols = max(14, w // 36)
            self._rain_cols = [
                [i * (w / cols) + 12, self._fly_rng.uniform(-h, h), self._fly_rng.uniform(2.5, 6.5), self._fly_rng.randint(5, 13)]
                for i in range(cols)
            ]

    def _step_bg(self):
        if self._bg_paused:
            return
        # Advance perimeter loading flying toaster while covers are loading
        if self._is_loading_covers:
            self._loader_t = (self._loader_t + 0.032) % 4.0
            self._loader_wing_phase = (self._loader_wing_phase + 0.35) % (2.0 * math.pi)
            if not self._flyers:
                self.update()
                return
        if not self._flyers:
            return
        # Gentle sinusoidal pulse for the winning flying toaster (~1.6s breathe cycle)
        self._bg_blink_phase = (self._bg_blink_phase + 0.16) % (2.0 * math.pi)
        self._ss_phase = (self._ss_phase + 0.07) % (2.0 * math.pi)
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        mode = self._get_screensaver_mode()
        self._ensure_ss_particles(mode, w, h)

        # Update ambient particles per mode
        if mode == "starfield":
            for st in self._stars:
                st[2] -= 0.016
                if st[2] <= 0.04:
                    st[0] = self._fly_rng.uniform(-1.0, 1.0)
                    st[1] = self._fly_rng.uniform(-1.0, 1.0)
                    st[2] = 1.0
        elif mode == "fish_tank":
            for b in self._bubbles:
                b[1] -= b[3]
                b[0] += math.sin(self._ss_phase + b[1] * 0.04) * 0.4
                if b[1] < -16:
                    b[1] = h + 12
                    b[0] = self._fly_rng.uniform(0, w)
        elif mode == "matrix_rain":
            for c in self._rain_cols:
                c[1] += c[2]
                if c[1] > h + c[3] * 18:
                    c[1] = self._fly_rng.uniform(-180, -30)
                    c[2] = self._fly_rng.uniform(2.5, 6.5)

        for f in self._flyers:
            is_winner_bounce = f.get("bouncing") and self.winner and f["entry"] == self.winner and not self.wheel.is_spinning
            if is_winner_bounce:
                f["x"] += f["vx"]
                f["y"] += f["vy"]
                f["wing_phase"] = (f["wing_phase"] + f["wing_speed"]) % (2.0 * math.pi)
                # Independent bounce inside window bounds — NEVER leaves the panel!
                pad_x = f["size"] * 0.92
                pad_y = f["size"] * 0.62
                min_x, max_x = pad_x, max(pad_x + 1, w - pad_x)
                min_y, max_y = pad_y, max(pad_y + 1, h - pad_y)
                bounced = False
                if f["x"] <= min_x:
                    f["x"] = min_x
                    f["vx"] = abs(f["vx"])
                    bounced = True
                elif f["x"] >= max_x:
                    f["x"] = max_x
                    f["vx"] = -abs(f["vx"])
                    bounced = True
                if f["y"] <= min_y:
                    f["y"] = min_y
                    f["vy"] = abs(f["vy"])
                    bounced = True
                elif f["y"] >= max_y:
                    f["y"] = max_y
                    f["vy"] = -abs(f["vy"])
                    bounced = True
                if bounced:
                    base_spd = self._get_winner_speed()
                    speed = max(base_spd * 0.85, min(base_spd * 1.25, math.hypot(f["vx"], f["vy"])))
                    ang = math.atan2(f["vy"], f["vx"]) + self._fly_rng.uniform(-0.35, 0.35)
                    f["vx"] = math.cos(ang) * speed
                    f["vy"] = math.sin(ang) * speed
                    if (f["x"] <= min_x and f["vx"] < 0) or (f["x"] >= max_x and f["vx"] > 0):
                        f["vx"] = -f["vx"]
                    if (f["y"] <= min_y and f["vy"] < 0) or (f["y"] >= max_y and f["vy"] > 0):
                        f["vy"] = -f["vy"]
                continue

            if mode == "starfield":
                f["z"] = f.get("z", self._fly_rng.uniform(0.3, 1.0)) - 0.0085
                if f["z"] <= 0.14:
                    f["z"] = 1.0
                    f["sx"] = self._fly_rng.uniform(-0.95, 0.95)
                    f["sy"] = self._fly_rng.uniform(-0.95, 0.95)
                sx = f.get("sx", 0.3)
                sy = f.get("sy", 0.2)
                inv = 1.0 / f["z"]
                f["x"] = (w * 0.5) + sx * w * 0.32 * inv
                f["y"] = (h * 0.5) + sy * h * 0.32 * inv
                f["depth"] = max(0.35, min(1.0, 1.15 - f["z"]))
                continue

            if mode == "fish_tank":
                if abs(f["vx"]) < 0.4:
                    f["vx"] = (1.0 if self._fly_rng.random() < 0.5 else -1.0) * self._fly_rng.uniform(0.8, 1.7)
                f["x"] += f["vx"]
                f["y"] += math.sin(self._ss_phase * 0.9 + f["wing_phase"]) * 0.65
                f["wing_phase"] = (f["wing_phase"] + 0.06) % (2.0 * math.pi)
                margin = f["size"] + 48
                if f["x"] < -margin:
                    f["x"] = w + margin * 0.7
                    f["y"] = self._fly_rng.uniform(h * 0.12, h * 0.88)
                elif f["x"] > w + margin:
                    f["x"] = -margin * 0.7
                    f["y"] = self._fly_rng.uniform(h * 0.12, h * 0.88)
                continue

            if mode == "bouncing_logos":
                f["x"] += f["vx"]
                f["y"] += f["vy"]
                pad = f["size"] * 0.55
                if f["x"] <= pad:
                    f["x"] = pad
                    f["vx"] = abs(f["vx"])
                elif f["x"] >= w - pad:
                    f["x"] = w - pad
                    f["vx"] = -abs(f["vx"])
                if f["y"] <= pad:
                    f["y"] = pad
                    f["vy"] = abs(f["vy"])
                elif f["y"] >= h - pad:
                    f["y"] = h - pad
                    f["vy"] = -abs(f["vy"])
                continue

            if mode == "matrix_rain":
                f["y"] += max(0.8, abs(f["vy"]))
                if f["y"] > h + f["size"] + 40:
                    f["y"] = -f["size"] - self._fly_rng.uniform(10, 120)
                    f["x"] = self._fly_rng.uniform(40, max(50, w - 40))
                continue

            # Default: Flying Toasters
            f["x"] += f["vx"]
            f["y"] += f["vy"]
            f["wing_phase"] = (f["wing_phase"] + f["wing_speed"]) % (2.0 * math.pi)
            margin = f["size"] + 48
            if f["x"] < -margin or f["y"] > h + margin:
                next_entry = self._pick_next_bg_entry(exclude_current=f["entry"])
                new_f = self._spawn_flyer(next_entry, random_pos=False)
                f.update(new_f)
        self.update()

    def _draw_wing(self, painter: QPainter, x: float, y: float, size: float, side: int, flap: float):
        """Draws a classic stylized After Dark wing flapping smoothly on the side of a cover."""
        # side: -1 = left wing, +1 = right wing
        wlen = size * 0.48
        wh = size * 0.24
        lift = flap * size * 0.26  # smooth vertical wingbeat

        wing = QPolygonF([
            QPointF(x, y - wh * 0.3),
            QPointF(x + side * wlen * 0.55, y - wh - lift),
            QPointF(x + side * wlen, y - wh * 0.2 - lift * 0.8),
            QPointF(x + side * wlen * 0.82, y + wh * 0.35 - lift * 0.3),
            QPointF(x + side * wlen * 0.45, y + wh * 0.55),
            QPointF(x, y + wh * 0.45),
        ])
        wing_grad = QLinearGradient(x, y - wh - lift, x + side * wlen, y + wh)
        wing_grad.setColorAt(0.0, QColor("#e0f2fe"))
        wing_grad.setColorAt(0.55, QColor("#94a3b8"))
        wing_grad.setColorAt(1.0, QColor("#475569"))
        painter.setPen(QPen(QColor(226, 232, 240, 200), 1.0))
        painter.setBrush(QBrush(wing_grad))
        painter.drawPolygon(wing)

        # Feather lines
        painter.setPen(QPen(QColor(15, 23, 42, 130), 0.9))
        painter.drawLine(
            QPointF(x + side * wlen * 0.25, y + wh * 0.05),
            QPointF(x + side * wlen * 0.78, y - wh * 0.05 - lift * 0.55)
        )

    def _draw_flying_cover(self, painter: QPainter, f: dict):
        pix = self._bg_covers.get(f["entry"])
        if not pix or pix.isNull():
            return
        size = f["size"]
        depth = f["depth"]
        flap = math.sin(f["wing_phase"])  # -1.0 .. +1.0
        bob_y = -flap * 2.5 * depth       # tiny lift on downstroke

        painter.save()
        painter.translate(f["x"], f["y"] + bob_y)
        painter.rotate(f["tilt"])

        is_winner_flyer = bool(self.winner and f["entry"] == self.winner and not self.wheel.is_spinning)
        pulse = 0.5 + 0.5 * math.sin(self._bg_blink_phase) if is_winner_flyer else 0.0
        if is_winner_flyer:
            painter.setOpacity(0.55 + 0.45 * pulse)  # smooth visible blink/glow
            # Soft golden winner halo behind the flying toaster
            halo_r = size * (0.78 + 0.18 * pulse)
            halo = QRadialGradient(QPointF(0, 0), halo_r)
            halo.setColorAt(0.0, QColor(251, 191, 36, int(130 + 95 * pulse)))
            halo.setColorAt(0.55, QColor(254, 240, 138, int(60 + 60 * pulse)))
            halo.setColorAt(1.0, QColor(251, 191, 36, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(halo))
            painter.drawEllipse(QPointF(0, 0), halo_r, halo_r)
        else:
            painter.setOpacity(0.36 + 0.32 * depth)  # normal depth opacity

        # Draw left & right flapping wings behind the cover
        self._draw_wing(painter, -size * 0.44, -size * 0.04, size, -1, flap)
        self._draw_wing(painter, size * 0.44, -size * 0.04, size, 1, flap)

        # Soft drop shadow
        shadow_rect = QRectF(-size / 2.0 + 4, -size / 2.0 + 6, size, size)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 120))
        painter.drawRoundedRect(shadow_rect, 8, 8)

        # Clipped rounded cover art
        cover_rect = QRectF(-size / 2.0, -size / 2.0, size, size)
        cover_clip = QPainterPath()
        cover_clip.addRoundedRect(cover_rect, 8, 8)
        painter.save()
        painter.setClipPath(cover_clip)
        painter.drawPixmap(cover_rect, pix, QRectF(0, 0, pix.width(), pix.height()))
        painter.restore()

        # Crisp metallic/ice rim border (golden pulsing glow on winner)
        if is_winner_flyer:
            rim_color = QColor("#fef08a") if pulse > 0.5 else QColor("#fbbf24")
            painter.setPen(QPen(rim_color, 2.8 + 1.4 * pulse))
        else:
            painter.setPen(QPen(QColor("#7dd3fc"), 1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(cover_rect, 8, 8)

        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 14.0, 14.0)

        painter.save()
        painter.setClipPath(clip)

        # Base sky gradient (adapts cleanly to Pastel Light vs Arctic Dark theme mode)
        mode = self._get_screensaver_mode()
        self._ensure_ss_particles(mode, max(self.width(), 1), max(self.height(), 1))
        is_light = False
        _p = self.parent()
        while _p is not None:
            _cfg = getattr(_p, "config", None)
            if _cfg is not None:
                is_light = (getattr(_cfg, "themeMode", "dark") or "dark").strip().lower() == "light"
                break
            _p = _p.parent()
        base_grad = QLinearGradient(0, 0, self.width(), self.height())
        if is_light:
            base_grad.setColorAt(0.0, QColor("#e8f1fb"))
            base_grad.setColorAt(0.5, QColor("#dce8f6"))
            base_grad.setColorAt(1.0, QColor("#edf4fc"))
        elif mode == "fish_tank":
            base_grad.setColorAt(0.0, QColor("#042033"))
            base_grad.setColorAt(0.5, QColor("#031526"))
            base_grad.setColorAt(1.0, QColor("#020d19"))
        elif mode == "matrix_rain":
            base_grad.setColorAt(0.0, QColor("#041214"))
            base_grad.setColorAt(0.5, QColor("#030b0d"))
            base_grad.setColorAt(1.0, QColor("#051718"))
        elif mode == "starfield":
            base_grad.setColorAt(0.0, QColor("#02040a"))
            base_grad.setColorAt(1.0, QColor("#050914"))
        else:
            base_grad.setColorAt(0.0, QColor("#091322"))
            base_grad.setColorAt(0.5, QColor("#060c16"))
            base_grad.setColorAt(1.0, QColor("#0b1829"))
        painter.fillRect(self.rect(), base_grad)

        # Ambient background effects for each After Dark screensaver mode
        w_f, h_f = float(self.width()), float(self.height())
        if mode == "starfield":
            cx, cy = w_f * 0.5, h_f * 0.5
            for sx, sy, sz in self._stars:
                px = cx + (sx / sz) * w_f * 0.45
                py = cy + (sy / sz) * h_f * 0.45
                px2 = cx + (sx / min(1.0, sz + 0.04)) * w_f * 0.45
                py2 = cy + (sy / min(1.0, sz + 0.04)) * h_f * 0.45
                alpha = int(max(40, min(230, (1.0 - sz) * 255)))
                painter.setPen(QPen(QColor(224, 242, 254, alpha), max(1.0, (1.0 - sz) * 2.2)))
                painter.drawLine(QPointF(px2, py2), QPointF(px, py))
        elif mode == "fish_tank":
            painter.setPen(QPen(QColor(186, 230, 253, 110), 1.0))
            painter.setBrush(QColor(125, 211, 252, 28))
            for bx, by, br, _ in self._bubbles:
                painter.drawEllipse(QPointF(bx, by), br, br)
        elif mode == "matrix_rain":
            painter.setPen(Qt.PenStyle.NoPen)
            for cx, cy, _, length in self._rain_cols:
                for k in range(length):
                    yy = cy - k * 16.0
                    if -20 <= yy <= h_f + 20:
                        a = max(12, 130 - k * 11)
                        col = QColor(56, 242, 195, a) if k == 0 else QColor(14, 165, 233, int(a * 0.7))
                        painter.setBrush(col)
                        painter.drawRoundedRect(QRectF(cx, yy, 5.0, 11.0), 2.0, 2.0)

        # Draw normal covers first, then the bouncing winner flyer on top
        winner_flyer = None
        for f in self._flyers:
            if f.get("bouncing") and self.winner and f["entry"] == self.winner and not self.wheel.is_spinning:
                winner_flyer = f
                continue
            self._draw_flying_cover(painter, f)
        if winner_flyer is not None:
            self._draw_flying_cover(painter, winner_flyer)

        # Draw perimeter Loading Flying Toaster while slice covers are still loading
        if self._is_loading_covers:
            self._draw_loading_toaster(painter)

        # Very light edge vignette so flyers stay clearly visible while edges frame nicely
        vig = QRadialGradient(QPointF(self.width() / 2.0, self.height() / 2.0), max(self.width(), self.height()) * 0.72)
        if is_light:
            vig.setColorAt(0.0, QColor(240, 246, 253, 0))
            vig.setColorAt(0.75, QColor(220, 232, 246, 18))
            vig.setColorAt(1.0, QColor(198, 216, 236, 65))
        else:
            vig.setColorAt(0.0, QColor(6, 12, 22, 25))
            vig.setColorAt(0.75, QColor(6, 12, 22, 55))
            vig.setColorAt(1.0, QColor(4, 8, 15, 130))
        painter.fillRect(self.rect(), vig)

        painter.restore()

        # Subtle frosted border matching the Arctic theme
        painter.setPen(QPen(QColor("#1e334a"), 1.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 14.0, 14.0)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(10)

        # Header
        headerRow = QHBoxLayout()
        headerRow.setSpacing(8)
        title = QLabel("🐺 RODA DAS PRESAS")
        self.lblWheelTitle = title
        title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title.setStyleSheet("color: #38bdf8; letter-spacing: 0.8px;")

        self.chkOnlyInstalled = QCheckBox("✔ Só instalados")
        self.chkOnlyInstalled.setChecked(True)
        self.chkOnlyInstalled.setToolTip("Quando marcado, a roleta sorteia apenas jogos instalados no PC")
        self.chkOnlyInstalled.setStyleSheet("color: #7dd3fc; font-weight: bold; font-size: 11px;")
        self.chkOnlyInstalled.toggled.connect(self.onlyInstalledToggled.emit)

        self.btnToggleBg = QPushButton("⏸ Fundo")
        self.btnToggleBg.setObjectName("BtnSecondary")
        self.btnToggleBg.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnToggleBg.setToolTip("Pausa ou retoma a animação das capas voadoras")
        self.btnToggleBg.clicked.connect(self.toggle_bg_animation)

        self.lblCount = QLabel(f"{len(self.candidates)} presas na roleta")
        self.lblCount.setStyleSheet(
            "background-color: #0f2238; color: #7dd3fc; border: 1px solid #1e354e; "
            "border-radius: 6px; padding: 3px 10px; font-size: 10px; font-weight: bold;"
        )

        headerRow.addWidget(title)
        headerRow.addStretch()
        headerRow.addWidget(self.chkOnlyInstalled)
        headerRow.addWidget(self.btnToggleBg)
        headerRow.addWidget(self.lblCount)
        layout.addLayout(headerRow)

        # Responsive Spinning Wheel centerpiece
        self.wheel = SpinningWheelWidget(self.candidates, self)
        self.wheel.spinFinished.connect(self._on_spin_finished)
        self.wheel.allCoversLoaded.connect(self._on_all_covers_loaded)
        layout.addWidget(self.wheel, 1)

        # Result Banner
        self.lblResult = QLabel("Gire a roleta para escolher a próxima presa!")
        self.lblResult.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblResult.setWordWrap(True)
        self.lblResult.setStyleSheet("""
            background: rgba(12, 21, 34, 0.9);
            border: 1px solid #1e354e;
            border-radius: 8px;
            padding: 8px 12px;
            font-size: 13px;
            font-weight: bold;
            color: #e2ecf5;
        """)
        layout.addWidget(self.lblResult)

        # Action Controls
        btnRow = QHBoxLayout()
        btnRow.setSpacing(10)

        self.btnSpin = QPushButton("🎡 GIRAR ROLETA!")
        self.btnSpin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnSpin.setFixedHeight(42)
        self.btnSpin.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #10b981);
                color: #ffffff;
                font-weight: 900;
                font-size: 14px;
                border-radius: 10px;
                border: none;
                padding: 0 22px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0369a1, stop:1 #34d399);
            }
            QPushButton:disabled {
                background: #1c2b3d;
                color: #64748b;
            }
        """)
        self.btnSpin.clicked.connect(self.start_spin)
        if self._is_loading_covers:
            self.btnSpin.setEnabled(False)
            self.btnSpin.setText("⏳ Carregando capas...")
        btnRow.addWidget(self.btnSpin, 2)

        self.btnPlayWinner = QPushButton("▶ JOGAR SORTEADO")
        self.btnPlayWinner.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnPlayWinner.setFixedHeight(42)
        self.btnPlayWinner.setEnabled(False)
        self.btnPlayWinner.setToolTip("Inicia (ou instala) o jogo sorteado pela roleta")
        self.btnPlayWinner.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #10b981);
                color: #ffffff;
                font-weight: 900;
                font-size: 13px;
                border-radius: 10px;
                border: none;
                padding: 0 18px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:1 #34d399);
            }
            QPushButton:disabled {
                background: #1c2b3d;
                color: #64748b;
            }
        """)
        self.btnPlayWinner.clicked.connect(self._on_play_winner)
        btnRow.addWidget(self.btnPlayWinner, 1)

        self.btnRefresh = QPushButton("🔀 Novas Fatias")
        self.btnRefresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnRefresh.setFixedHeight(42)
        self.btnRefresh.setObjectName("BtnSecondary")
        self.btnRefresh.setToolTip("Sorteia um novo conjunto de jogos para as fatias da roleta")
        self.btnRefresh.clicked.connect(self.refreshRequested.emit)
        btnRow.addWidget(self.btnRefresh, 1)

        self.btnSkip = QPushButton("⏭ Pular")
        self.btnSkip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnSkip.setFixedHeight(42)
        self.btnSkip.setObjectName("BtnSecondary")
        self.btnSkip.setToolTip("Ignora o jogo atual nesta sessão e atualiza a roleta (não altera o banco)")
        self.btnSkip.clicked.connect(self._on_skip_clicked)
        btnRow.addWidget(self.btnSkip)

        self.btnHistoryPrev = QPushButton("◀ Anterior")
        self.btnHistoryPrev.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnHistoryPrev.setFixedHeight(42)
        self.btnHistoryPrev.setObjectName("BtnSecondary")
        self.btnHistoryPrev.setEnabled(False)
        self.btnHistoryPrev.setToolTip("Volta ao jogo sorteado anteriormente nesta sessão")
        self.btnHistoryPrev.clicked.connect(self._on_history_prev)
        btnRow.addWidget(self.btnHistoryPrev)

        layout.addLayout(btnRow)

    def toggle_bg_animation(self):
        self._bg_paused = not self._bg_paused
        self.btnToggleBg.setText("▶ Fundo" if self._bg_paused else "⏸ Fundo")

    def _on_skip_clicked(self):
        target = self.winner or (self.candidates[0] if self.candidates else "")
        if target:
            logger.info(f"[RODA] Skipped game for session: '{formatDisplayName(target)}'")
            self.skipRequested.emit(target)

    def _on_play_winner(self):
        if self.winner:
            logger.info(f"[RODA] Play winner clicked: '{formatDisplayName(self.winner)}' ({self.winner})")
            self.playRequested.emit(self.winner)

    def _on_history_prev(self):
        if self._history_idx > 0:
            self._history_idx -= 1
            prev_game = self._history[self._history_idx]
            self.winner = prev_game
            self._activate_winner_bounce(prev_game)
            self.btnPlayWinner.setEnabled(True)
            name = formatDisplayName(prev_game)
            plat = detectPlatform(prev_game)
            logger.info(f"[RODA] History step back -> [{self._history_idx + 1}/{len(self._history)}] '{name}' [{plat}]")
            self.lblResult.setText(f"↩ HISTÓRICO: {name} [{plat}]")
            self.btnHistoryPrev.setEnabled(self._history_idx > 0)
            self.winnerSelected.emit(prev_game)

    def _draw_loading_toaster(self, painter: QPainter):
        """Draws a cute cyan/gold loading flying toaster running around the 4 corners."""
        w = max(self.width(), 200)
        h = max(self.height(), 200)
        pad_x, pad_y = 48.0, 42.0
        min_x, max_x = pad_x, max(pad_x + 1, w - pad_x)
        min_y, max_y = pad_y, max(pad_y + 1, h - pad_y)

        t = self._loader_t % 4.0
        if t < 1.0:
            x, y = min_x + (max_x - min_x) * t, min_y
        elif t < 2.0:
            u = t - 1.0
            x, y = max_x, min_y + (max_y - min_y) * u
        elif t < 3.0:
            u = t - 2.0
            x, y = max_x - (max_x - min_x) * u, max_y
        else:
            u = t - 3.0
            x, y = min_x, max_y - (max_y - min_y) * u

        size = 38.0
        flap = math.sin(self._loader_wing_phase)

        painter.save()
        painter.translate(x, y - flap * 2.0)

        # Soft cyan loading glow
        halo = QRadialGradient(QPointF(0, 0), size * 0.95)
        halo.setColorAt(0.0, QColor(56, 189, 248, 175))
        halo.setColorAt(1.0, QColor(56, 189, 248, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(halo))
        painter.drawEllipse(QPointF(0, 0), size * 0.95, size * 0.95)

        # Tiny flapping wings
        self._draw_wing(painter, -size * 0.42, 0, size, -1, flap)
        self._draw_wing(painter, size * 0.42, 0, size, 1, flap)

        # Toaster body
        body = QRectF(-size * 0.46, -size * 0.40, size * 0.92, size * 0.80)
        body_grad = QLinearGradient(body.topLeft(), body.bottomRight())
        body_grad.setColorAt(0.0, QColor("#0ea5e9"))
        body_grad.setColorAt(1.0, QColor("#1e3a8a"))
        painter.setPen(QPen(QColor("#fef08a"), 2.0))
        painter.setBrush(QBrush(body_grad))
        painter.drawRoundedRect(body, 8, 8)

        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Segoe UI Emoji", 13))
        painter.drawText(body, Qt.AlignmentFlag.AlignCenter, "⏳")

        painter.restore()

    def _on_all_covers_loaded(self, gen: int):
        if gen == self.wheel._cover_gen:
            self._is_loading_covers = False
            logger.info(f"[RODA] Loaded {len(self.wheel._covers)}/{len(self.candidates)} slice covers (gen={gen}). Spin enabled.")
            if not self.wheel.is_spinning and self.candidates:
                from aesgard.i18n import t
                self.btnSpin.setEnabled(True)
                self.btnSpin.setText(t("wheel.spin"))
            self.update()

    def set_candidates(self, candidates: list[str]):
        self.candidates = list(candidates) if candidates else []
        logger.info(f"[RODA] Setting {len(self.candidates)} wheel slice candidates.")
        self._is_loading_covers = bool(self.candidates)
        self._loader_t = 0.0
        if self._is_loading_covers:
            from aesgard.i18n import t
            self.btnSpin.setEnabled(False)
            self.btnSpin.setText(t("wheel.loading"))
        else:
            from aesgard.i18n import t
            self.btnSpin.setEnabled(False)
            self.btnSpin.setText(t("wheel.spin"))
        if self.winner and self.winner not in self.candidates:
            self.winner = None
            self.btnPlayWinner.setEnabled(False)
        keep = set(self.candidates)
        self._bg_covers = {k: v for k, v in self._bg_covers.items() if k in keep}
        self._bg_order = [e for e in self._bg_order if e in keep]
        # Keep at most one active flyer per unique remaining cover
        seen = set()
        dedup_flyers = []
        for f in self._flyers:
            if f["entry"] in keep and f["entry"] not in seen:
                seen.add(f["entry"])
                dedup_flyers.append(f)
        self._flyers = dedup_flyers
        self.wheel.set_candidates(self.candidates)
        self.lblCount.setText(f"{len(self.candidates)} presas na roleta")
        if not self.wheel.is_spinning:
            from aesgard.i18n import t
            self.lblResult.setText(t("wheel.result_refreshed"))
            self.lblResult.setStyleSheet("""
                background: rgba(12, 21, 34, 0.9);
                border: 1px solid #1e354e;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
                font-weight: bold;
                color: #cbd5e1;
            """)

    def start_spin(self):
        if self.wheel.is_spinning or self._is_loading_covers or not self.candidates:
            return
        self._reset_bouncing_flyers()
        self._play_spin_music()
        self.winner = None
        self.btnSpin.setEnabled(False)
        self.btnPlayWinner.setEnabled(False)
        self.btnRefresh.setEnabled(False)
        from aesgard.i18n import t
        self.lblResult.setText(t("wheel.result_spinning"))
        self.lblResult.setStyleSheet("""
            background: rgba(30, 41, 59, 0.9);
            border: 1px solid #00f2fe;
            border-radius: 8px;
            padding: 8px 12px;
            font-size: 13px;
            font-weight: bold;
            color: #38bdf8;
        """)
        try:
            from aesgard.web_overlay import update_overlay_game
            update_overlay_game("Girando a roleta...", "ROLETA", "", status="🌀 SORTEANDO NA LIVE")
        except Exception:
            pass
        self.wheel.start_spin()

    def _on_spin_finished(self, winner: str):
        self._stop_spin_music()
        self.winner = winner
        self._activate_winner_bounce(winner)
        if winner and (not self._history or self._history[-1] != winner):
            self._history.append(winner)
            if len(self._history) > 10:
                self._history = self._history[-10:]
        self._history_idx = len(self._history) - 1
        self.btnHistoryPrev.setEnabled(self._history_idx > 0)
        self.btnSpin.setEnabled(True)
        self.btnPlayWinner.setEnabled(bool(winner))
        self.btnRefresh.setEnabled(True)
        name = formatDisplayName(winner)
        plat = detectPlatform(winner)
        logger.info(f"[RODA] Spin finished! Winner: '{name}' [{plat}] (raw={winner})")
        from aesgard.i18n import t
        if plat and plat.lower() not in ("exodos", "dosbox"):
            self.lblResult.setText(t("wheel.winner_with_plat", name=name, plat=plat))
        else:
            self.lblResult.setText(t("wheel.winner", name=name))
        self.lblResult.setStyleSheet("""
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(16, 185, 129, 0.2), stop:1 rgba(6, 182, 212, 0.2));
            border: 2px solid #10b981;
            border-radius: 8px;
            padding: 8px 12px;
            font-size: 13px;
            font-weight: 900;
            color: #34d399;
        """)
        self.winnerSelected.emit(winner)


class WheelOfFortuneDialog(QDialog):
    """Modern modal dialog containing the spinning wheel and selection controls."""

    def __init__(self, candidates: list[str], parent=None):
        super().__init__(parent)
        self.candidates = candidates
        self.winner = None
        self.setWindowTitle("Canino Gaming - Roda das Presas")
        self.setFixedSize(520, 640)
        self.setStyleSheet("""
            QDialog {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #070d14, stop:0.5 #0c1524, stop:1 #0f2238);
            }
        """)

        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        # Header
        title = QLabel("🐺 RODA DAS PRESAS")
        self.lblWheelTitle = title
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: 900; color: #38bdf8; letter-spacing: 1px;")
        layout.addWidget(title)

        subtitle = QLabel("Gire a roda e deixe o instinto do Yukon escolher a próxima presa da live!")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet("font-size: 11px; color: #94a3b8;")
        layout.addWidget(subtitle)

        # Wheel Widget
        self.wheel = SpinningWheelWidget(self.candidates, self)
        self.wheel.setMinimumSize(440, 440)
        self.wheel.spinFinished.connect(self._on_spin_finished)
        layout.addWidget(self.wheel, alignment=Qt.AlignmentFlag.AlignCenter)

        # Result display
        self.lbl_result = QLabel("Clique no botão abaixo para girar!")
        self.lbl_result.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_result.setStyleSheet("""
            background: rgba(12, 21, 34, 0.9);
            border: 1px solid #1e354e;
            border-radius: 8px;
            padding: 8px;
            font-size: 13px;
            font-weight: bold;
            color: #f0f6fc;
        """)
        layout.addWidget(self.lbl_result)

        # Buttons
        btn_box = QHBoxLayout()
        btn_box.setSpacing(12)

        self.btn_spin = QPushButton("🐺 GIRAR RODA SELVAGEM!")
        self.btn_spin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_spin.setFixedHeight(44)
        self.btn_spin.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #10b981);
                color: #ffffff;
                font-weight: 900;
                font-size: 14px;
                border-radius: 10px;
                border: none;
                padding: 0 20px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0369a1, stop:1 #34d399);
            }
            QPushButton:disabled {
                background: #1c2b3d;
                color: #64748b;
            }
        """)
        self.btn_spin.clicked.connect(self._start_spin)
        btn_box.addWidget(self.btn_spin)

        self.btn_choose = QPushButton("▶ Caçar Esta Presa")
        self.btn_choose.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_choose.setFixedHeight(44)
        self.btn_choose.setEnabled(False)
        self.btn_choose.setStyleSheet("""
            QPushButton {
                background: #10b981;
                color: #ffffff;
                font-weight: 900;
                font-size: 13px;
                border-radius: 10px;
                border: none;
                padding: 0 16px;
            }
            QPushButton:hover {
                background: #059669;
            }
            QPushButton:disabled {
                background: #1c2b3d;
                color: #64748b;
            }
        """)
        self.btn_choose.clicked.connect(self.accept)
        btn_box.addWidget(self.btn_choose)

        layout.addLayout(btn_box)

    def _start_spin(self):
        self.btn_spin.setEnabled(False)
        self.btn_choose.setEnabled(False)
        self.lbl_result.setText("🌀 Girando a roda...")
        self.lbl_result.setStyleSheet("""
            background: rgba(30, 41, 59, 0.9);
            border: 1px solid #00f2fe;
            border-radius: 8px;
            padding: 8px;
            font-size: 13px;
            font-weight: bold;
            color: #38bdf8;
        """)
        self.wheel.start_spin()

    def _on_spin_finished(self, winner: str):
        self.winner = winner
        self.btn_spin.setEnabled(True)
        self.btn_spin.setText("🔄 Girar Novamente")
        self.btn_choose.setEnabled(True)
        name = formatDisplayName(winner)
        plat = detectPlatform(winner)
        self.lbl_result.setText(f"🎉 VENCEDOR: {name} [{plat}]")
        self.lbl_result.setStyleSheet("""
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(16, 185, 129, 0.2), stop:1 rgba(6, 182, 212, 0.2));
            border: 2px solid #10b981;
            border-radius: 8px;
            padding: 8px;
            font-size: 14px;
            font-weight: 900;
            color: #34d399;
        """)

    def get_winner(self) -> str | None:
        return self.winner
