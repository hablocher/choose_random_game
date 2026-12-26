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
    QSizePolicy
)

from aesgard.ui import formatDisplayName, detectPlatform
from aesgard.sound import get_sound_manager

logger = logging.getLogger(__name__)


class SpinningWheelWidget(QWidget):
    """Stylized Wheel of Fortune widget with clipped game covers, LED rim lights,
    winner glow, glass reflection, and smooth ease-out physics."""
    spinFinished = pyqtSignal(str)
    coverReady = pyqtSignal(int, str, object)  # (generation, game_entry, QImage)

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

        # Center emblem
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


class WheelPanelWidget(QFrame):
    """Embedded centerpiece Wheel of Fortune panel displayed directly on the main screen,
    with a gentle, slow Ken Burns crossfade background built from the slice covers."""
    winnerSelected = pyqtSignal(str)
    refreshRequested = pyqtSignal()

    def __init__(self, candidates: list[str], parent=None):
        super().__init__(parent)
        self.candidates = list(candidates) if candidates else []
        self.winner = None
        self.setObjectName("WheelPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        # Gentle animated background state (zero flashing / slow Ken Burns crossfade)
        self._bg_covers: dict[str, QPixmap] = {}
        self._bg_order: list[str] = []
        self._bg_idx = 0
        self._bg_curr: str | None = None
        self._bg_next: str | None = None
        self._bg_fade = 0.0          # 0.0 -> 1.0 crossfade progress
        self._bg_is_fading = False
        self._bg_phase = 0.0         # continuous slow drift/zoom phase
        self._bg_hold_ticks = 0      # holds current cover for ~7s before gentle fade

        self._bg_timer = QTimer(self)
        self._bg_timer.setInterval(50)  # smooth 20 FPS, gentle & low CPU
        self._bg_timer.timeout.connect(self._step_bg)
        self._bg_timer.start()

        self._build_ui()

    def register_bg_cover(self, entry: str, pix: QPixmap):
        """Stores a softly downscaled copy of a cover for smooth bokeh background rendering."""
        if not pix or pix.isNull():
            return
        # Tiny smooth downscale creates natural soft bokeh at ~0% CPU cost when upscaled
        soft_pix = pix.scaled(
            48, 48,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation
        )
        self._bg_covers[entry] = soft_pix
        if entry not in self._bg_order:
            self._bg_order.append(entry)
        if self._bg_curr is None:
            self._bg_curr = entry
            self.update()

    def stop_bg_animation(self):
        if hasattr(self, '_bg_timer') and self._bg_timer:
            self._bg_timer.stop()

    def _step_bg(self):
        # Very slow sinusoidal drift (~25s full cycle)
        self._bg_phase = (self._bg_phase + 0.012) % (2.0 * math.pi)

        if len(self._bg_order) >= 2:
            if self._bg_is_fading:
                # ~2.5s smooth crossfade (50 ticks * 50ms)
                self._bg_fade += 0.02
                if self._bg_fade >= 1.0:
                    self._bg_curr = self._bg_next
                    self._bg_next = None
                    self._bg_fade = 0.0
                    self._bg_is_fading = False
                    self._bg_hold_ticks = 0
            else:
                self._bg_hold_ticks += 1
                # Hold each cover calmly for ~7 seconds (140 ticks * 50ms)
                if self._bg_hold_ticks >= 140:
                    self._bg_idx = (self._bg_idx + 1) % len(self._bg_order)
                    nxt = self._bg_order[self._bg_idx]
                    if nxt == self._bg_curr and len(self._bg_order) > 1:
                        self._bg_idx = (self._bg_idx + 1) % len(self._bg_order)
                        nxt = self._bg_order[self._bg_idx]
                    self._bg_next = nxt
                    self._bg_fade = 0.0
                    self._bg_is_fading = True

        if self._bg_curr is not None:
            self.update()

    def _draw_soft_cover(self, painter: QPainter, pix: QPixmap, opacity: float, phase_offset: float):
        if not pix or pix.isNull() or opacity <= 0.005:
            return
        w = self.width()
        h = self.height()
        # Gentle Ken Burns zoom (1.08 -> 1.16) and tiny horizontal/vertical drift
        zoom = 1.12 + 0.04 * math.sin(self._bg_phase + phase_offset)
        dx = 12.0 * math.sin(self._bg_phase * 0.7 + phase_offset)
        dy = 8.0 * math.cos(self._bg_phase * 0.5 + phase_offset)

        tw = w * zoom
        th = h * zoom
        # Keep aspect fill
        pw, ph = pix.width(), pix.height()
        if pw > 0 and ph > 0:
            scale = max(tw / pw, th / ph)
            dw, dh = pw * scale, ph * scale
        else:
            dw, dh = tw, th

        x = (w - dw) / 2.0 + dx
        y = (h - dh) / 2.0 + dy

        painter.save()
        painter.setOpacity(opacity)
        painter.drawPixmap(QRectF(x, y, dw, dh), pix, QRectF(0, 0, pw, ph))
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

        # Base dark Yukon Night fill
        base_grad = QLinearGradient(0, 0, 0, self.height())
        base_grad.setColorAt(0.0, QColor(12, 21, 34, 240))
        base_grad.setColorAt(1.0, QColor(7, 13, 22, 248))
        painter.fillRect(self.rect(), base_grad)

        # Crossfading soft-bokeh slice covers (calm, low opacity, never flashy)
        curr_pix = self._bg_covers.get(self._bg_curr) if self._bg_curr else None
        next_pix = self._bg_covers.get(self._bg_next) if self._bg_next else None

        if curr_pix:
            # Smoothstep ease-in-out curve for the fade
            t = max(0.0, min(1.0, self._bg_fade))
            smooth_t = t * t * (3.0 - 2.0 * t)
            base_alpha = 0.28
            self._draw_soft_cover(painter, curr_pix, base_alpha * (1.0 - smooth_t if next_pix else 1.0), 0.0)
            if next_pix:
                self._draw_soft_cover(painter, next_pix, base_alpha * smooth_t, 1.8)

        # Deep atmospheric vignette overlay to guarantee crisp wheel & text contrast
        vig = QRadialGradient(QPointF(self.width() / 2.0, self.height() / 2.0), max(self.width(), self.height()) * 0.65)
        vig.setColorAt(0.0, QColor(7, 13, 22, 130))
        vig.setColorAt(0.65, QColor(7, 13, 22, 185))
        vig.setColorAt(1.0, QColor(5, 9, 16, 232))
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
        title = QLabel("🎡 RODA DA FORTUNA")
        title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title.setStyleSheet("color: #38bdf8; letter-spacing: 0.8px;")

        self.lblCount = QLabel(f"{len(self.candidates)} presas na roleta")
        self.lblCount.setStyleSheet(
            "background-color: #0f2238; color: #7dd3fc; border: 1px solid #1e354e; "
            "border-radius: 6px; padding: 3px 10px; font-size: 10px; font-weight: bold;"
        )

        headerRow.addWidget(title)
        headerRow.addStretch()
        headerRow.addWidget(self.lblCount)
        layout.addLayout(headerRow)

        # Responsive Spinning Wheel centerpiece
        self.wheel = SpinningWheelWidget(self.candidates, self)
        self.wheel.spinFinished.connect(self._on_spin_finished)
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
        btnRow.addWidget(self.btnSpin, 2)

        self.btnRefresh = QPushButton("🔀 Novas Fatias")
        self.btnRefresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnRefresh.setFixedHeight(42)
        self.btnRefresh.setObjectName("BtnSecondary")
        self.btnRefresh.setToolTip("Sorteia um novo conjunto de jogos para as fatias da roleta")
        self.btnRefresh.clicked.connect(self.refreshRequested.emit)
        btnRow.addWidget(self.btnRefresh, 1)

        layout.addLayout(btnRow)

    def set_candidates(self, candidates: list[str]):
        self.candidates = list(candidates) if candidates else []
        keep = set(self.candidates)
        self._bg_covers = {k: v for k, v in self._bg_covers.items() if k in keep}
        self._bg_order = [e for e in self._bg_order if e in keep]
        if self._bg_curr not in keep:
            self._bg_curr = self._bg_order[0] if self._bg_order else None
            self._bg_next = None
            self._bg_fade = 0.0
            self._bg_is_fading = False
            self._bg_idx = 0
        self.wheel.set_candidates(self.candidates)
        self.lblCount.setText(f"{len(self.candidates)} presas na roleta")
        if not self.wheel.is_spinning:
            self.lblResult.setText("Fatias atualizadas! Clique em Girar Roleta.")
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
        if self.wheel.is_spinning or not self.candidates:
            return
        self.btnSpin.setEnabled(False)
        self.btnRefresh.setEnabled(False)
        self.lblResult.setText("🌀 Girando a roleta...")
        self.lblResult.setStyleSheet("""
            background: rgba(30, 41, 59, 0.9);
            border: 1px solid #00f2fe;
            border-radius: 8px;
            padding: 8px 12px;
            font-size: 13px;
            font-weight: bold;
            color: #38bdf8;
        """)
        self.wheel.start_spin()

    def _on_spin_finished(self, winner: str):
        self.winner = winner
        self.btnSpin.setEnabled(True)
        self.btnRefresh.setEnabled(True)
        name = formatDisplayName(winner)
        plat = detectPlatform(winner)
        self.lblResult.setText(f"🎉 SORTEADO: {name} [{plat}]")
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
        self.setWindowTitle("Canino Gaming - Roda da Fortuna Selvagem")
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
        title = QLabel("🐺 RODA DA FORTUNA SELVAGEM")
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
