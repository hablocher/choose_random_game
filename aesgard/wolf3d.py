# -*- coding: utf-8 -*-
"""
3D Arctic wolf head renderer for Canino Gaming.
Shared across Roda das Presas, Presa Sorteada, Curtain (F10), and Starting Soon (F9).
Supports 3 polygon detail levels via set_wolf_3d_detail(1|2|3).
"""
import math
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF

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
