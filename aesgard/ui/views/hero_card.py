# -*- coding: utf-8 -*-
"""
Hero Card (Presa Sorteada) Component for Canino Gaming.
The primary spotlight picker featuring random selection, roulette animation,
HowLongToBeat metadata badge, mystery box mode, challenges, and stream suite actions.
"""
import math
import random
import threading
import logging
from PyQt6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QGridLayout, QButtonGroup, QScrollArea, QWidget,
    QLabel, QPushButton, QComboBox, QMessageBox, QInputDialog, QLineEdit
)
from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap, QImage, QColor, QPainter, QPen, QLinearGradient, QRadialGradient, QBrush, QPolygonF

from aesgard.gameutil import (
    executeGame, installGame, openGameFolder, findGameIcon, chooseGame,
    linkPrefix, exodosPrefix
)
from aesgard.playnite import PLAYNITE_PREFIX
from aesgard.database import (
    findGameInfo, setFavorite, setFinished, setGameUserMeta, getGameUserMeta, getDatabaseStats,
    getInstalledGamesSet, getUninstalledGamesSet, getFavoriteGamesSet, getPlayedGamesSet
)
from aesgard.steam_reviews import (
    get_cached_steam_review, fetch_steam_review, format_steam_badge_style
)
from aesgard.ui import formatDisplayName, detectPlatform, getPlatformColor, extractChannelHandle
from aesgard.intel_dialog import GameIntelDialog
from aesgard.hltb import (
    get_cached_hltb, fetch_hltb_data, format_hltb_duration, get_duration_badge_style,
    clean_title_for_hltb, get_all_cached_durations, preload_hltb_cache
)
from aesgard.web_overlay import update_overlay_game
from aesgard.card_generator import generate_live_card
from aesgard.sound import get_sound_manager
from aesgard.vibe import filter_games_by_vibe, generate_curator_pitch
from aesgard.challenges import get_random_challenge, set_active_challenge, clear_challenge
from aesgard.bingo import LiveBingoDialog
from aesgard.chat_bot import get_chat_bot
from aesgard.achievements import unlock_achievement
from aesgard.backup import backup_game_saves

logger = logging.getLogger(__name__)


class HeroCubeSpinnerWidget(QWidget):
    """3D rotating biting Arctic wolf displayed over the cover while Presa Sorteada is rolling."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._angle = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(25)  # smooth ~40 FPS
        self._timer.timeout.connect(self._step)
        self.hide()

    def start(self):
        self.raise_()
        self.show()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        self.hide()

    def _step(self):
        self._angle = (self._angle + 0.11) % (2.0 * math.pi)
        self.update()

    def paintEvent(self, event):
        from aesgard.wheel_dialog import draw_3d_wolf
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0 + 4.0

        # Translucent dark veil so the 3D wolf pops cleanly over the cover
        painter.fillRect(self.rect(), QColor(5, 11, 20, 185))
        scale = min(w, h) * 0.34
        draw_3d_wolf(painter, cx, cy, scale, self._angle)
        painter.end()


class HeroRevealEffectWidget(QWidget):
    """Lightweight transparent overlay rendering 4 combinable reveal effects:
    1. Shimmer sweep + Aurora frame glow
    2. Ice & Klondike Gold particle burst
    3. Luminous shockwave pulse ring
    4. Wolf paw trail crossing the cover
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._progress = 1.0
        self._active = False
        self._opts = (True, True, True, False)  # shimmer, particles, pulse_ring, paw_trail
        self._particles = []
        self._rng = random.Random()
        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS smooth & light
        self._timer.timeout.connect(self._step)
        self.hide()

    def trigger(self, shimmer=True, particles=True, pulse_ring=True, paw_trail=False):
        if not (shimmer or particles or pulse_ring or paw_trail):
            return
        self._opts = (shimmer, particles, pulse_ring, paw_trail)
        self._progress = 0.0
        self._active = True
        self._particles = []
        if particles:
            cx, cy = self.width() / 2.0, self.height() / 2.0
            for _ in range(22):
                ang = self._rng.uniform(0.0, 2.0 * math.pi)
                spd = self._rng.uniform(2.2, 5.2)
                self._particles.append({
                    "x": cx, "y": cy,
                    "vx": math.cos(ang) * spd,
                    "vy": math.sin(ang) * spd - 0.8,
                    "r": self._rng.uniform(2.5, 5.5),
                    "color": self._rng.choice(["#38bdf8", "#7dd3fc", "#34d399", "#fbbf24", "#fef08a"]),
                })
        self.raise_()
        self.show()
        self._timer.start()

    def _step(self):
        self._progress += 0.028  # ~1.2s total
        for p in self._particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["vy"] += 0.08  # gentle gravity
        if self._progress >= 1.0:
            self._progress = 1.0
            self._active = False
            self._timer.stop()
            self.hide()
        else:
            self.update()

    def paintEvent(self, event):
        if not self._active:
            return
        shimmer, particles, pulse_ring, paw_trail = self._opts
        t = self._progress
        fade = max(0.0, 1.0 - t)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 3. Luminous shockwave pulse ring
        if pulse_ring:
            r = 24.0 + (min(w, h) * 0.62) * t
            ring_color = QColor("#38bdf8" if t < 0.5 else "#34d399")
            ring_color.setAlpha(int(210 * fade))
            painter.setPen(QPen(ring_color, 3.5 * fade + 0.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), r, r)

        # 1. Shimmer sweep + Aurora frame glow
        if shimmer:
            border_c = QColor("#fbbf24" if t > 0.6 else "#38bdf8")
            border_c.setAlpha(int(220 * fade))
            painter.setPen(QPen(border_c, 3.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(2, 2, w - 4, h - 4), 10, 10)

            sx = -w * 0.4 + (w * 1.8) * t
            grad = QLinearGradient(sx - 30, 0, sx + 30, h)
            grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            grad.setColorAt(0.5, QColor(224, 242, 254, int(135 * fade)))
            grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(self.rect(), QBrush(grad))

        # 2. Ice & Klondike Gold particle burst
        if particles:
            painter.setPen(Qt.PenStyle.NoPen)
            for p in self._particles:
                c = QColor(p["color"])
                c.setAlpha(int(230 * fade))
                painter.setBrush(QBrush(c))
                painter.drawEllipse(QPointF(p["x"], p["y"]), p["r"], p["r"])

        # 4. Wolf paw trail crossing diagonally
        if paw_trail:
            painter.setFont(QFont("Segoe UI Emoji", 14))
            steps = 5
            for i in range(steps):
                appear = i / float(steps)
                if t >= appear:
                    alpha = max(0.0, 1.0 - (t - appear) * 1.4)
                    if alpha > 0.02:
                        px = 14 + (w - 36) * (i / float(steps - 1))
                        py = h - 22 - (h - 46) * (i / float(steps - 1)) + (8 if i % 2 else -8)
                        c = QColor(125, 211, 252, int(230 * alpha))
                        painter.setPen(c)
                        painter.drawText(QPointF(px, py), "🐾")


class HeroCardWidget(QFrame):
    """Component for the primary random game spotlight card and associated actions."""
    hltbLoaded = pyqtSignal(int, str, str, str, object)
    steamReviewLoaded = pyqtSignal(int, str, object)

    def __init__(self, dashboard, parent=None):
        super().__init__(parent)
        self.dashboard = dashboard
        self.isMysteryMode = False
        self.mysteryRevealed = False
        self._rouletteTimer = None
        self._rouletteTicks = 0
        self._hltbRequestSeq = 0
        self._steamRequestSeq = 0
        self._hltbTimeoutTimer = QTimer(self)
        self._hltbTimeoutTimer.setSingleShot(True)
        self._hltbTimeoutTimer.timeout.connect(self._on_hltb_ui_timeout)
        self.hltbLoaded.connect(self._on_hltb_loaded)
        self.steamReviewLoaded.connect(self._on_steam_review_loaded)
        self._build_ui()

    def _make_section_card(self, title: str):
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background-color: rgba(10, 18, 30, 190);
                border: 1px solid #1a2f46;
                border-radius: 10px;
            }
            QLabel {
                background: transparent;
                border: none;
            }
        """)
        v = QVBoxLayout(card)
        v.setContentsMargins(10, 8, 10, 10)
        v.setSpacing(6)
        if title:
            lbl = QLabel(title)
            lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            lbl.setStyleSheet("color: #7dd3fc; letter-spacing: 0.7px;")
            v.addWidget(lbl)
        return card, v

    def _build_ui(self):
        self.setObjectName("HeroCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }")
        outer.addWidget(scroll)

        content_widget = QWidget()
        layout = QVBoxLayout(content_widget)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(10)
        scroll.setWidget(content_widget)

        # =====================================================================
        # 1. Header & Spotlight Identity
        # =====================================================================
        heroHeader = QHBoxLayout()
        headerText = QLabel("🐺 PRESA SORTEADA")
        headerText.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        headerText.setStyleSheet("color: #38bdf8; letter-spacing: 0.8px;")

        self.hltbBadge = QLabel("⏱️ HLTB: --")
        self.hltbBadge.setObjectName("HltbBadge")
        self.hltbBadge.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;"
        )

        heroHeader.addWidget(headerText)
        heroHeader.addStretch()
        heroHeader.addWidget(self.hltbBadge)
        layout.addLayout(heroHeader)

        # Cover Image Box
        imgFrame = QFrame()
        imgFrame.setObjectName("CoverFrame")
        imgLayout = QVBoxLayout(imgFrame)
        imgLayout.setContentsMargins(4, 4, 4, 4)

        self.imageLabel = QLabel()
        self.imageLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cfg = getattr(self.dashboard, 'config', None)
        cover_w = max(240, int(getattr(cfg, 'uiCoverWidth', 160) if cfg else 160))
        cover_h = max(240, int(getattr(cfg, 'uiCoverHeight', 160) if cfg else 160))
        self.imageLabel.setFixedSize(cover_w, cover_h)
        imgLayout.addWidget(self.imageLabel, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(imgFrame, 0, Qt.AlignmentFlag.AlignCenter)

        # Overlay widget for combinable reveal effects (shimmer, particles, pulse ring, paw trail)
        self.revealOverlay = HeroRevealEffectWidget(imgFrame)
        self.revealOverlay.setGeometry(0, 0, cover_w + 8, cover_h + 8)

        # 3D spinning cube overlay shown while rolling Presa Sorteada
        self.cubeSpinner = HeroCubeSpinnerWidget(imgFrame)
        self.cubeSpinner.setGeometry(0, 0, cover_w + 8, cover_h + 8)

        # Title + Badges + Meta Stats
        self.gameTitleLabel = QLabel("Nome do Jogo")
        self.gameTitleLabel.setObjectName("GameTitle")
        self.gameTitleLabel.setWordWrap(True)
        self.gameTitleLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.gameTitleLabel)

        badgeRow = QHBoxLayout()
        badgeRow.setSpacing(6)
        self.installBadge = QLabel("✔ INSTALADO")
        self.installBadge.setObjectName("InstallBadge")
        self.installBadge.setStyleSheet(
            "background-color: #059669; color: #ffffff; border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;"
        )
        self.platformBadge = QLabel("LOCAL")
        self.platformBadge.setObjectName("PlatformBadge")
        self.steamBadge = QLabel("Steam: --")
        self.steamBadge.setStyleSheet(format_steam_badge_style(-1))
        self.steamBadge.setToolTip("Nota das avaliações da comunidade na Steam")

        badgeRow.addStretch()
        badgeRow.addWidget(self.installBadge)
        badgeRow.addWidget(self.platformBadge)
        badgeRow.addWidget(self.steamBadge)
        badgeRow.addStretch()
        layout.addLayout(badgeRow)

        self.gameStatsLabel = QLabel("Vezes jogado: 0 • Status: Em aberto")
        self.gameStatsLabel.setObjectName("GameMetaStats")
        self.gameStatsLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.gameStatsLabel)

        # Challenge Banner (dismissible, only visible when active)
        self.challengeBanner = QFrame()
        self.challengeBanner.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #450a0a, stop:1 #1e1b4b);
                border: 1px solid #ef4444;
                border-radius: 8px;
                padding: 4px 8px;
            }
        """)
        ch_l = QHBoxLayout(self.challengeBanner)
        ch_l.setContentsMargins(6, 4, 6, 4)
        ch_l.setSpacing(6)
        self.challengeIconLbl = QLabel("💀")
        self.challengeIconLbl.setFont(QFont("Segoe UI", 14))
        ch_l.addWidget(self.challengeIconLbl)
        self.challengeTitleLbl = QLabel("Desafio da Live Ativo")
        self.challengeTitleLbl.setStyleSheet("color: #fca5a5; font-size: 11px;")
        self.challengeTitleLbl.setWordWrap(True)
        ch_l.addWidget(self.challengeTitleLbl, 1)
        btnDismissCh = QPushButton("✕")
        btnDismissCh.setFixedSize(20, 20)
        btnDismissCh.setStyleSheet("QPushButton { background: transparent; color: #f87171; font-weight: bold; border: none; } QPushButton:hover { color: #ffffff; }")
        btnDismissCh.clicked.connect(lambda: (clear_challenge(), self.challengeBanner.hide()))
        ch_l.addWidget(btnDismissCh)
        self.challengeBanner.hide()
        layout.addWidget(self.challengeBanner)

        # Primary CTA right under the game identity
        self.btnPlay = QPushButton("▶  CAÇAR AGORA (JOGAR)")
        self.btnPlay.setObjectName("BtnPlay")
        self.btnPlay.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnPlay.clicked.connect(self.onPlayHero)
        layout.addWidget(self.btnPlay)

        # =====================================================================
        # 2. Grouped Card: Ações & Avaliação do Jogo
        # =====================================================================
        gameCard, gc = self._make_section_card("📦 AÇÕES DO JOGO")

        quickBar = QHBoxLayout()
        quickBar.setSpacing(6)
        self.btnFavorite = QPushButton("⭐ Favoritar")
        self.btnFavorite.setObjectName("BtnSecondary")
        self.btnFavorite.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnFavorite.setToolTip("Marcar ou desmarcar como jogo favorito da biblioteca")
        self.btnFavorite.clicked.connect(self.onToggleFavorite)

        self.btnFinish = QPushButton("✔ Zerado")
        self.btnFinish.setObjectName("BtnSecondary")
        self.btnFinish.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnFinish.setToolTip("Marcar ou desmarcar como zerado/concluído")
        self.btnFinish.clicked.connect(self.onToggleFinished)

        self.btnOpenFolder = QPushButton("📂 Pasta")
        self.btnOpenFolder.setObjectName("BtnSecondary")
        self.btnOpenFolder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnOpenFolder.setToolTip("Abre a pasta local onde o jogo sorteado está instalado")
        self.btnOpenFolder.clicked.connect(self.onOpenGameFolder)

        quickBar.addWidget(self.btnFavorite, 1)
        quickBar.addWidget(self.btnFinish, 1)
        quickBar.addWidget(self.btnOpenFolder, 1)
        gc.addLayout(quickBar)

        intelRow = QHBoxLayout()
        intelRow.setSpacing(6)
        self.btnHeroIntel = QPushButton("ℹ️ Guia & Análises")
        self.btnHeroIntel.setProperty("class", "ActionHubBtn")
        self.btnHeroIntel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnHeroIntel.setToolTip("Sinopse, Metacritic/OpenCritic/Steam, HowLongToBeat e detonados")
        self.btnHeroIntel.clicked.connect(self.onOpenHeroIntel)

        self.btnCuratorPitch = QPushButton("💡 Por que Jogar?")
        self.btnCuratorPitch.setProperty("class", "ActionHubBtn")
        self.btnCuratorPitch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnCuratorPitch.setToolTip("Resenha rápida de curadoria e dicas para engajamento em live")
        self.btnCuratorPitch.clicked.connect(self.onOpenCuratorPitch)

        intelRow.addWidget(self.btnHeroIntel, 1)
        intelRow.addWidget(self.btnCuratorPitch, 1)
        gc.addLayout(intelRow)

        metaEditRow = QHBoxLayout()
        metaEditRow.setSpacing(6)
        self.comboRating = QComboBox()
        self.comboRating.addItems(["☆ Sem nota", "★ 1/5", "★★ 2/5", "★★★ 3/5", "★★★★ 4/5", "★★★★★ 5/5"])
        self.comboRating.setToolTip("Sua avaliação pessoal para este jogo")
        self.comboRating.currentIndexChanged.connect(self._onUserMetaChanged)

        self.comboPlayStatus = QComboBox()
        self.comboPlayStatus.addItems(["backlog", "playing", "paused", "dropped", "finished"])
        self.comboPlayStatus.setToolTip("Status pessoal: backlog, playing, paused, dropped ou finished")
        self.comboPlayStatus.currentIndexChanged.connect(self._onUserMetaChanged)

        metaEditRow.addWidget(self.comboRating, 1)
        metaEditRow.addWidget(self.comboPlayStatus, 1)
        gc.addLayout(metaEditRow)

        self.editTags = QLineEdit()
        self.editTags.setPlaceholderText("🏷️ Tags (ex.: live, co-op, curto)...")
        self.editTags.setToolTip("Tags livres separadas por vírgula (pesquisáveis na Biblioteca)")
        self.editTags.editingFinished.connect(self._onUserMetaChanged)
        gc.addWidget(self.editTags)

        layout.addWidget(gameCard)

        # =====================================================================
        # 3. Grouped Card: Sorteio Rápido & Filtros
        # =====================================================================
        filterCard, fc = self._make_section_card("🎲 SORTEIO RÁPIDO & FILTROS")

        themes = [
            ("✨ Todos", "all"),
            ("🐺 Backlog", "backlog"),
            ("🎮 Consoles", "emulators"),
            ("🕹️ Retrô", "retro"),
            ("🚀 PC / Lojas", "modern"),
            ("⭐ Favoritos", "favorites"),
        ]
        self.themeGroup = QButtonGroup(self)
        chipsGrid = QGridLayout()
        chipsGrid.setSpacing(5)
        for i, (t_label, t_mode) in enumerate(themes):
            btn = QPushButton(t_label)
            btn.setProperty("class", "FilterChip")
            btn.setCheckable(True)
            if i == 0:
                btn.setChecked(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, m=t_mode: self.dashboard.onApplyLiveTheme(m) if hasattr(self.dashboard, 'onApplyLiveTheme') else None)
            self.themeGroup.addButton(btn)
            chipsGrid.addWidget(btn, i // 3, i % 3)
        fc.addLayout(chipsGrid)

        self.comboRerollFilter = QComboBox()
        self.comboRerollFilter.addItems([
            "Todas as Fontes",
            "Apenas Instalados",
            "Apenas Não Instalados",
            "Apenas Favoritos (⭐)",
            "🎮 Jogando Agora",
            "🔥 Aclamados (Steam ≥ 85%)",
            "Apenas Consoles / Emuladores",
            "Apenas Playnite",
            "Apenas eXoDOS Retrô",
            "Apenas Atalhos / Desktop",
            "Apenas Pastas Locais",
            "⏱️ Jogos Curtos (< 5h)",
            "⏱️ Jogos Médios (5-15h)",
            "⏱️ Jogos Longos (> 25h)",
            "🧘 Vibe: Zen",
            "⚡ Vibe: Adrenalina",
            "👻 Vibe: Terror",
            "📜 Vibe: História",
            "🕹️ Vibe: Retrô",
            "🧠 Vibe: Estratégia"
        ])
        self.comboRerollFilter.setCurrentText("Apenas Instalados")
        self.comboRerollFilter.setMinimumHeight(32)
        fc.addWidget(self.comboRerollFilter)

        self.btnReroll = QPushButton("🎲  SORTEAR NOVA PRESA")
        self.btnReroll.setObjectName("BtnReroll")
        self.btnReroll.setFixedHeight(42)
        self.btnReroll.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnReroll.setStyleSheet("""
            QPushButton#BtnReroll {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563eb, stop:0.5 #0ea5e9, stop:1 #f59e0b);
                color: #ffffff;
                font-size: 13px;
                font-weight: 900;
                letter-spacing: 0.6px;
                border: 2px solid #7dd3fc;
                border-radius: 9px;
                padding: 8px 16px;
            }
            QPushButton#BtnReroll:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b82f6, stop:0.5 #38bdf8, stop:1 #fbbf24);
                border: 2px solid #fef08a;
            }
            QPushButton#BtnReroll:pressed {
                background: #1d4ed8;
            }
        """)
        self.btnReroll.clicked.connect(self.onRerollHero)
        fc.addWidget(self.btnReroll)

        layout.addWidget(filterCard)

        # =====================================================================
        # 4. Collapsible Drawer: Ferramentas de Live
        # =====================================================================
        self.btnToggleLiveTools = QPushButton("🎥 Ferramentas de Live ▸")
        self.btnToggleLiveTools.setProperty("class", "ActionHubBtn")
        self.btnToggleLiveTools.setCheckable(True)
        self.btnToggleLiveTools.setChecked(False)
        self.btnToggleLiveTools.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnToggleLiveTools.toggled.connect(self._onToggleLiveTools)
        layout.addWidget(self.btnToggleLiveTools)

        self.liveToolsContainer, lt_layout = self._make_section_card("")
        liveGrid = QGridLayout()
        liveGrid.setSpacing(6)

        self.btnRecordHeroLive = QPushButton("🔴 Gravar Live")
        self.btnRecordHeroLive.setProperty("class", "ActionHubBtn")
        self.btnRecordHeroLive.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnRecordHeroLive.setToolTip("Registra este jogo no histórico de transmissões")
        self.btnRecordHeroLive.clicked.connect(self.onRecordCurrentHeroLive)

        self.btnSocialCard = QPushButton("📸 Card Social")
        self.btnSocialCard.setProperty("class", "ActionHubBtn")
        self.btnSocialCard.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnSocialCard.setToolTip("Gera imagem promocional para redes e live")
        self.btnSocialCard.clicked.connect(self.onGenerateSocialCard)

        self.btnLiveBingo = QPushButton("🎯 Bingo Live")
        self.btnLiveBingo.setProperty("class", "ActionHubBtn")
        self.btnLiveBingo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnLiveBingo.setToolTip("Cartela interativa de Bingo da Live")
        self.btnLiveBingo.clicked.connect(self.onOpenLiveBingo)

        self.btnLiveChallenge = QPushButton("💀 Desafio")
        self.btnLiveChallenge.setProperty("class", "ActionHubBtn")
        self.btnLiveChallenge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnLiveChallenge.setToolTip("Sorteia um desafio ou penalidade ao vivo")
        self.btnLiveChallenge.clicked.connect(self.onRollLiveChallenge)

        self.btnMysteryMode = QPushButton("🕵️ Misterioso")
        self.btnMysteryMode.setProperty("class", "ActionHubBtn")
        self.btnMysteryMode.setCheckable(True)
        self.btnMysteryMode.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnMysteryMode.setToolTip("Modo Suspense: oculta a capa e título até revelar")
        self.btnMysteryMode.clicked.connect(self.onToggleMysteryMode)

        self.btnBackupSave = QPushButton("💾 Backup")
        self.btnBackupSave.setProperty("class", "ActionHubBtn")
        self.btnBackupSave.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnBackupSave.setToolTip("Criar backup compactado .zip instantâneo dos saves")
        self.btnBackupSave.clicked.connect(self.onBackupCurrentSave)

        liveGrid.addWidget(self.btnRecordHeroLive, 0, 0)
        liveGrid.addWidget(self.btnSocialCard, 0, 1)
        liveGrid.addWidget(self.btnLiveBingo, 1, 0)
        liveGrid.addWidget(self.btnLiveChallenge, 1, 1)
        liveGrid.addWidget(self.btnMysteryMode, 2, 0)
        liveGrid.addWidget(self.btnBackupSave, 2, 1)

        # Consolidated new live tools (moved out of the cramped header toolbar)
        btnNightChallenge = QPushButton("🎯 Bounty / Desafio")
        btnNightChallenge.setProperty("class", "ActionHubBtn")
        btnNightChallenge.setCursor(Qt.CursorShape.PointingHandCursor)
        btnNightChallenge.setToolTip("Sorteia um desafio/restrição e envia ao overlay do OBS")
        btnNightChallenge.clicked.connect(lambda: self.dashboard._openNightChallenge() if hasattr(self.dashboard, '_openNightChallenge') else None)

        btnWheelPoll = QPushButton("📊 Enquete Roleta")
        btnWheelPoll.setProperty("class", "ActionHubBtn")
        btnWheelPoll.setCursor(Qt.CursorShape.PointingHandCursor)
        btnWheelPoll.setToolTip("Envia 3 jogos da roleta para enquete no overlay OBS")
        btnWheelPoll.clicked.connect(lambda: self.dashboard._launchWheelPoll() if hasattr(self.dashboard, '_launchWheelPoll') else None)

        btnMarathon = QPushButton("📋 Maratona")
        btnMarathon.setProperty("class", "ActionHubBtn")
        btnMarathon.setCursor(Qt.CursorShape.PointingHandCursor)
        btnMarathon.setToolTip("Gerencia fila/playlist de até 8 jogos da live")
        btnMarathon.clicked.connect(lambda: self.dashboard._openMarathonQueue() if hasattr(self.dashboard, '_openMarathonQueue') else None)

        btnDiary = QPushButton("📝 Diário Caçada")
        btnDiary.setProperty("class", "ActionHubBtn")
        btnDiary.setCursor(Qt.CursorShape.PointingHandCursor)
        btnDiary.setToolTip("Registra nota, status e comentário rápido no banco")
        btnDiary.clicked.connect(lambda: self.dashboard._openHuntDiary() if hasattr(self.dashboard, '_openHuntDiary') else None)

        btnStartingSoon = QPushButton("🐺 Em Breve (F9)")
        btnStartingSoon.setProperty("class", "ActionHubBtn")
        btnStartingSoon.setCursor(Qt.CursorShape.PointingHandCursor)
        btnStartingSoon.setToolTip("Abre tela de contagem regressiva com lobo 3D (F9)")
        btnStartingSoon.clicked.connect(lambda: self.dashboard.toggleStartingSoon() if hasattr(self.dashboard, 'toggleStartingSoon') else None)

        btnPreLive = QPushButton("✅ Check Pré-Live")
        btnPreLive.setProperty("class", "ActionHubBtn")
        btnPreLive.setCursor(Qt.CursorShape.PointingHandCursor)
        btnPreLive.setToolTip("Verifica OBS, LIVE SAFE, overlay, áudio, controle e LaunchBox")
        btnPreLive.clicked.connect(lambda: self.dashboard._openPreLiveCheck() if hasattr(self.dashboard, '_openPreLiveCheck') else None)

        btnReloadCover = QPushButton("🔄 Recarregar Capa")
        btnReloadCover.setProperty("class", "ActionHubBtn")
        btnReloadCover.setCursor(Qt.CursorShape.PointingHandCursor)
        btnReloadCover.setToolTip("Limpa cache deste jogo e busca a capa novamente")
        btnReloadCover.clicked.connect(lambda: self.dashboard._reloadCurrentCover() if hasattr(self.dashboard, '_reloadCurrentCover') else None)

        btnManual = QPushButton("📖 Manual eXoDOS")
        btnManual.setProperty("class", "ActionHubBtn")
        btnManual.setCursor(Qt.CursorShape.PointingHandCursor)
        btnManual.setToolTip("Abre o manual PDF do jogo no LaunchBox/eXoDOS")
        btnManual.clicked.connect(lambda: self.dashboard._openCurrentManual() if hasattr(self.dashboard, '_openCurrentManual') else None)

        liveGrid.addWidget(btnNightChallenge, 3, 0)
        liveGrid.addWidget(btnWheelPoll, 3, 1)
        liveGrid.addWidget(btnMarathon, 4, 0)
        liveGrid.addWidget(btnDiary, 4, 1)
        liveGrid.addWidget(btnStartingSoon, 5, 0)
        liveGrid.addWidget(btnPreLive, 5, 1)
        liveGrid.addWidget(btnReloadCover, 6, 0)
        liveGrid.addWidget(btnManual, 6, 1)

        lt_layout.addLayout(liveGrid)

        self.btnChatBot = QPushButton("💬 Conectar Bot Twitch")
        self.btnChatBot.setProperty("class", "ActionHubBtn")
        self.btnChatBot.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnChatBot.setToolTip("Conecta ao chat da Twitch para votação em tempo real")
        self.btnChatBot.clicked.connect(self.onToggleChatBot)
        lt_layout.addWidget(self.btnChatBot)

        self.liveToolsContainer.hide()
        layout.addWidget(self.liveToolsContainer)

        layout.addStretch()

    def _onToggleLiveTools(self, checked: bool):
        self.liveToolsContainer.setVisible(checked)
        self.btnToggleLiveTools.setText("🎥 Ferramentas de Live ▾" if checked else "🎥 Ferramentas de Live ▸")

    def _onUserMetaChanged(self):
        target = getattr(self.dashboard, 'currentChoice', None)
        if not target or getattr(self, '_loadingUserMeta', False):
            return
        rating = self.comboRating.currentIndex()
        status = self.comboPlayStatus.currentText()
        tags = self.editTags.text().strip()
        logger.info(f"[HERO] Saving user meta for '{formatDisplayName(target)}': rating={rating}, status={status}, tags='{tags}'")
        setGameUserMeta(
            target,
            user_rating=rating,
            play_status=status,
            tags=tags
        )

    def updateHeroDisplay(self, gameEntry):
        if not gameEntry:
            return
        if isinstance(gameEntry, (tuple, list)):
            gameEntry = gameEntry[0] if len(gameEntry) > 0 else ""
        if not gameEntry:
            return
        self.dashboard.currentChoice = gameEntry
        self.dashboard.lastDrawnGame = gameEntry
        display_name = formatDisplayName(gameEntry)
        platform = detectPlatform(gameEntry)

        if self.isMysteryMode and not self.mysteryRevealed:
            self.gameTitleLabel.setText("🕵️ JOGO MISTERIOSO\n(Clique aqui ou na capa para revelar!)")
            self.gameTitleLabel.setCursor(Qt.CursorShape.PointingHandCursor)
            self.platformBadge.setText("MISTERIOSO")
            self.platformBadge.setStyleSheet("background-color: #6366f1; color: #ffffff; border-radius: 6px; padding: 4px 10px; font-size: 11px; font-weight: bold;")
            self.hltbBadge.setText("⏱️ ??h (HLTB)")
            self.hltbBadge.setStyleSheet("background-color: #475569; color: #cbd5e1; border-radius: 6px; padding: 4px 10px; font-size: 11px; font-weight: bold;")
            self.gameStatsLabel.setText("Modo suspense ativado! Capa e título ocultos para o chat.")

            m_pix = QPixmap(160, 160)
            m_pix.fill(QColor("#0f172a"))
            painter = QPainter(m_pix)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#38bdf8"), 2))
            painter.drawRoundedRect(4, 4, 152, 152, 10, 10)
            painter.setPen(QColor("#00f2fe"))
            painter.setFont(QFont("Segoe UI", 48, QFont.Weight.Bold))
            painter.drawText(QRectF(0, 0, 160, 160), Qt.AlignmentFlag.AlignCenter, "❓")
            painter.end()

            self.imageLabel.setPixmap(m_pix)
            self.imageLabel.setCursor(Qt.CursorShape.PointingHandCursor)
            self.imageLabel.mousePressEvent = lambda e: self.onRevealMysteryGame()
            self.gameTitleLabel.mousePressEvent = lambda e: self.onRevealMysteryGame()

            self.btnMysteryMode.setChecked(True)
            self.btnMysteryMode.setText("👁️ Revelar Jogo")
            update_overlay_game("❓ Jogo Misterioso", "???", "??h")
            return

        self.gameTitleLabel.setText(display_name)
        self.gameTitleLabel.setCursor(Qt.CursorShape.ArrowCursor)
        self.imageLabel.setCursor(Qt.CursorShape.ArrowCursor)
        self.imageLabel.mousePressEvent = None
        self.gameTitleLabel.mousePressEvent = None

        self.btnMysteryMode.setChecked(False)
        self.btnMysteryMode.setText("🕵️ Misterioso")

        self.platformBadge.setText(platform.upper())
        self.platformBadge.setStyleSheet(
            f"background-color: {getPlatformColor(platform)}; color: #ffffff; "
            f"border-radius: 6px; padding: 4px 10px; font-size: 11px; font-weight: bold;"
        )

        overlay_hltb = "--"
        self._hltbRequestSeq += 1
        current_seq = self._hltbRequestSeq
        self._hltbTimeoutTimer.stop()

        try:
            hltb_info = get_cached_hltb(display_name)
            if hltb_info is not None:
                self._apply_hltb_ui(hltb_info, display_name, platform)
                hours = hltb_info.get('main_story', 0) or hltb_info.get('main_extra', 0) or hltb_info.get('completionist', 0)
                if hours > 0:
                    overlay_hltb = f"~{hours:.1f}h"
            else:
                self.hltbBadge.setText("⏱️ HLTB: ...")
                self.hltbBadge.setStyleSheet("background-color: #1e293b; color: #38bdf8; border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;")
                self.hltbBadge.setToolTip("Consultando estimativa no HowLongToBeat (máx. 4s)...")
                overlay_hltb = "--"
                self._hltbPendingMeta = (current_seq, display_name, platform)
                self._hltbTimeoutTimer.start(5000)

                def _fetch_bg(req_seq, target_entry, target_name, target_plat):
                    res = None
                    try:
                        res = fetch_hltb_data(target_name, timeout=4.0)
                    except Exception as ex:
                        logger.debug(f"Async HLTB error: {ex}")
                        res = None
                    self.hltbLoaded.emit(req_seq, target_entry, target_name, target_plat, res)

                threading.Thread(
                    target=_fetch_bg,
                    args=(current_seq, gameEntry, display_name, platform),
                    daemon=True
                ).start()
        except Exception as e:
            logger.debug(f"Erro ao obter badge HLTB: {e}")
            self._apply_hltb_ui(None, display_name, platform)
            overlay_hltb = "--"

        # Async Steam user review score badge
        self._steamRequestSeq += 1
        st_seq = self._steamRequestSeq
        cached_st = get_cached_steam_review(display_name)
        if cached_st is not None:
            self._apply_steam_ui(cached_st)
        else:
            self.steamBadge.setText("Steam: ...")
            self.steamBadge.setStyleSheet(format_steam_badge_style(-1))

            def _fetch_steam_bg(seq, target_entry, name):
                res = fetch_steam_review(name, timeout=3.5)
                self.steamReviewLoaded.emit(seq, target_entry, res)

            threading.Thread(target=_fetch_steam_bg, args=(st_seq, gameEntry, display_name), daemon=True).start()

        # Load personal rating, play status & tags without firing update slot
        self._loadingUserMeta = True
        try:
            um = getGameUserMeta(gameEntry)
            self.comboRating.setCurrentIndex(max(0, min(5, um.get("user_rating", 0))))
            st_idx = self.comboPlayStatus.findText(um.get("play_status", "backlog"))
            self.comboPlayStatus.setCurrentIndex(st_idx if st_idx >= 0 else 0)
            self.editTags.setText(um.get("tags", ""))
        finally:
            self._loadingUserMeta = False

        info = findGameInfo(gameEntry)
        times_played = info[2] if info else 0
        finished = info[4] if info else 0
        fav = info[5] if info else 0
        installed = info[6] if (info and len(info) >= 7) else 1
        is_installed = bool(installed)

        status_text = "Zerado ✔" if finished else "Em aberto"
        fav_text = " • ⭐ Favorito" if fav else ""
        inst_text = " • ✔ Instalado" if is_installed else " • ⏳ Não Instalado"
        lb_extra = ""
        if gameEntry and ("exodos" in gameEntry.lower() or gameEntry.lower().startswith("exodos:")):
            try:
                from aesgard.launchbox import getLaunchBoxGameMeta
                lb_meta = getLaunchBoxGameMeta(gameEntry, getattr(self.dashboard, 'config', None))
                if lb_meta:
                    parts_lb = []
                    if lb_meta.get("year"):
                        parts_lb.append(lb_meta["year"])
                    if lb_meta.get("genres"):
                        parts_lb.append(lb_meta["genres"].split(";")[0].strip())
                    if lb_meta.get("developer"):
                        parts_lb.append(lb_meta["developer"])
                    if parts_lb:
                        lb_extra = " • " + " · ".join(parts_lb)
            except Exception:
                pass
        self.gameStatsLabel.setText(f"Vezes jogado: {times_played}x • Status: {status_text}{fav_text}{inst_text}{lb_extra}")

        if fav:
            self.btnFavorite.setText("⭐ Favorito")
            self.btnFavorite.setStyleSheet("background-color: #451a03; color: #fbbf24; border: 1px solid #f59e0b; font-weight: bold;")
        else:
            self.btnFavorite.setText("⭐ Favoritar")
            self.btnFavorite.setStyleSheet("")

        if finished:
            self.btnFinish.setText("✔ Zerado")
            self.btnFinish.setStyleSheet("background-color: #064e3b; color: #34d399; border: 1px solid #10b981; font-weight: bold;")
        else:
            self.btnFinish.setText("✔ Zerar")
            self.btnFinish.setStyleSheet("")

        if is_installed:
            self.installBadge.setText("✔ INSTALADO")
            self.installBadge.setStyleSheet(
                "background-color: #059669; color: #ffffff; border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;"
            )
            self.btnPlay.setText("▶  CAÇAR AGORA (JOGAR)")
            self.btnPlay.setStyleSheet("""
                QPushButton#BtnPlay {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:0.5 #0ea5e9, stop:1 #0284c7);
                    color: #ffffff;
                    font-size: 13px;
                    font-weight: 800;
                    border: none;
                    border-radius: 8px;
                    padding: 10px;
                }
                QPushButton#BtnPlay:hover {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:0.5 #38bdf8, stop:1 #0284c7);
                }
            """)
        else:
            self.installBadge.setText("⏳ NÃO INSTALADO")
            self.installBadge.setStyleSheet(
                "background-color: #6366f1; color: #ffffff; border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;"
            )
            self.btnPlay.setText("📥  INSTALAR JOGO")
            self.btnPlay.setStyleSheet("""
                QPushButton#BtnPlay {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f46e5, stop:0.5 #6366f1, stop:1 #818cf8);
                    color: #ffffff;
                    font-size: 13px;
                    font-weight: 800;
                    border: none;
                    border-radius: 8px;
                    padding: 10px;
                }
                QPushButton#BtnPlay:hover {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a5b4fc);
                }
            """)

        try:
            cfg = getattr(self.dashboard, 'config', None)
            pn_path = getattr(cfg, 'playnitePath', '') if cfg else ''
            pilImg = findGameIcon(gameEntry, playnitePath=pn_path)
            pilImg = pilImg.convert("RGBA")
            data = pilImg.tobytes("raw", "RGBA")
            qim = QImage(data, pilImg.size[0], pilImg.size[1], QImage.Format.Format_RGBA8888)
            cover_w = max(240, int(getattr(cfg, 'uiCoverWidth', 160) if cfg else 160))
            cover_h = max(240, int(getattr(cfg, 'uiCoverHeight', 160) if cfg else 160))
            pix = QPixmap.fromImage(qim).scaled(cover_w, cover_h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.imageLabel.setPixmap(pix)
            if hasattr(self.dashboard, 'overlayWindow') and self.dashboard.overlayWindow and self.dashboard.overlayWindow.isVisible():
                self.dashboard.overlayWindow.updateGame(display_name, pix, platform)
            update_overlay_game(display_name, platform, overlay_hltb)
        except Exception as e:
            logger.warning(f"Error rendering icon in dashboard: {e}")

    def _apply_steam_ui(self, data):
        pct = (data or {}).get("positive_pct", -1)
        total = (data or {}).get("total_reviews", 0)
        desc = (data or {}).get("review_desc", "")
        if pct >= 0 and total > 0:
            self.steamBadge.setText(f"👍 {pct}%")
            self.steamBadge.setStyleSheet(format_steam_badge_style(pct))
            self.steamBadge.setToolTip(f"Steam: {pct}% positivas ({total:,} avaliações)\n{desc}")
            try:
                from aesgard.web_overlay import _OVERLAY_STATE
                _OVERLAY_STATE["steam_score"] = f"👍 {pct}%"
            except Exception:
                pass
        else:
            self.steamBadge.setText("Steam: --")
            self.steamBadge.setStyleSheet(format_steam_badge_style(-1))
            self.steamBadge.setToolTip("Avaliações Steam não encontradas para este título.")

    def _on_steam_review_loaded(self, req_seq: int, target_entry: str, data):
        if req_seq != self._steamRequestSeq:
            return
        if getattr(self.dashboard, 'currentChoice', None) == target_entry:
            self._apply_steam_ui(data)

    def _apply_hltb_ui(self, data, display_name: str, platform: str):
        if data:
            hours = data.get("main_story", 0.0) or data.get("main_extra", 0.0) or data.get("completionist", 0.0)
            if hours and hours > 0:
                dur_str = format_hltb_duration(hours)
                self.hltbBadge.setText(f"⏱️ {dur_str}")
                self.hltbBadge.setStyleSheet(get_duration_badge_style(hours))
                self.hltbBadge.setToolTip(
                    f"Campanha Principal: {data.get('main_story', 0):.1f}h\n"
                    f"História + Extras: {data.get('main_extra', 0):.1f}h\n"
                    f"Complecionista (100%): {data.get('completionist', 0):.1f}h"
                )
                update_overlay_game(display_name, platform, f"~{hours:.1f}h")
                return
        self.hltbBadge.setText("⏱️ Não encontrado")
        self.hltbBadge.setStyleSheet(
            "background-color: #334155; color: #94a3b8; border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;"
        )
        self.hltbBadge.setToolTip("Tempo não encontrado no HowLongToBeat na primeira busca.")
        update_overlay_game(display_name, platform, "--")

    def _on_hltb_loaded(self, req_seq: int, target_entry: str, display_name: str, platform: str, res):
        if req_seq != self._hltbRequestSeq:
            return
        self._hltbTimeoutTimer.stop()
        if getattr(self.dashboard, 'currentChoice', None) == target_entry:
            self._apply_hltb_ui(res, display_name, platform)

    def _on_hltb_ui_timeout(self):
        meta = getattr(self, '_hltbPendingMeta', None)
        if not meta:
            return
        req_seq, display_name, platform = meta
        if req_seq == self._hltbRequestSeq:
            self._apply_hltb_ui(None, display_name, platform)

    def onOpenGameFolder(self):
        target = getattr(self.dashboard, 'currentChoice', None)
        if not target:
            return
        from aesgard.privacy import is_obs_running, redact_sensitive_text
        if is_obs_running():
            logger.warning("[PRIVACY] Blocked 'Abrir Pasta' because OBS Studio is running.")
            QMessageBox.warning(
                self,
                "🛡️ Proteção de Privacidade",
                "<b>O OBS Studio está em execução!</b><br><br>"
                "Abrir o Explorador de Arquivos durante a live pode expor caminhos locais, "
                "nome de usuário e pastas recentes.<br><br>"
                "Feche o OBS para abrir a pasta do jogo."
            )
            return
        cfg = getattr(self.dashboard, 'config', None)
        pn_path = getattr(cfg, 'playnitePath', '') if cfg else ''
        ok, info = openGameFolder(target, playnitePath=pn_path)
        if ok:
            logger.info(f"[HERO] Opened folder for '{formatDisplayName(target)}'")
        else:
            safe_info = redact_sensitive_text(info, redact_paths=True)
            logger.warning(f"[HERO] Failed to open folder for '{formatDisplayName(target)}': {safe_info}")
            QMessageBox.warning(
                self,
                "Abrir Pasta do Jogo",
                f"Não foi possível abrir a pasta de:\n{formatDisplayName(target)}\n\n{safe_info}"
            )

    def onPlayHero(self):
        target = getattr(self.dashboard, 'currentChoice', None)
        if not target:
            return
        info = findGameInfo(target)
        is_installed = (info[6] == 1) if (info and len(info) >= 7) else 1

        if is_installed:
            logger.info(f"Launching game from Hero Card: {target}")
            if hasattr(self.dashboard, 'startGameplaySession'):
                self.dashboard.startGameplaySession(target)
            executeGame(target, getattr(self.dashboard, 'steamOwnedGames', []))
        else:
            logger.info(f"Installing uninstalled game: {target}")
            success = installGame(target)
            if success:
                if hasattr(self.dashboard, 'startInstallMonitor'):
                    self.dashboard.startInstallMonitor(target)
                QMessageBox.information(
                    self,
                    "Instalação Acionada",
                    f"A instalação/preparação do jogo foi acionada:<br><br><b>{formatDisplayName(target)}</b><br><br>"
                    f"O app irá verificar automaticamente e avisar quando a instalação terminar."
                )
            else:
                QMessageBox.warning(
                    self,
                    "Instalação",
                    f"Não foi possível disparar o instalador automaticamente para:<br><br><b>{formatDisplayName(target)}</b>"
                )

        if hasattr(self.dashboard, 'refreshStats'):
            self.dashboard.refreshStats()
        if hasattr(self.dashboard, 'refreshTable'):
            self.dashboard.refreshTable()
        self.updateHeroDisplay(target)

    def _triggerRevealEffect(self):
        if not hasattr(self, 'revealOverlay') or not self.revealOverlay:
            return
        cfg = getattr(self.dashboard, 'config', None)
        s = getattr(cfg, 'heroEffectShimmer', True)
        p = getattr(cfg, 'heroEffectParticles', True)
        r = getattr(cfg, 'heroEffectPulseRing', True)
        w = getattr(cfg, 'heroEffectPawTrail', False)
        logger.info(f"[HERO] Triggering reveal effect (shimmer={s}, particles={p}, pulse={r}, paw_trail={w})")
        self.revealOverlay.setGeometry(self.revealOverlay.parent().rect())
        self.revealOverlay.trigger(shimmer=s, particles=p, pulse_ring=r, paw_trail=w)

    def onRerollHero(self):
        filter_mode = self.comboRerollFilter.currentText()
        content = getattr(self.dashboard, 'content', [])
        # Ensure content elements are clean strings
        content = [g[0] if isinstance(g, (tuple, list)) else g for g in content]
        filtered_content = content

        if "Apenas Instalados" in filter_mode:
            inst_names = getInstalledGamesSet()
            filtered_content = [g for g in content if g in inst_names] or list(inst_names)
        elif getattr(self, '_pendingBacklogFilter', False):
            played_names = getPlayedGamesSet()
            zeros = [g for g in content if g not in played_names]
            filtered_content = zeros or content
        elif "Apenas Não Instalados" in filter_mode:
            uninst_names = getUninstalledGamesSet()
            filtered_content = [g for g in content if g in uninst_names] or list(uninst_names)
        elif "Favoritos" in filter_mode:
            fav_names = getFavoriteGamesSet()
            filtered_content = [g for g in content if g in fav_names] or list(fav_names)
        elif "Jogando Agora" in filter_mode:
            from aesgard.database import getGamesByPlayStatus
            playing = getGamesByPlayStatus("playing")
            filtered_content = [g for g in content if g in playing] or list(playing) or content
        elif "Aclamados" in filter_mode:
            from aesgard.steam_reviews import get_cached_steam_review
            acclaimed = [
                g for g in content
                if (get_cached_steam_review(formatDisplayName(g)) or {}).get("positive_pct", -1) >= 85
            ]
            filtered_content = acclaimed or content
        elif "eXoDOS" in filter_mode:
            filtered_content = [g for g in content if g.startswith(exodosPrefix) or "exodos" in g.lower()]
        elif "Atalhos" in filter_mode:
            filtered_content = [g for g in content if g.startswith(linkPrefix)]
        elif "Locais" in filter_mode:
            filtered_content = [g for g in content if not g.startswith(linkPrefix) and not g.startswith(exodosPrefix) and not g.startswith(PLAYNITE_PREFIX)]
        elif "Curtos" in filter_mode:
            preload_hltb_cache()
            all_durations = get_all_cached_durations()
            short_cands = [g for g in content if 0 < all_durations.get(clean_title_for_hltb(formatDisplayName(g)).lower(), 0.0) < 5.0]
            filtered_content = short_cands if len(short_cands) >= 5 else content
        elif "Vibe: " in filter_mode:
            v_map = {"Zen": "zen", "Adrenalina": "adrenaline", "Terror": "horror", "História": "story", "Retrô": "retro", "Estratégia": "strategy"}
            v_k = next((val for k, val in v_map.items() if k in filter_mode), "zen")
            filtered_content = filter_games_by_vibe(content, v_k)

        if not filtered_content:
            filtered_content = content

        def do_pick():
            cfg = getattr(self.dashboard, 'config', None)
            s_size = getattr(cfg, 'randomSampleSize', 25) if cfg else 25
            new_choice = chooseGame(filtered_content, sampleSize=s_size)
            if isinstance(new_choice, (tuple, list)):
                new_choice = new_choice[0] if len(new_choice) > 0 else ""
            logger.info(
                f"[HERO] Reroll filter='{filter_mode}' pool={len(filtered_content)}/{len(content)} "
                f"-> '{formatDisplayName(new_choice)}'"
            )
            self.updateHeroDisplay(new_choice)
            self._triggerRevealEffect()

        chk_roulette = getattr(self.dashboard, 'chkRoulette', None)
        if chk_roulette and chk_roulette.isChecked():
            self.startRouletteAnimation(do_pick)
        else:
            get_sound_manager().play("reveal")
            do_pick()

    def startRouletteAnimation(self, on_finished_callback):
        if hasattr(self, '_rouletteTimer') and self._rouletteTimer and self._rouletteTimer.isActive():
            return

        get_sound_manager().play("blizzard_wind")
        self._rouletteTicks = 0
        self._rouletteTotalTicks = 16
        self._rouletteInterval = 60
        self._rouletteCallback = on_finished_callback
        self.btnReroll.setEnabled(False)

        self._rouletteTimer = QTimer(self)
        self._rouletteTimer.timeout.connect(self._onRouletteTick)
        self._rouletteTimer.start(self._rouletteInterval)
        if hasattr(self, 'cubeSpinner') and self.cubeSpinner:
            self.cubeSpinner.setGeometry(self.cubeSpinner.parent().rect())
            self.cubeSpinner.start()

    def _onRouletteTick(self):
        self._rouletteTicks += 1
        if self._rouletteTicks % 2 == 0:
            get_sound_manager().play("snow_crunch")
        else:
            get_sound_manager().play("tick")

        content = getattr(self.dashboard, 'content', [])
        if content:
            cand = random.choice(content)
            if isinstance(cand, (tuple, list)):
                cand = cand[0] if len(cand) > 0 else ""
            self.gameTitleLabel.setText(f"🎲 {formatDisplayName(cand)}...")
            self.platformBadge.setText("SORTEANDO...")
            self.platformBadge.setStyleSheet("background-color: #6c5ce7; color: #ffffff; border-radius: 6px; padding: 3px 8px; font-weight: bold;")

        if self._rouletteTicks > 8:
            self._rouletteInterval = int(self._rouletteInterval * 1.25)
            self._rouletteTimer.setInterval(self._rouletteInterval)

        if self._rouletteTicks >= self._rouletteTotalTicks:
            self._rouletteTimer.stop()
            if hasattr(self, 'cubeSpinner') and self.cubeSpinner:
                self.cubeSpinner.stop()
            self.btnReroll.setEnabled(True)
            get_sound_manager().play("reveal")
            if self._rouletteCallback:
                self._rouletteCallback()

    def onToggleFavorite(self):
        choice = getattr(self.dashboard, 'currentChoice', None)
        if not choice:
            return
        info = findGameInfo(choice)
        current_fav = info[5] if info else 0
        new_fav = 0 if current_fav else 1
        setFavorite(choice, new_fav)
        self.updateHeroDisplay(choice)
        if hasattr(self.dashboard, 'refreshStats'):
            self.dashboard.refreshStats()
        if hasattr(self.dashboard, 'refreshTable'):
            self.dashboard.refreshTable()

    def onToggleFinished(self):
        choice = getattr(self.dashboard, 'currentChoice', None)
        if not choice:
            return
        info = findGameInfo(choice)
        current_fin = info[4] if info else 0
        new_fin = 0 if current_fin else 1
        setFinished(choice, new_fin)
        if new_fin == 1:
            get_sound_manager().play("victory")
            unlock_achievement("first_blood", self)
            stats = getDatabaseStats()
            if stats.get("finished", 0) >= 5:
                unlock_achievement("backlog_warrior", self)
            if stats.get("finished", 0) >= 10:
                unlock_achievement("backlog_master", self)
        self.updateHeroDisplay(choice)
        if hasattr(self.dashboard, 'refreshStats'):
            self.dashboard.refreshStats()
        if hasattr(self.dashboard, 'refreshTable'):
            self.dashboard.refreshTable()

    def onToggleMysteryMode(self):
        self.isMysteryMode = not self.isMysteryMode
        self.mysteryRevealed = False
        self.updateHeroDisplay(getattr(self.dashboard, 'currentChoice', None))

    def onRevealMysteryGame(self):
        if self.isMysteryMode and not self.mysteryRevealed:
            self.mysteryRevealed = True
            get_sound_manager().play("reveal")
            unlock_achievement("mystery_solver", self)
            self.updateHeroDisplay(getattr(self.dashboard, 'currentChoice', None))

    def onOpenHeroIntel(self):
        choice = getattr(self.dashboard, 'currentChoice', None)
        if not choice:
            return
        pix = self.imageLabel.pixmap()
        dlg = GameIntelDialog(choice, coverPixmap=pix, parent=self)
        dlg.exec()

    def onOpenCuratorPitch(self):
        choice = getattr(self.dashboard, 'currentChoice', None)
        if not choice:
            return
        get_sound_manager().play("click")
        pitch = generate_curator_pitch(choice)
        msg = QMessageBox(self)
        msg.setWindowTitle(f"💡 Por que Jogar Hoje? - {pitch['title']}")
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setTextFormat(Qt.TextFormat.RichText)
        msg.setText(f"""
        <div style='font-family: Segoe UI, sans-serif;'>
            <h2 style='color: #38bdf8; margin-bottom: 4px;'>{pitch['vibe_emoji']} {pitch['title']}</h2>
            <p style='color: {pitch['vibe_color']}; font-weight: bold; font-size: 12px;'>
                {pitch['vibe_name'].upper()} • {pitch['duration']}
            </p>
            <p style='font-size: 13px; color: #ffffff; margin-top: 10px;'>
                <b>🎯 Por que vale a pena:</b><br>{pitch['hook']}
            </p>
            <p style='font-size: 12px; color: #cbd5e1; margin-top: 10px;'>
                <i>{pitch['vibe_desc']}</i>
            </p>
            <div style='background-color: #1e293b; border-left: 3px solid #f59e0b; padding: 8px 12px; border-radius: 6px; margin-top: 12px;'>
                <p style='color: #fbbf24; font-size: 12px; margin: 0;'>
                    {pitch['streamer_tip']}
                </p>
            </div>
        </div>
        """)
        msg.exec()

    def onRecordCurrentHeroLive(self):
        if hasattr(self.dashboard, 'liveHistoryView'):
            self.dashboard.liveHistoryView.onRecordCurrentHeroLive()

    def onGenerateSocialCard(self):
        choice = getattr(self.dashboard, 'currentChoice', None)
        if not choice:
            return
        pix = self.imageLabel.pixmap()
        cfg = getattr(self.dashboard, 'config', None)
        main_url = getattr(cfg, 'streamerYouTubeMainChannel', '') if cfg else ''
        try:
            from aesgard.ui.theme import extractChannelHandle
            handle = extractChannelHandle(main_url, "@CaninoGaming")
            out_path = generate_live_card(choice, cover_pixmap=pix, channel_name=handle)
            if out_path:
                from aesgard.privacy import safe_display_filename
                QMessageBox.information(self, "Card da Live Gerado", f"Card salvo com sucesso: {safe_display_filename(out_path)}")
        except Exception as e:
            from aesgard.privacy import redact_sensitive_text
            QMessageBox.warning(self, "Aviso", f"Não foi possível gerar o card social: {redact_sensitive_text(str(e), redact_paths=True)}")

    def onRollLiveChallenge(self):
        ch = get_random_challenge()
        set_active_challenge(ch)
        get_sound_manager().play("reveal")
        unlock_achievement("challenger", self)
        self.challengeBanner.show()
        self.challengeIconLbl.setText(ch["icon"])
        self.challengeTitleLbl.setText(f"<b>{ch['title']}</b> ({ch['category']}): {ch['desc']}")

    def onOpenLiveBingo(self):
        dlg = LiveBingoDialog(parent=self)
        dlg.exec()

    def onBackupCurrentSave(self):
        from aesgard.privacy import safe_display_filename, redact_sensitive_text
        choice = getattr(self.dashboard, 'currentChoice', None)
        res = backup_game_saves(game_name=choice)
        if res.get("success"):
            QMessageBox.information(self, "Backup Criado!", f"Backup criado: {safe_display_filename(res.get('archive_path', ''))}")
        else:
            QMessageBox.warning(self, "Falha no Backup", f"Erro: {redact_sensitive_text(str(res.get('error', '')), redact_paths=True)}")

    def onToggleChatBot(self):
        bot = get_chat_bot()
        if bot.is_connected():
            bot.stop_bot()
            self.btnChatBot.setText("💬 Bot Twitch")
            self.btnChatBot.setStyleSheet("")
            QMessageBox.information(self, "Bot Desconectado", "Bot da Twitch desconectado com sucesso.")
            return

        def_channel = ""
        cfg = getattr(self.dashboard, 'config', None)
        if cfg:
            def_channel = getattr(cfg, 'streamerTwitchChannel', '') or ''
            if not def_channel:
                yt_url = getattr(cfg, 'streamerYouTubeMainChannel', '') or getattr(cfg, 'streamerYouTubeLiveChannel', '')
                def_channel = extractChannelHandle(yt_url).lstrip("@")

        channel, ok = QInputDialog.getText(
            self,
            "Conectar Bot da Twitch (Leitura de Votos)",
            "Digite o canal da Twitch para computar votos automaticamente (!voto 1, !voto 2, !voto 3):\n(Não necessita de senha ou token para votar)",
            text=def_channel
        )
        if not ok or not channel.strip():
            return

        clean_channel = channel.strip().lstrip("#").lower()

        try:
            bot.vote_received.disconnect(self._on_bot_vote_received)
        except Exception:
            pass
        try:
            bot.status_changed.disconnect(self._on_bot_status_changed)
        except Exception:
            pass

        bot.vote_received.connect(self._on_bot_vote_received)
        bot.status_changed.connect(self._on_bot_status_changed)

        bot.start_bot(clean_channel)
        self.btnChatBot.setText(f"🟢 #{clean_channel[:10]}")
        self.btnChatBot.setStyleSheet("""
            QPushButton {
                background-color: #065f46;
                border: 1px solid #10b981;
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: bold;
                color: #ffffff;
            }
        """)

    def _on_bot_vote_received(self, option_idx: int, username: str):
        choice_view = getattr(self.dashboard, 'chat_choice_view', None) or getattr(self.dashboard, 'chatChoiceView', None)
        if choice_view and hasattr(choice_view, 'onAddChatVote'):
            choice_view.onAddChatVote(option_idx)
        get_sound_manager().play("click")
        unlock_achievement("democracy", self.dashboard or self)

    def _on_bot_status_changed(self, connected: bool, msg: str):
        if not connected and hasattr(self, 'btnChatBot'):
            self.btnChatBot.setText("💬 Bot Twitch")
            self.btnChatBot.setStyleSheet("")
