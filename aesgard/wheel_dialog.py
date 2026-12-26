"""
Wheel of Fortune (Roda da Fortuna) dialog for Choose Random Game.
Provides an interactive spinning wheel with smooth deceleration animation,
tick sounds (optional / visual ticks), and custom candidate slices.
"""

import math
import random
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPointF, QRectF
from PyQt6.QtGui import (
    QColor, QPainter, QBrush, QPen, QFont, QPainterPath, QLinearGradient, QPolygonF
)
from PyQt6.QtWidgets import (
    QDialog, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget,
    QSizePolicy
)

from aesgard.ui import formatDisplayName, detectPlatform
from aesgard.sound import get_sound_manager


class SpinningWheelWidget(QWidget):
    """Custom QWidget that draws a segmented spinning wheel with ease-out animation."""
    spinFinished = pyqtSignal(str)

    # Caninos Brancos Arctic, Northern Lights & Klondike Gold palette
    PALETTE = [
        QColor("#38bdf8"), QColor("#0284c7"), QColor("#10b981"), QColor("#f59e0b"),
        QColor("#059669"), QColor("#7dd3fc"), QColor("#d97706"), QColor("#1d4ed8"),
        QColor("#34d399"), QColor("#b45309"), QColor("#60a5fa"), QColor("#0d9488")
    ]

    def __init__(self, candidates: list[str], parent=None):
        super().__init__(parent)
        self.candidates = list(candidates) if candidates else ["Jogo 1", "Jogo 2", "Jogo 3"]
        self.angle = 0.0  # Current rotation angle in degrees
        self.angular_velocity = 0.0
        self.is_spinning = False
        self._last_slice_idx = -1
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # Animation timer (approx 60 FPS)
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._step_spin)

    def set_candidates(self, candidates: list[str]):
        """Updates the wheel slices dynamically when not spinning."""
        if self.is_spinning:
            return
        self.candidates = list(candidates) if candidates else ["Jogo 1", "Jogo 2", "Jogo 3"]
        self._last_slice_idx = -1
        self.update()

    def start_spin(self):
        if self.is_spinning:
            return
        self.is_spinning = True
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
            # Play tick sound whenever the top pointer crosses into a new slice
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
            # Stopped
            self.angular_velocity = 0.0
            self.timer.stop()
            self.is_spinning = False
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

        w = self.width()
        h = self.height()
        size = min(w, h) - 40
        center_x = w / 2.0
        center_y = h / 2.0
        radius = size / 2.0

        n = len(self.candidates)
        slice_angle = 360.0 / n if n > 0 else 360.0

        # Draw outer glowing ring
        ring_pen = QPen(QColor("#00f2fe"), 6)
        painter.setPen(ring_pen)
        painter.setBrush(QBrush(QColor("#0f172a")))
        painter.drawEllipse(QPointF(center_x, center_y), radius + 8, radius + 8)

        # Outer rim bolts
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor("#38bdf8")))
        for i in range(16):
            bolt_deg = math.radians(i * (360 / 16))
            bx = center_x + (radius + 8) * math.cos(bolt_deg)
            by = center_y + (radius + 8) * math.sin(bolt_deg)
            painter.drawEllipse(QPointF(bx, by), 3, 3)
        painter.restore()

        # Draw Wheel Slices
        rect = QRectF(center_x - radius, center_y - radius, radius * 2, radius * 2)
        font_pt = max(7, min(10, int(radius / 18)))

        for i, cand in enumerate(self.candidates):
            start_deg = (self.angle + i * slice_angle) % 360.0
            color = self.PALETTE[i % len(self.PALETTE)]
            
            # Subtle gradient for 3D slice effect
            slice_path = QPainterPath()
            slice_path.moveTo(center_x, center_y)
            slice_path.arcTo(rect, start_deg, slice_angle)
            slice_path.closeSubpath()

            painter.setPen(QPen(QColor("#090d16"), 2))
            painter.setBrush(QBrush(color))
            painter.drawPath(slice_path)

            # Draw candidate label along slice radius
            painter.save()
            painter.translate(center_x, center_y)
            painter.rotate(-(start_deg + slice_angle / 2.0))

            label = formatDisplayName(cand)
            max_chars = 20 if radius >= 180 else 15
            if len(label) > max_chars:
                label = label[:max_chars - 2] + ".."

            painter.setPen(QColor("#ffffff"))
            font = QFont("Segoe UI", font_pt, QFont.Weight.Bold)
            painter.setFont(font)
            # Text position along the arm
            text_rect = QRectF(radius * 0.28, -12, radius * 0.66, 24)
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
            painter.restore()

        # Center Hub (metallic dome)
        hub_radius = radius * 0.22
        hub_grad = QLinearGradient(center_x - hub_radius, center_y - hub_radius, center_x + hub_radius, center_y + hub_radius)
        hub_grad.setColorAt(0.0, QColor("#334155"))
        hub_grad.setColorAt(0.5, QColor("#0f172a"))
        hub_grad.setColorAt(1.0, QColor("#1e293b"))

        painter.setPen(QPen(QColor("#00f2fe"), 3))
        painter.setBrush(QBrush(hub_grad))
        painter.drawEllipse(QPointF(center_x, center_y), hub_radius, hub_radius)

        # Center neon icon / text
        painter.setPen(QColor("#38bdf8"))
        painter.setFont(QFont("Segoe UI", 12, QFont.Weight.ExtraBold))
        painter.drawText(QRectF(center_x - hub_radius, center_y - hub_radius, hub_radius * 2, hub_radius * 2),
                         Qt.AlignmentFlag.AlignCenter, "⚡")

        # Pointer Arrow at Top (pointing down into the rim)
        pointer = QPolygonF([
            QPointF(center_x, center_y - radius + 10),       # Tip pointing down
            QPointF(center_x - 14, center_y - radius - 16), # Left ear
            QPointF(center_x + 14, center_y - radius - 16)  # Right ear
        ])
        painter.setPen(QPen(QColor("#ffffff"), 2))
        painter.setBrush(QBrush(QColor("#ef4444")))
        painter.drawPolygon(pointer)


class WheelPanelWidget(QFrame):
    """Embedded centerpiece Wheel of Fortune panel displayed directly on the main screen."""
    winnerSelected = pyqtSignal(str)
    refreshRequested = pyqtSignal()

    def __init__(self, candidates: list[str], parent=None):
        super().__init__(parent)
        self.candidates = list(candidates) if candidates else []
        self.winner = None
        self.setObjectName("HeroCard")
        self._build_ui()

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
