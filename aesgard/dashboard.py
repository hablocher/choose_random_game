# -*- coding: utf-8 -*-
"""
Modern Gaming Dashboard for Canino Gaming (Inspirado em Caninos Brancos de Jack London).
Refactored modular orchestrator window coordinating UI views, audio, and streaming features.
"""
import os
import sys
import random
import threading
import logging
import webbrowser
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QSplitter, QMessageBox, QStackedWidget,
    QButtonGroup, QCheckBox, QFrame, QFileDialog, QMenu, QDialog, QPlainTextEdit
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt6.QtGui import QFont, QPixmap, QShortcut, QKeySequence

from aesgard.ui.styles import STYLESHEET
from aesgard.ui.theme import ThemedCentralWidget, extractChannelHandle, BACKGROUND_PRESETS
from aesgard.ui.views import (
    HeroCardWidget, DatabaseBrowserWidget, GotdView, GotyView,
    MetacriticView, GamesRankedView, RankingHallView,
    ChatChoiceView, LiveHistoryView, SessionBarWidget
)
from aesgard.database import getDatabaseStats, getPlayedGamesSet, setGameInstalled
from aesgard.gameutil import chooseGame, checkSingleGameInstalled
from aesgard.streamer import LiveHistoryManager, StreamerOverlayWindow
from aesgard.web_overlay import start_overlay_server, stop_overlay_server, update_overlay_channel
from aesgard.sound import get_sound_manager
from aesgard.achievements import AchievementsDialog
from aesgard.analytics import AnalyticsDialog
from aesgard.config_dialog import ConfigDialog
from aesgard.wheel_dialog import WheelPanelWidget
from aesgard.privacy import is_obs_running, redact_sensitive_text
from aesgard.ui import detectPlatform, formatDisplayName

logger = logging.getLogger(__name__)


class _QtLogSignalBridge(QObject):
    """Thread-safe signal bridge from Python logging to Qt widgets."""
    logEmitted = pyqtSignal(str, int)  # (formatted_message, levelno)


class _QtLogHandler(logging.Handler):
    def __init__(self, bridge: _QtLogSignalBridge):
        super().__init__()
        self.bridge = bridge

    def emit(self, record):
        try:
            msg = self.format(record)
            self.bridge.logEmitted.emit(msg, record.levelno)
        except Exception:
            pass


class LogConsoleDialog(QDialog):
    """Real-time non-modal in-app console log viewer for debugging without Alt+Tab."""
    def __init__(self, buffer_lines, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🖥️ Console de Log em Tempo Real (Privacidade Ativa) — Canino Gaming")
        self.resize(860, 420)
        self.setStyleSheet("""
            QDialog { background-color: #070d16; color: #e2ecf5; }
            QPlainTextEdit {
                background-color: #04080f;
                border: 1px solid #1c324b;
                border-radius: 8px;
                color: #cbd5e1;
                font-family: 'Consolas', 'Cascadia Mono', monospace;
                font-size: 11px;
                padding: 8px;
            }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.textEdit = QPlainTextEdit()
        self.textEdit.setReadOnly(True)
        self.textEdit.setMaximumBlockCount(1000)
        layout.addWidget(self.textEdit, 1)

        btnRow = QHBoxLayout()
        btnClear = QPushButton("🧹 Limpar")
        btnClear.setObjectName("BtnSecondary")
        btnClear.clicked.connect(self.textEdit.clear)
        btnCopy = QPushButton("📋 Copiar Tudo")
        btnCopy.setObjectName("BtnSecondary")
        btnCopy.clicked.connect(lambda: QApplication.clipboard().setText(redact_sensitive_text(self.textEdit.toPlainText(), redact_paths=True)))
        btnClose = QPushButton("Fechar")
        btnClose.setObjectName("BtnSecondary")
        btnClose.clicked.connect(self.hide)
        btnRow.addWidget(btnClear)
        btnRow.addWidget(btnCopy)
        btnRow.addStretch()
        btnRow.addWidget(btnClose)
        layout.addLayout(btnRow)

        for line, lvl in buffer_lines:
            self.append_line(line, lvl)

    def _is_light_mode(self) -> bool:
        p = self.parent()
        cfg = getattr(p, "config", None) if p is not None else None
        return (getattr(cfg, "themeMode", "dark") or "dark").strip().lower() == "light"

    def append_line(self, line: str, levelno: int = logging.INFO):
        import html
        is_light = self._is_light_mode()
        if levelno >= logging.ERROR:
            color = "#b91c1c" if is_light else "#f87171"
        elif levelno >= logging.WARNING:
            color = "#b45309" if is_light else "#fbbf24"
        elif levelno >= logging.INFO:
            color = "#1e293b" if is_light else "#cbd5e1"
        else:
            color = "#475569" if is_light else "#64748b"
        self.textEdit.appendHtml(f'<span style="color:{color};">{html.escape(line)}</span>')
        sb = self.textEdit.verticalScrollBar()
        sb.setValue(sb.maximum())

    def rerender_buffer(self, buffer_lines):
        self.textEdit.clear()
        for line, lvl in buffer_lines:
            self.append_line(line, lvl)


class GamingDashboard(QMainWindow):
    """
    Main Application Window for Canino Gaming.
    Acts as the lean orchestrator coordinating modular view components:
    - HeroCardWidget (Spotlight randomizer, roulette, mystery mode)
    - DatabaseBrowserWidget (Searchable table and status filters)
    - GotdView (Game of the day - Instinto Selvagem)
    - GotyView (Game of the year - Ouro de Klondike)
    - ChatChoiceView (Triple candidate stream poll)
    - LiveHistoryView (Broadcast logs and notes)
    - SessionBarWidget (Active gameplay stopwatch)
    """

    installCheckResult = pyqtSignal(str, bool, bool)  # (game_name, is_installed, is_manual)

    def __init__(self, content, initialChoice, steamOwnedGames, config):
        super().__init__()
        self.config = config
        self.content = [g[0] if isinstance(g, (tuple, list)) else g for g in (content or [])]
        self.currentChoice = initialChoice[0] if isinstance(initialChoice, (tuple, list)) else initialChoice
        self.lastDrawnGame = self.currentChoice
        self.steamOwnedGames = steamOwnedGames
        self.currentGotd = None
        self.currentGoty = None
        self.liveHistoryMgr = LiveHistoryManager(dbPath=getattr(self.config, 'DatabaseName', 'Games.db'))
        self.overlayWindow = None

        # Attach real-time thread-safe log handler (ring buffer of last 500 lines)
        self._logBuffer = []
        self._logDialog = None
        self._logBridge = _QtLogSignalBridge(self)
        self._logBridge.logEmitted.connect(self._onLogMessage)
        self._qtLogHandler = _QtLogHandler(self._logBridge)
        self._qtLogHandler.setFormatter(logging.Formatter(
            '[%(levelname)s] %(asctime)s - %(name)s: %(message)s', datefmt='%H:%M:%S'
        ))
        logging.getLogger().addHandler(self._qtLogHandler)

        # Start Web Overlay Server for OBS (port 8089)
        try:
            self.overlayServerStarted = start_overlay_server(port=8089)
            liveChannelUrl = getattr(self.config, 'streamerYouTubeLiveChannel', '').strip()
            mainChannelUrl = getattr(self.config, 'streamerYouTubeMainChannel', '').strip()
            handle = extractChannelHandle(liveChannelUrl or mainChannelUrl, "@Hablocher")
            update_overlay_channel(handle)
        except Exception as e:
            logger.warning(f"Não foi possível iniciar servidor de overlay web: {e}")
            self.overlayServerStarted = False

        self.setWindowTitle("Canino Gaming - Backlog Selvagem & Live Stream Assistant")
        w = getattr(self.config, 'uiWindowWidth', 1280)
        h = getattr(self.config, 'uiWindowHeight', 780)
        min_w = getattr(self.config, 'uiMinWidth', 1100)
        min_h = getattr(self.config, 'uiMinHeight', 680)
        self.resize(w, h)
        self.setMinimumSize(min_w, min_h)
        self.setStyleSheet(STYLESHEET)

        # Central Container with Caninos Brancos Background Theme
        self.bgImagePath = getattr(self.config, 'themeBackgroundImage', 'assets/backgrounds/caninos_brancos_lpm.png')
        self.bgOpacity = getattr(self.config, 'themeBackgroundOpacity', 0.22)
        get_sound_manager().set_theme_mode(getattr(self.config, 'themeSounds', True))

        self.centralContainer = ThemedCentralWidget(self)
        self.setCentralWidget(self.centralContainer)
        self._bgPixmap = None
        if self.bgImagePath and os.path.exists(self.bgImagePath):
            self._bgPixmap = QPixmap(self.bgImagePath)
        self.centralContainer.setBackground(self._bgPixmap, self.bgOpacity)

        self.mainLayout = QVBoxLayout(self.centralContainer)
        self.mainLayout.setContentsMargins(16, 12, 16, 12)
        self.mainLayout.setSpacing(10)

        # 1. Header Section (Brand, KPI Ribbon, and Quick Tools)
        self.buildHeaderSection()

        # 2. Navigation Bar (Segmented Control Tabs)
        self.buildNavBar()

        # 2.5 Active Gameplay Session Bar
        self.session_bar = SessionBarWidget(self)
        self.mainLayout.addWidget(self.session_bar)

        # 2.6 Post-Install Completion Monitor Bar (hidden until an install starts)
        self._installingGame = None
        self._installPollInFlight = False
        self._installMonitorTimer = QTimer(self)
        self._installMonitorTimer.setInterval(15000)
        self._installMonitorTimer.timeout.connect(lambda: self._checkInstallStatus(manual=False))
        self.installCheckResult.connect(self._onInstallCheckResult)

        self.installMonitorBar = QFrame()
        self.installMonitorBar.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0c1f35, stop:1 #112a46);
                border: 1px solid #38bdf8;
                border-radius: 10px;
                padding: 4px 10px;
            }
        """)
        im_layout = QHBoxLayout(self.installMonitorBar)
        im_layout.setContentsMargins(8, 4, 8, 4)
        im_layout.setSpacing(10)
        self.lblInstallMonitor = QLabel("📥 Monitorando instalação...")
        self.lblInstallMonitor.setStyleSheet("color: #7dd3fc; font-weight: bold; font-size: 12px;")
        im_layout.addWidget(self.lblInstallMonitor, 1)

        btnCheckInstallNow = QPushButton("🔄 Verificar agora")
        btnCheckInstallNow.setObjectName("BtnSecondary")
        btnCheckInstallNow.setCursor(Qt.CursorShape.PointingHandCursor)
        btnCheckInstallNow.clicked.connect(lambda: self._checkInstallStatus(manual=True))
        im_layout.addWidget(btnCheckInstallNow)

        btnStopInstallMonitor = QPushButton("✕ Parar")
        btnStopInstallMonitor.setObjectName("BtnSecondary")
        btnStopInstallMonitor.setCursor(Qt.CursorShape.PointingHandCursor)
        btnStopInstallMonitor.clicked.connect(self.stopInstallMonitor)
        im_layout.addWidget(btnStopInstallMonitor)

        self.installMonitorBar.hide()
        self.mainLayout.addWidget(self.installMonitorBar)

        # 3. Stacked Container for Views
        self.stack = QStackedWidget()
        self.mainLayout.addWidget(self.stack, 1)

        # View 0: Sorteador Geral & Explorador do Banco
        self.viewMain = self.buildMainView()
        self.stack.addWidget(self.viewMain)

        # View 1: Instinto Selvagem (Game of the Day)
        self.gotd_view = GotdView(self)
        self.stack.addWidget(self.gotd_view)

        # View 2: Hall do GOTY (Ouro de Klondike)
        self.goty_view = GotyView(self)
        self.stack.addWidget(self.goty_view)

        # View 3: Escolha da Matilha (Chat Choice Trio)
        self.chat_choice_view = ChatChoiceView(self)
        self.stack.addWidget(self.chat_choice_view)

        # View 4: Trilhas Percorridas (Live History)
        self.live_history_view = LiveHistoryView(self)
        self.stack.addWidget(self.live_history_view)

        # View 5: Biblioteca Completa (Database Browser full-width)
        self.database_browser = DatabaseBrowserWidget(self)
        self.stack.addWidget(self.database_browser)

        # View 6: Hall of Metacritic (Top 10 por ano na biblioteca)
        self.metacritic_view = MetacriticView(self)
        self.stack.addWidget(self.metacritic_view)

        # View 7: Hall do GamesRanked (ranking ao vivo do gamesranked.app)
        self.gamesranked_view = GamesRankedView(self)
        self.stack.addWidget(self.gamesranked_view)

        # View 8: Hall do OpenCritic (por ano, ao vivo do opencritic.com)
        self.opencritic_view = RankingHallView(
            self,
            source_key="opencritic",
            title="🎖️ Hall do OpenCritic",
            accent="#f97316",
            site_url="https://opencritic.com/browse/all",
            allow_all_time=False,
        )
        self.stack.addWidget(self.opencritic_view)

        # View 9: Steam Top 250 (geral e por ano, ao vivo do steam250.com)
        self.steam250_view = RankingHallView(
            self,
            source_key="steam250",
            title="🔥 Steam Top 250",
            accent="#38bdf8",
            site_url="https://steam250.com/top250",
            allow_all_time=True,
        )
        self.stack.addWidget(self.steam250_view)

        # Dedicated Stream / Live Tools view (index 10)
        from aesgard.ui.views.live_tools_view import LiveToolsView
        self.live_tools_view = LiveToolsView(self)
        self.stack.addWidget(self.live_tools_view)

        # Initial Data Refresh
        self.updateHeroDisplay(self.currentChoice)
        self.refreshStats()
        self.refreshTable()
        self.gotd_view.onRerollGotd(initial=True)
        self.goty_view.onRerollGoty(initial=True)

        # Apply saved language & 3D wolf detail level globally
        try:
            from aesgard.i18n import set_language, t
            set_language(getattr(self.config, 'language', 'pt-BR'))
            self.setWindowTitle(t("app.title"))
        except Exception:
            pass
        try:
            from aesgard.wheel_dialog import set_wolf_3d_detail
            set_wolf_3d_detail(getattr(self.config, 'wolf3dDetail', 2))
        except Exception:
            pass

        # Keyboard Shortcuts (configurable via [HOTKEYS] in .ini)
        hk_spin = getattr(self.config, 'hotkeySpin', 'Space') or 'Space'
        hk_full = getattr(self.config, 'hotkeyFullscreen', 'F11') or 'F11'
        hk_curt = getattr(self.config, 'hotkeyCurtain', 'F10') or 'F10'
        hk_soon = getattr(self.config, 'hotkeyStartingSoon', 'F9') or 'F9'

        self._scSearch = QShortcut(QKeySequence("Ctrl+F"), self)
        self._scSearch.activated.connect(self._focusLibrarySearch)
        self._scSpin = QShortcut(QKeySequence(hk_spin), self)
        self._scSpin.setContext(Qt.ShortcutContext.WindowShortcut)
        self._scSpin.activated.connect(self._onSpaceSpin)
        self._scFullscreen = QShortcut(QKeySequence(hk_full), self)
        self._scFullscreen.activated.connect(self._toggleFullscreen)
        self._scStartingSoon = QShortcut(QKeySequence(hk_soon), self)
        self._scStartingSoon.setContext(Qt.ShortcutContext.WindowShortcut)
        self._scStartingSoon.activated.connect(self.toggleStartingSoon)
        self._scPrivacyCurtain = QShortcut(QKeySequence(hk_curt), self)
        self._scPrivacyCurtain.setContext(Qt.ShortcutContext.WindowShortcut)
        self._scPrivacyCurtain.activated.connect(self.togglePrivacyCurtain)
        self._scExit = QShortcut(QKeySequence("Escape"), self)
        self._scExit.setContext(Qt.ShortcutContext.WindowShortcut)
        self._scExit.activated.connect(self.onExitApp)

        # Privacy Curtain (F10) & Starting Soon (F9) state
        self._privacyCurtain = None
        self._curtainPrevMuted = False
        self._startingSoonOverlay = None
        self._startingSoonRemaining = int(getattr(self.config, 'startingSoonMinutes', 5)) * 60
        self._startingSoonTimer = None
        self._marathonQueue = []
        self._obsNotifiedDnd = False
        self._obsTimer = QTimer(self)
        self._obsTimer.setInterval(5000)
        self._obsTimer.timeout.connect(self._updateLiveSafeBadge)
        self._obsTimer.start()
        self._updateLiveSafeBadge()

        self.centerOnScreen()
        self.retranslateUi()
        self.applyThemeMode(getattr(self.config, 'themeMode', 'dark'))

    def applyThemeMode(self, mode: str):
        """Applies Dark (default) or harmonized Pastel Light theme across the app and child widgets."""
        m = (mode or "dark").strip().lower()
        if hasattr(self, "config") and self.config is not None:
            self.config.themeMode = m
        if not hasattr(self, "_baseStylesheet"):
            self._baseStylesheet = self.styleSheet()
        from aesgard.i18n import transform_qss_to_pastel_light, apply_pastel_theme_to_tree, build_qt_palette
        app = QApplication.instance()
        if app is not None:
            app.setPalette(build_qt_palette(m))
        self.setPalette(build_qt_palette(m))
        if m == "light":
            self.setStyleSheet(transform_qss_to_pastel_light(self._baseStylesheet))
            apply_pastel_theme_to_tree(self, "light")
            logger.info("[THEME] Switched UI theme to Pastel Light mode.")
        else:
            self.setStyleSheet(self._baseStylesheet)
            apply_pastel_theme_to_tree(self, "dark")
            logger.info("[THEME] Switched UI theme to Arctic Dark mode.")
        if hasattr(self, "centralContainer") and self.centralContainer:
            if hasattr(self.centralContainer, "setThemeMode"):
                self.centralContainer.setThemeMode(m)
        if hasattr(self, "wheel_panel") and self.wheel_panel:
            self.wheel_panel.update()
        if getattr(self, "_logDialog", None) is not None:
            if not hasattr(self._logDialog, "_base_log_qss"):
                self._logDialog._base_log_qss = self._logDialog.styleSheet()
            self._logDialog.setStyleSheet(
                transform_qss_to_pastel_light(self._logDialog._base_log_qss) if m == "light" else self._logDialog._base_log_qss
            )
            self._logDialog.rerender_buffer(self._logBuffer)

    def retranslateUi(self):
        """Updates main window, navigation, header, overlays, and views immediately after language switch."""
        try:
            from aesgard.i18n import t
            self.setWindowTitle(t("app.title"))
            nav_map = [
                ("btnNavMain", "nav.main"),
                ("btnNavLibrary", "nav.library"),
                ("btnNavGotd", "nav.gotd"),
                ("btnNavGoty", "nav.goty"),
                ("btnNavMetacritic", "nav.metacritic"),
                ("btnNavGamesRanked", "nav.gamesranked"),
                ("btnNavOpenCritic", "nav.opencritic"),
                ("btnNavSteam250", "nav.steam250"),
                ("btnNavLiveTools", "nav.live_tools"),
                ("btnNavChatChoice", "nav.chat_poll"),
                ("btnNavLiveHistory", "nav.history"),
                ("btnWebOverlay", "header.overlay"),
                ("btnAnalytics", "header.analytics"),
                ("btnAchievements", "header.trophies"),
                ("btnConfig", "header.config"),
                ("btnLogConsole", "header.log"),
                ("btnExit", "header.exit"),
            ]
            for attr, key in nav_map:
                w = getattr(self, attr, None)
                if w is not None:
                    w.setText(t(key))
            if hasattr(self, 'btnPrivacyCurtain') and self.btnPrivacyCurtain:
                self.btnPrivacyCurtain.setToolTip(t("header.curtain_tip"))
            if hasattr(self, 'btnGamepad') and self.btnGamepad:
                self.btnGamepad.setToolTip(t("header.gamepad_tip"))
            if hasattr(self, 'subtitleLabel') and self.subtitleLabel:
                self.subtitleLabel.setText(t("header.subtitle"))
            if hasattr(self, 'chkRoulette') and self.chkRoulette:
                self.chkRoulette.setText(t("nav.roulette_live"))
            if hasattr(self, 'btnObsOverlay') and self.btnObsOverlay:
                self.btnObsOverlay.setText(t("nav.obs_window"))
            for kpi_attr, key in (
                ("kpiTotal", "kpi.games"),
                ("kpiInstalled", "kpi.installed"),
                ("kpiPlayed", "kpi.played"),
                ("kpiFinished", "kpi.finished"),
                ("kpiPct", "kpi.pct"),
            ):
                box = getattr(self, kpi_attr, None)
                if box is not None:
                    # Update the small uppercase caption label (2nd QLabel inside createKpiItem)
                    lbls = box.findChildren(QLabel)
                    if len(lbls) >= 2:
                        lbls[1].setText(t(key).upper())
            if hasattr(self, 'lblLiveSafe') and self.lblLiveSafe and self.lblLiveSafe.isVisible():
                self.lblLiveSafe.setText(t("header.live_safe"))
            if hasattr(self, 'hero_card') and hasattr(self.hero_card, 'retranslateUi'):
                self.hero_card.retranslateUi()
            if hasattr(self, 'wheel_panel') and hasattr(self.wheel_panel, 'retranslateUi'):
                self.wheel_panel.retranslateUi()
            if hasattr(self, 'live_tools_view') and hasattr(self.live_tools_view, 'retranslateUi'):
                self.live_tools_view.retranslateUi()
            from aesgard.i18n import get_language, translate_widget_tree
            translate_widget_tree(self, get_language())
        except Exception as exc:
            logger.debug(f"[I18N] retranslateUi skipped: {exc}")

    def _toggleFullscreen(self):
        if self.isFullScreen():
            logger.info("[UI] Exiting fullscreen mode (F11).")
            self.showNormal()
        else:
            logger.info("[UI] Entering borderless fullscreen mode (F11).")
            self.showFullScreen()

    def _focusLibrarySearch(self):
        self.switchView(5)
        if hasattr(self, 'database_browser') and hasattr(self.database_browser, 'searchBox'):
            self.database_browser.searchBox.setFocus()
            self.database_browser.searchBox.selectAll()

    def _onSpaceSpin(self):
        fw = QApplication.focusWidget()
        from PyQt6.QtWidgets import QLineEdit, QTextEdit
        if isinstance(fw, (QLineEdit, QTextEdit)):
            return
        if self.stack.currentIndex() == 0 and hasattr(self, 'wheel_panel'):
            self.wheel_panel.start_spin()

    def startInstallMonitor(self, gameEntry: str):
        """Starts monitoring whether an uninstalled game has finished installing."""
        if not gameEntry:
            return
        self._installingGame = gameEntry
        logger.info(f"[INSTALL] Started monitoring installation for '{formatDisplayName(gameEntry)}' (every 15s).")
        self.lblInstallMonitor.setText(
            f"📥 Monitorando instalação: {formatDisplayName(gameEntry)} (verificando a cada 15s)"
        )
        self.installMonitorBar.show()
        self._installMonitorTimer.start()
        self._checkInstallStatus(manual=False)

    def stopInstallMonitor(self):
        if self._installingGame:
            logger.info(f"[INSTALL] Stopped monitoring '{formatDisplayName(self._installingGame)}'.")
        self._installMonitorTimer.stop()
        self._installingGame = None
        self.installMonitorBar.hide()

    def _checkInstallStatus(self, manual: bool = False):
        target = self._installingGame
        if not target or self._installPollInFlight:
            return
        self._installPollInFlight = True
        if manual:
            self.lblInstallMonitor.setText(f"🔄 Verificando instalação de {formatDisplayName(target)}...")

        def _worker():
            installed = False
            try:
                installed = checkSingleGameInstalled(target, self.config)
            except Exception as exc:
                logger.debug(f"Install check error: {exc}")
            self.installCheckResult.emit(target, installed, manual)

        threading.Thread(target=_worker, daemon=True).start()

    def _onInstallCheckResult(self, target: str, is_installed: bool, is_manual: bool):
        self._installPollInFlight = False
        if target != self._installingGame:
            return
        display_name = formatDisplayName(target)
        if is_installed:
            logger.info(f"[INSTALL] Completed: '{display_name}' marked installed=1.")
            self._installMonitorTimer.stop()
            self._installingGame = None
            self.installMonitorBar.hide()
            setGameInstalled(target, 1)
            get_sound_manager().play("victory")
            self.refreshStats()
            self.refreshTable()
            if getattr(self, 'currentChoice', None) == target:
                self.updateHeroDisplay(target)
            QMessageBox.information(
                self,
                "Instalação Concluída!",
                f"🎉 <b>{display_name}</b> terminou de instalar e já está pronto para jogar!"
            )
        elif is_manual:
            self.lblInstallMonitor.setText(
                f"⏳ {display_name} ainda não terminou de instalar. Continuando monitoramento..."
            )

    def centerOnScreen(self):
        screen = QApplication.primaryScreen().geometry()
        x = (screen.width() - self.width()) // 2
        y = (screen.height() - self.height()) // 2
        self.move(x, y)

    # -------------------------------------------------------------
    # 1. Header & KPI Section
    # -------------------------------------------------------------
    def buildHeaderSection(self):
        headerLayout = QHBoxLayout()
        headerLayout.setSpacing(12)

        # 1. Brand Lockup
        brandFrame = QFrame()
        brandFrame.setObjectName("BrandFrame")
        brandLayout = QVBoxLayout(brandFrame)
        brandLayout.setContentsMargins(0, 0, 0, 0)
        brandLayout.setSpacing(1)

        titleLabel = QLabel("🐺 CANINO GAMING")
        titleLabel.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        titleLabel.setStyleSheet("color: #ffffff; letter-spacing: 0.8px;")

        self.subtitleLabel = QLabel("Backlog Selvagem & Live Assistant")
        subtitleLabel = self.subtitleLabel
        subtitleLabel.setFont(QFont("Segoe UI", 8))
        subtitleLabel.setStyleSheet("color: #7dd3fc;")

        brandLayout.addWidget(titleLabel)
        brandLayout.addWidget(subtitleLabel)
        headerLayout.addWidget(brandFrame)

        headerLayout.addStretch()

        # 2. KPI Stats Ribbon (Integrated, sleek, frosted capsule)
        ribbon = QFrame()
        ribbon.setObjectName("StatRibbon")
        ribbon.setMinimumWidth(450)
        ribbonLayout = QHBoxLayout(ribbon)
        ribbonLayout.setContentsMargins(12, 3, 12, 3)
        ribbonLayout.setSpacing(8)

        self.kpiTotal = self.createKpiItem("0", "Jogos", "#38bdf8", "Total de jogos no território")
        self.kpiInstalled = self.createKpiItem("0", "Na Toca", "#10b981", "Jogos instalados no PC")
        self.kpiPlayed = self.createKpiItem("0", "Caçadas", "#818cf8", "Sessões de gameplay")
        self.kpiFinished = self.createKpiItem("0", "Zerados", "#f59e0b", "Jogos finalizados")
        self.kpiBacklog = self.createKpiItem("0%", "Zerado", "#34d399", "Taxa de conclusão do backlog")

        ribbonLayout.addWidget(self.kpiTotal)
        ribbonLayout.addWidget(self.createDivider())
        ribbonLayout.addWidget(self.kpiInstalled)
        ribbonLayout.addWidget(self.createDivider())
        ribbonLayout.addWidget(self.kpiPlayed)
        ribbonLayout.addWidget(self.createDivider())
        ribbonLayout.addWidget(self.kpiFinished)
        ribbonLayout.addWidget(self.createDivider())
        ribbonLayout.addWidget(self.kpiBacklog)

        # Backward compatibility pointers
        self.statTotal = self.kpiTotal
        self.statInstalled = self.kpiInstalled
        self.statPlayed = self.kpiPlayed
        self.statFinished = self.kpiFinished
        self.statBacklog = self.kpiBacklog

        headerLayout.addWidget(ribbon)
        headerLayout.addStretch()

        # 3. Quick Action Toolbar
        toolLayout = QHBoxLayout()
        toolLayout.setSpacing(6)

        # YouTube Channels (Compact, elegant icon buttons with rich tooltips)
        mainChannelUrl = getattr(self.config, 'streamerYouTubeMainChannel', '').strip()
        liveChannelUrl = getattr(self.config, 'streamerYouTubeLiveChannel', '').strip()
        if mainChannelUrl:
            mainHandle = extractChannelHandle(mainChannelUrl, "@CanalPrincipal")
            btnYtMain = QPushButton("📺")
            btnYtMain.setFixedSize(32, 28)
            btnYtMain.setObjectName("BtnSecondary")
            btnYtMain.setCursor(Qt.CursorShape.PointingHandCursor)
            btnYtMain.setToolTip(f"Canal Principal no YouTube:\n{mainHandle}\n{mainChannelUrl}")
            btnYtMain.setStyleSheet("color: #ff7675; border-color: #e11d48; font-weight: bold; font-size: 13px;")
            btnYtMain.clicked.connect(lambda: self._openExternalUrlSafe(mainChannelUrl, "Canal Principal no YouTube"))
            toolLayout.addWidget(btnYtMain)

        if liveChannelUrl:
            liveHandle = extractChannelHandle(liveChannelUrl, "@CanalLives")
            btnYtLive = QPushButton("🔴")
            btnYtLive.setFixedSize(32, 28)
            btnYtLive.setObjectName("BtnSecondary")
            btnYtLive.setCursor(Qt.CursorShape.PointingHandCursor)
            btnYtLive.setToolTip(f"Canal de Lives no YouTube:\n{liveHandle}\n{liveChannelUrl}")
            btnYtLive.setStyleSheet("color: #a29bfe; border-color: #6366f1; font-weight: bold; font-size: 11px;")
            btnYtLive.clicked.connect(lambda: self._openExternalUrlSafe(liveChannelUrl, "Canal de Lives no YouTube"))
            toolLayout.addWidget(btnYtLive)

        self.btnWebOverlay = QPushButton("📡 Overlay")
        self.btnWebOverlay.setObjectName("BtnSecondary")
        self.btnWebOverlay.setToolTip("Abrir Overlay Web HTML5 para OBS Studio")
        self.btnWebOverlay.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnWebOverlay.clicked.connect(self.onOpenWebOverlay)
        toolLayout.addWidget(self.btnWebOverlay)

        self.btnAnalytics = QPushButton("📊 Métricas")
        self.btnAnalytics.setObjectName("BtnSecondary")
        self.btnAnalytics.setToolTip("Visualizar gráficos e estatísticas da biblioteca")
        self.btnAnalytics.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnAnalytics.clicked.connect(self.onOpenAnalytics)
        toolLayout.addWidget(self.btnAnalytics)

        self.btnAchievements = QPushButton("🏆 Troféus")
        self.btnAchievements.setObjectName("BtnSecondary")
        self.btnAchievements.setToolTip("Galeria com conquistas e troféus")
        self.btnAchievements.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnAchievements.clicked.connect(self.onOpenAchievements)
        toolLayout.addWidget(self.btnAchievements)

        self.btnSound = QPushButton("🔊")
        self.btnSound.setFixedSize(32, 28)
        self.btnSound.setObjectName("BtnSecondary")
        self.btnSound.setToolTip("Ativar/Desativar efeitos sonoros")
        self.btnSound.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnSound.clicked.connect(self.onToggleSound)
        toolLayout.addWidget(self.btnSound)

        self.btnConfig = QPushButton("⚙️ Config")
        self.btnConfig.setObjectName("BtnConfig")
        self.btnConfig.setToolTip("Painel de configurações gerais")
        self.btnConfig.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnConfig.clicked.connect(self.onOpenConfigDialog)
        toolLayout.addWidget(self.btnConfig)

        self.btnLogConsole = QPushButton("🖥️ Log")
        self.btnLogConsole.setObjectName("BtnSecondary")
        self.btnLogConsole.setToolTip("Abre/oculta o console de log em tempo real (sem Alt+Tab)")
        self.btnLogConsole.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnLogConsole.clicked.connect(self.onToggleLogConsole)
        toolLayout.addWidget(self.btnLogConsole)

        self.btnGamepad = QPushButton("🎮")
        self.btnGamepad.setFixedSize(34, 28)
        self.btnGamepad.setObjectName("BtnSecondary")
        self.btnGamepad.setCheckable(True)
        self.btnGamepad.setToolTip("Ativa/Desativa mapeador de Controle (Joystick → Teclado) para DOSBox/eXoDOS")
        self.btnGamepad.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnGamepad.clicked.connect(self.onToggleGamepad)
        toolLayout.addWidget(self.btnGamepad)

        self.btnPrivacyCurtain = QPushButton("🛡️")
        self.btnPrivacyCurtain.setFixedSize(32, 28)
        self.btnPrivacyCurtain.setObjectName("BtnSecondary")
        self.btnPrivacyCurtain.setToolTip("Modo Cortina / Escudo de Privacidade (F10) — oculta a tela com 'Já Voltamos'")
        self.btnPrivacyCurtain.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnPrivacyCurtain.clicked.connect(self.togglePrivacyCurtain)
        toolLayout.addWidget(self.btnPrivacyCurtain)

        self.lblLiveSafe = QLabel("LIVE SAFE")
        self.lblLiveSafe.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblLiveSafe.setVisible(False)
        self.lblLiveSafe.setStyleSheet(
            "background-color: #7f1d1d; color: #fecaca; border: 1px solid #ef4444; "
            "border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: bold;"
        )
        self.lblLiveSafe.setToolTip(
            "OBS/Streamlabs detectado — proteções de live ativas:\n"
            "• ConfigDialog e Abrir Pasta bloqueados\n"
            "• Caminhos e segredos redigidos no log e overlay\n"
            "• Confirmação antes de abrir navegador externo"
        )
        toolLayout.addWidget(self.lblLiveSafe)

        self.btnExit = QPushButton("🚪 Sair")
        self.btnExit.setObjectName("BtnSecondary")
        self.btnExit.setToolTip("Encerra o aplicativo fechando o servidor OBS, bot, roleta e timers corretamente")
        self.btnExit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnExit.setStyleSheet("""
            QPushButton {
                background-color: #1f1218;
                border: 1px solid #7f1d1d;
                color: #fca5a5;
                font-size: 11px;
                font-weight: bold;
                border-radius: 6px;
                padding: 5px 10px;
            }
            QPushButton:hover {
                background-color: #7f1d1d;
                border-color: #ef4444;
                color: #ffffff;
            }
        """)
        self.btnExit.clicked.connect(self.onExitApp)
        toolLayout.addWidget(self.btnExit)

        headerLayout.addLayout(toolLayout)
        self.mainLayout.addLayout(headerLayout)

    def createKpiItem(self, initialValue, labelText, valueColor="#38bdf8", toolTip=""):
        frame = QWidget()
        if toolTip:
            frame.setToolTip(toolTip)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(6, 1, 6, 1)
        layout.setSpacing(0)

        valLabel = QLabel(initialValue)
        valLabel.setObjectName("KpiValue")
        valLabel.setStyleSheet(f"color: {valueColor}; font-weight: 800; font-size: 13px;")
        valLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        descLabel = QLabel(labelText)
        descLabel.setObjectName("KpiLabel")
        descLabel.setStyleSheet("color: #8fa6bd; font-size: 9px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;")
        descLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(valLabel)
        layout.addWidget(descLabel)
        return frame

    def createDivider(self):
        lbl = QLabel("│")
        lbl.setObjectName("RibbonDivider")
        lbl.setStyleSheet("color: #1e334a; font-size: 12px; margin: 0 1px;")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return lbl

    # -------------------------------------------------------------
    # 2. Navigation Bar
    # -------------------------------------------------------------
    def buildNavBar(self):
        navContainer = QFrame()
        navContainer.setObjectName("NavContainer")
        navLayout = QHBoxLayout(navContainer)
        navLayout.setContentsMargins(6, 4, 6, 4)
        navLayout.setSpacing(6)

        self.btnNavMain = QPushButton("🎡 Roleta & Sorteio")
        self.btnNavMain.setProperty("class", "NavBtn")
        self.btnNavMain.setCheckable(True)
        self.btnNavMain.setChecked(True)
        self.btnNavMain.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavMain.clicked.connect(lambda: self.switchView(0))

        self.btnNavLibrary = QPushButton("📚 Biblioteca")
        self.btnNavLibrary.setProperty("class", "NavBtn")
        self.btnNavLibrary.setCheckable(True)
        self.btnNavLibrary.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavLibrary.clicked.connect(lambda: self.switchView(5))

        self.btnNavGotd = QPushButton("❄️ Jogo do Dia")
        self.btnNavGotd.setProperty("class", "NavBtn")
        self.btnNavGotd.setCheckable(True)
        self.btnNavGotd.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavGotd.clicked.connect(lambda: self.switchView(1))

        self.btnNavGoty = QPushButton("🏆 Hall do GOTY")
        self.btnNavGoty.setProperty("class", "NavBtn")
        self.btnNavGoty.setCheckable(True)
        self.btnNavGoty.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavGoty.clicked.connect(lambda: self.switchView(2))

        self.btnNavMetacritic = QPushButton("⭐ Hall of Metacritic")
        self.btnNavMetacritic.setProperty("class", "NavBtn")
        self.btnNavMetacritic.setCheckable(True)
        self.btnNavMetacritic.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavMetacritic.clicked.connect(lambda: self.switchView(6))

        self.btnNavGamesRanked = QPushButton("📈 Hall do GamesRanked")
        self.btnNavGamesRanked.setProperty("class", "NavBtn")
        self.btnNavGamesRanked.setCheckable(True)
        self.btnNavGamesRanked.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavGamesRanked.clicked.connect(lambda: self.switchView(7))

        self.btnNavOpenCritic = QPushButton("🎖️ OpenCritic")
        self.btnNavOpenCritic.setProperty("class", "NavBtn")
        self.btnNavOpenCritic.setCheckable(True)
        self.btnNavOpenCritic.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavOpenCritic.clicked.connect(lambda: self.switchView(8))

        self.btnNavSteam250 = QPushButton("🔥 Steam Top 250")
        self.btnNavSteam250.setProperty("class", "NavBtn")
        self.btnNavSteam250.setCheckable(True)
        self.btnNavSteam250.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavSteam250.clicked.connect(lambda: self.switchView(9))

        self.btnNavChatChoice = QPushButton("🐺 Enquete Live")
        self.btnNavChatChoice.setProperty("class", "NavBtn")
        self.btnNavChatChoice.setCheckable(True)
        self.btnNavChatChoice.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavChatChoice.clicked.connect(lambda: self.switchView(3))

        self.btnNavLiveTools = QPushButton("🎥 Ferramentas de Live")
        self.btnNavLiveTools.setProperty("class", "NavBtn")
        self.btnNavLiveTools.setCheckable(True)
        self.btnNavLiveTools.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavLiveTools.clicked.connect(lambda: self.switchView(10))

        self.btnNavLiveHistory = QPushButton("📜 Histórico de Lives")
        self.btnNavLiveHistory.setProperty("class", "NavBtn")
        self.btnNavLiveHistory.setCheckable(True)
        self.btnNavLiveHistory.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnNavLiveHistory.clicked.connect(lambda: self.switchView(4))

        self.navGroup = QButtonGroup(self)
        self.navGroup.addButton(self.btnNavMain)
        self.navGroup.addButton(self.btnNavLibrary)
        self.navGroup.addButton(self.btnNavGotd)
        self.navGroup.addButton(self.btnNavGoty)
        self.navGroup.addButton(self.btnNavMetacritic)
        self.navGroup.addButton(self.btnNavGamesRanked)
        self.navGroup.addButton(self.btnNavOpenCritic)
        self.navGroup.addButton(self.btnNavSteam250)
        self.navGroup.addButton(self.btnNavLiveTools)
        self.navGroup.addButton(self.btnNavChatChoice)
        self.navGroup.addButton(self.btnNavLiveHistory)

        navLayout.addWidget(self.btnNavMain)
        navLayout.addWidget(self.btnNavLibrary)
        navLayout.addWidget(self.btnNavGotd)
        navLayout.addWidget(self.btnNavGoty)
        navLayout.addWidget(self.btnNavMetacritic)
        navLayout.addWidget(self.btnNavGamesRanked)
        navLayout.addWidget(self.btnNavOpenCritic)
        navLayout.addWidget(self.btnNavSteam250)
        navLayout.addWidget(self.btnNavLiveTools)
        navLayout.addWidget(self.btnNavChatChoice)
        navLayout.addWidget(self.btnNavLiveHistory)
        navLayout.addStretch()

        # Streamer & OBS Controls
        self.chkRoulette = QCheckBox("🎰 Roleta Live")
        self.chkRoulette.setChecked(getattr(self.config, 'streamerRouletteEnabled', True))
        self.chkRoulette.setToolTip("Ativa o efeito visual de suspense de roleta antes de revelar o jogo")
        self.chkRoulette.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 11px;")
        navLayout.addWidget(self.chkRoulette)

        self.btnObsOverlay = QPushButton("🎥 Janela OBS")
        self.btnObsOverlay.setObjectName("BtnSecondary")
        self.btnObsOverlay.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnObsOverlay.setToolTip("Abre uma janela limpa com capa e título para captura direta no OBS")
        self.btnObsOverlay.clicked.connect(self.onOpenObsOverlay)
        navLayout.addWidget(self.btnObsOverlay)

        self.mainLayout.addWidget(navContainer)

    def switchView(self, index):
        logger.info(f"[UI] Switching view -> index={index}")
        self.stack.setCurrentIndex(index)
        # Auto-pause wheel animations on inactive tabs to save CPU/GPU
        if hasattr(self, 'wheel_panel') and self.wheel_panel:
            wp = self.wheel_panel
            if index == 0:
                if hasattr(wp, '_bg_timer') and not wp._bg_timer.isActive():
                    wp._bg_timer.start()
                if hasattr(wp, 'wheel') and hasattr(wp.wheel, '_idle_timer') and not wp.wheel._idle_timer.isActive():
                    wp.wheel._idle_timer.start()
            elif not getattr(wp.wheel, 'is_spinning', False):
                if hasattr(wp, '_bg_timer'):
                    wp._bg_timer.stop()
                if hasattr(wp, 'wheel') and hasattr(wp.wheel, '_idle_timer'):
                    wp.wheel._idle_timer.stop()
        if index == 0:
            self.btnNavMain.setChecked(True)
        elif index == 1:
            self.btnNavGotd.setChecked(True)
        elif index == 2:
            self.btnNavGoty.setChecked(True)
            self.goty_view.refreshGotyTable()
        elif index == 3:
            self.btnNavChatChoice.setChecked(True)
            if not self.chat_choice_view.chatChoiceTrio:
                self.chat_choice_view.onRerollChatChoice()
        elif index == 4:
            self.btnNavLiveHistory.setChecked(True)
            self.live_history_view.refreshLiveHistoryTable()
        elif index == 5:
            self.btnNavLibrary.setChecked(True)
        elif index == 10 and hasattr(self, 'btnNavLiveTools'):
            self.btnNavLiveTools.setChecked(True)
            self.refreshTable()
        elif index == 6:
            self.btnNavMetacritic.setChecked(True)
            if hasattr(self, 'metacritic_view'):
                self.metacritic_view.refreshTable()
        elif index == 7:
            self.btnNavGamesRanked.setChecked(True)
            if hasattr(self, 'gamesranked_view'):
                self.gamesranked_view.refreshTable()
        elif index == 8:
            self.btnNavOpenCritic.setChecked(True)
            if hasattr(self, 'opencritic_view'):
                self.opencritic_view.refreshTable()
        elif index == 9:
            self.btnNavSteam250.setChecked(True)
            if hasattr(self, 'steam250_view'):
                self.steam250_view.refreshTable()

    # -------------------------------------------------------------
    # 3. View 0: Sorteador Geral & Explorador do Banco
    # -------------------------------------------------------------
    def buildMainView(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)

        # Modular Hero Card Widget (Left: Winner Spotlight)
        self.hero_card = HeroCardWidget(self)
        self.hero_card.setMinimumWidth(340)
        self.hero_card.setMaximumWidth(460)
        splitter.addWidget(self.hero_card)

        # Centerpiece Wheel of Fortune Panel (100% independent from HeroCardWidget)
        self._sessionSkippedGames = set()
        only_inst_default = getattr(self.config, 'wheelOnlyInstalledDefault', True)
        self.wheel_panel = WheelPanelWidget(self.sampleWheelCandidates(only_installed=only_inst_default), self)
        if hasattr(self.wheel_panel, 'chkOnlyInstalled'):
            self.wheel_panel.chkOnlyInstalled.blockSignals(True)
            self.wheel_panel.chkOnlyInstalled.setChecked(only_inst_default)
            self.wheel_panel.chkOnlyInstalled.blockSignals(False)
        self.wheel_panel.setMinimumWidth(460)
        self.wheel_panel.winnerSelected.connect(self._onWheelWinnerToObs)
        self.wheel_panel.playRequested.connect(self._onPlayWheelWinner)
        self.wheel_panel.refreshRequested.connect(self.refreshWheelCandidates)
        self.wheel_panel.onlyInstalledToggled.connect(lambda _: self.refreshWheelCandidates())
        self.wheel_panel.skipRequested.connect(self._onSkipWheelGame)
        splitter.addWidget(self.wheel_panel)

        splitter.setSizes([380, 820])
        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)
        layout.addWidget(splitter, 1)
        return widget

    def _onWheelWinnerToObs(self, gameEntry: str):
        """Updates the OBS overlay (web + floating window) with the wheel winner
        WITHOUT changing the Presa Sorteada card."""
        if not gameEntry:
            return
        self.lastDrawnGame = gameEntry
        display_name = formatDisplayName(gameEntry)
        platform = detectPlatform(gameEntry)
        pix = None
        if hasattr(self, 'wheel_panel') and hasattr(self.wheel_panel, 'wheel'):
            pix = self.wheel_panel.wheel._covers.get(gameEntry)
        if pix is None:
            try:
                from PyQt6.QtGui import QImage
                from aesgard.gameutil import findGameIcon
                pn_path = getattr(self.config, 'playnitePath', '') if self.config else ''
                pil_img = findGameIcon(gameEntry, playnitePath=pn_path)
                if pil_img:
                    pil_img = pil_img.convert("RGBA")
                    raw = pil_img.tobytes("raw", "RGBA")
                    pix = QPixmap.fromImage(QImage(raw, pil_img.size[0], pil_img.size[1], QImage.Format.Format_RGBA8888).copy())
            except Exception as exc:
                logger.debug(f"Could not resolve OBS cover for wheel winner: {exc}")

        hltb_str = "--"
        try:
            from aesgard.hltb import get_cached_hltb
            info = get_cached_hltb(display_name)
            if info:
                hrs = info.get("main_story", 0.0) or info.get("main_extra", 0.0) or info.get("completionist", 0.0)
                if hrs > 0:
                    hltb_str = f"~{hrs:.1f}h"
        except Exception:
            pass

        if self.overlayWindow and self.overlayWindow.isVisible():
            self.overlayWindow.updateGame(display_name, pix, platform)
        try:
            from aesgard.web_overlay import update_overlay_game
            update_overlay_game(display_name, platform, hltb_str, cover_pixmap=pix, status="🎡 SORTEADO NA ROLETA")
            logger.info(f"[OBS] Updated overlay with wheel winner: '{display_name}' [{platform}] (hltb={hltb_str})")
        except Exception as exc:
            logger.debug(f"[OBS] Overlay update skipped: {exc}")

    def _onPlayWheelWinner(self, gameEntry: str):
        """Launches or installs the wheel's winner directly without altering HeroCardWidget."""
        if not gameEntry:
            return
        from aesgard.database import findGameInfo
        from aesgard.gameutil import executeGame, installGame
        info = findGameInfo(gameEntry)
        is_installed = (info[6] == 1) if (info and len(info) >= 7) else 1
        if is_installed:
            logger.info(f"Launching wheel winner directly: {gameEntry}")
            self.startGameplaySession(gameEntry)
            executeGame(gameEntry, getattr(self, 'steamOwnedGames', []))
        else:
            logger.info(f"Installing wheel winner directly: {gameEntry}")
            if installGame(gameEntry):
                self.startInstallMonitor(gameEntry)
                QMessageBox.information(
                    self,
                    "Instalação Acionada",
                    f"A instalação foi acionada:<br><br><b>{formatDisplayName(gameEntry)}</b><br><br>"
                    f"O app irá avisar automaticamente quando terminar."
                )
            else:
                QMessageBox.warning(
                    self,
                    "Instalação",
                    f"Não foi possível iniciar a instalação automaticamente para:<br><br><b>{formatDisplayName(gameEntry)}</b>"
                )
        self.refreshStats()
        self.refreshTable()

    def _onSkipWheelGame(self, gameEntry: str):
        if gameEntry:
            self._sessionSkippedGames.add(gameEntry)
        self.refreshWheelCandidates()

    def sampleWheelCandidates(self, pool=None, count=None, only_installed=None):
        source = pool if pool else self.content
        if not source:
            return []
        clean = [g[0] if isinstance(g, (tuple, list)) else g for g in source]
        skipped = getattr(self, '_sessionSkippedGames', set())
        if skipped:
            filtered = [g for g in clean if g not in skipped]
            if filtered:
                clean = filtered
        if only_installed is None and hasattr(self, 'wheel_panel') and hasattr(self.wheel_panel, 'chkOnlyInstalled'):
            only_installed = self.wheel_panel.chkOnlyInstalled.isChecked()
        if only_installed:
            try:
                from aesgard.database import getInstalledGamesSet
                inst_set = getInstalledGamesSet()
                inst_pool = [g for g in clean if g in inst_set]
                if inst_pool:
                    clean = inst_pool
            except Exception:
                pass
        if count is None:
            min_s = max(2, int(getattr(self.config, 'wheelMinSlices', 4)))
            max_s = max(min_s, int(getattr(self.config, 'wheelMaxSlices', 12)))
            count = random.randint(min_s, max_s)
        return random.sample(clean, min(count, len(clean)))

    def refreshWheelCandidates(self, pool=None):
        if hasattr(self, 'wheel_panel') and self.wheel_panel:
            self.wheel_panel.set_candidates(self.sampleWheelCandidates(pool))

    def onApplyLiveTheme(self, mode):
        """Updates the Presa Sorteada filter selection without triggering an automatic reroll."""
        if not hasattr(self, 'hero_card'):
            return
        logger.info(f"[HERO] Quick filter selected (no auto-reroll): mode='{mode}'")
        self.hero_card._pendingBacklogFilter = (mode == "backlog")
        combo = getattr(self.hero_card, 'comboRerollFilter', None)
        if not combo:
            return
        combo.blockSignals(True)
        try:
            if mode == "all":
                combo.setCurrentIndex(0)
            elif mode == "emulators":
                idx = combo.findText("Emuladores", Qt.MatchFlag.MatchContains)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            elif mode == "retro":
                idx = combo.findText("eXoDOS", Qt.MatchFlag.MatchContains)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            elif mode == "modern":
                idx = combo.findText("Playnite", Qt.MatchFlag.MatchContains)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            elif mode == "favorites":
                idx = combo.findText("Favoritos", Qt.MatchFlag.MatchContains)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
        finally:
            combo.blockSignals(False)

    # -------------------------------------------------------------
    # State Coordination & Delegate Methods
    # -------------------------------------------------------------
    def updateHeroDisplay(self, gameEntry):
        self.currentChoice = gameEntry
        self.lastDrawnGame = gameEntry
        if hasattr(self, 'hero_card'):
            self.hero_card.updateHeroDisplay(gameEntry)

    def refreshStats(self):
        stats = getDatabaseStats()
        total = stats.get("total_games", len(self.content))
        installed = stats.get("installed_count", 0)
        played = stats.get("total_played", 0)
        finished = stats.get("finished_count", 0)
        pct = stats.get("completion_rate", 0.0)
        deleted = stats.get("deleted_count", 0)

        for target_w, val in [
            (self.kpiTotal, f"{total:,}"),
            (self.kpiInstalled, f"{installed:,}"),
            (self.kpiPlayed, f"{played:,}"),
            (self.kpiFinished, f"{finished:,}"),
            (self.kpiBacklog, f"{pct}%")
        ]:
            if target_w:
                lbl = target_w.findChild(QLabel, "KpiValue")
                if lbl:
                    lbl.setText(val)
        if self.kpiTotal:
            self.kpiTotal.setToolTip(
                f"Total de jogos ativos: {total:,}\n"
                f"Removidos logicamente: {deleted:,}\n"
                f"Backlog acionável (instalados & 0x): {stats.get('actionable_backlog', 0):,}"
            )

    def refreshTable(self):
        if hasattr(self, 'database_browser'):
            self.database_browser.refreshTable()

    def refreshGotyTable(self):
        if hasattr(self, 'goty_view'):
            self.goty_view.refreshGotyTable()

    def refreshLiveHistoryTable(self):
        if hasattr(self, 'live_history_view'):
            self.live_history_view.refreshLiveHistoryTable()

    def onRerollGotd(self, initial=False):
        if hasattr(self, 'gotd_view'):
            self.gotd_view.onRerollGotd(initial=initial)

    def onRerollGoty(self, initial=False):
        if hasattr(self, 'goty_view'):
            self.goty_view.onRerollGoty(initial=initial)

    def onRerollChatChoice(self):
        if hasattr(self, 'chat_choice_view'):
            self.chat_choice_view.onRerollChatChoice()

    def startGameplaySession(self, gameEntry):
        if hasattr(self, 'session_bar'):
            self.session_bar.startGameplaySession(gameEntry)
        # Auto-enable gamepad-to-keyboard mapper for retro DOSBox / eXoDOS games
        raw = str(gameEntry or "").lower()
        if getattr(self.config, 'gamepadAutoEnable', True) and (raw.startswith("exodos:") or "dosbox" in raw):
            try:
                from aesgard.gamepad_mapper import get_gamepad_mapper, load_profile_for_game
                mapper = get_gamepad_mapper()
                per_game = load_profile_for_game(gameEntry)
                if per_game:
                    mapper.reload_profile(deadzone=getattr(self.config, 'gamepadDeadzone', 0.35))
                    mapper.button_map = dict(per_game)
                    logger.info(f"[GAMEPAD] Loaded per-game profile for '{formatDisplayName(gameEntry)}'.")
                if not mapper.is_running():
                    if not per_game:
                        mapper.reload_profile(deadzone=getattr(self.config, 'gamepadDeadzone', 0.35))
                    mapper.start()
                    if hasattr(self, 'btnGamepad'):
                        self.btnGamepad.setChecked(True)
                        self.btnGamepad.setStyleSheet("border: 1px solid #38bdf8; color: #38bdf8; background-color: #0c263e;")
                    logger.info("[GAMEPAD] Auto-enabled for retro DOSBox/eXoDOS game.")
            except Exception as exc:
                logger.debug(f"[GAMEPAD] Auto-enable skipped: {exc}")
        # Pause heavy background UI timers & show low-CPU 'Executing Game' overlay
        self.enterGameRunningMode(gameEntry)

    def enterGameRunningMode(self, gameEntry):
        """Pauses app animations/timers to free CPU/GPU while a game is running and shows a lightweight overlay."""
        state = {
            "wheel_bg": False,
            "wheel_spin": False,
            "obs_timer": False,
        }
        try:
            if hasattr(self, 'wheel_panel') and self.wheel_panel:
                if hasattr(self.wheel_panel, '_bg_timer') and self.wheel_panel._bg_timer.isActive():
                    state["wheel_bg"] = True
                    self.wheel_panel._bg_timer.stop()
                if hasattr(self.wheel_panel, '_music_player') and self.wheel_panel._music_player:
                    try:
                        self.wheel_panel._music_player.pause()
                    except Exception:
                        pass
                w = getattr(self.wheel_panel, 'wheel', None)
                if w and hasattr(w, '_timer') and w._timer.isActive():
                    state["wheel_spin"] = True
                    w._timer.stop()
        except Exception:
            pass
        try:
            if hasattr(self, 'hero_card') and self.hero_card:
                if hasattr(self.hero_card, 'cubeSpinner') and self.hero_card.cubeSpinner:
                    self.hero_card.cubeSpinner.stop()
        except Exception:
            pass
        try:
            if hasattr(self, '_curtainWolf') and self._curtainWolf:
                self._curtainWolf.stop()
            if hasattr(self, '_soonWolf') and self._soonWolf:
                self._soonWolf.stop()
            if hasattr(self, '_startingSoonTimer') and self._startingSoonTimer:
                self._startingSoonTimer.stop()
        except Exception:
            pass
        try:
            if hasattr(self, '_obsTimer') and self._obsTimer and self._obsTimer.isActive():
                state["obs_timer"] = True
                self._obsTimer.stop()
        except Exception:
            pass
        self._pausedTimersState = state

        display_name = formatDisplayName(gameEntry) if gameEntry else "Jogo"
        if getattr(self, '_playingOverlay', None) is None:
            ov = QFrame(self)
            ov.setObjectName("GameRunningOverlay")
            ov.setStyleSheet(
                "QFrame#GameRunningOverlay { background-color: #050a12; border: 2px solid #10b981; }"
            )
            ol = QVBoxLayout(ov)
            ol.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ol.setSpacing(14)

            lbl_icon = QLabel("🎮")
            lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_icon.setStyleSheet("font-size: 64px; border: none; background: transparent;")

            lbl_kicker = QLabel("EXECUTANDO JOGO")
            lbl_kicker.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_kicker.setStyleSheet("font-size: 16px; font-weight: bold; color: #34d399; letter-spacing: 3px; border: none; background: transparent;")

            self._lblPlayingGameName = QLabel(display_name)
            self._lblPlayingGameName.setWordWrap(True)
            self._lblPlayingGameName.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._lblPlayingGameName.setStyleSheet("font-size: 36px; font-weight: bold; color: #f0f9ff; border: none; background: transparent; padding: 0 32px;")

            lbl_hint = QLabel("Recursos e animações do app foram pausados para máximo desempenho durante o jogo.")
            lbl_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_hint.setStyleSheet("font-size: 13px; color: #94a3b8; border: none; background: transparent;")

            btn_return = QPushButton("▶ Retornar ao App")
            btn_return.setObjectName("BtnConfig")
            btn_return.setFixedWidth(250)
            btn_return.setFixedHeight(46)
            btn_return.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_return.clicked.connect(self.resumeFromGame)

            ol.addWidget(lbl_icon)
            ol.addWidget(lbl_kicker)
            ol.addWidget(self._lblPlayingGameName)
            ol.addWidget(lbl_hint)
            ol.addSpacing(14)
            ol.addWidget(btn_return, alignment=Qt.AlignmentFlag.AlignCenter)
            self._playingOverlay = ov
        else:
            self._lblPlayingGameName.setText(display_name)

        self._playingOverlay.setGeometry(0, 0, self.width(), self.height())
        self._playingOverlay.raise_()
        self._playingOverlay.show()
        logger.info(f"[PERF] Entered low-CPU game mode for '{display_name}' (paused={state}).")

    def resumeFromGame(self):
        """Hides the 'Executing Game' overlay and resumes all previously paused app timers."""
        if getattr(self, '_playingOverlay', None) is not None:
            self._playingOverlay.hide()
        state = getattr(self, '_pausedTimersState', {}) or {}
        try:
            if state.get("wheel_bg") and hasattr(self, 'wheel_panel') and self.wheel_panel:
                if not getattr(self.wheel_panel, '_bg_paused', False):
                    self.wheel_panel._bg_timer.start()
            if state.get("wheel_spin") and hasattr(self, 'wheel_panel') and self.wheel_panel:
                w = getattr(self.wheel_panel, 'wheel', None)
                if w and getattr(w, 'is_spinning', False):
                    w._timer.start()
        except Exception:
            pass
        try:
            if state.get("obs_timer") and hasattr(self, '_obsTimer') and self._obsTimer:
                self._obsTimer.start()
        except Exception:
            pass
        self._pausedTimersState = {}
        logger.info("[PERF] Resumed app animations and timers after returning from game.")

    def onStopGameplaySession(self):
        if hasattr(self, 'session_bar'):
            self.session_bar.onStopGameplaySession()
        self.resumeFromGame()

    def onToggleGamepad(self):
        try:
            from aesgard.gamepad_mapper import get_gamepad_mapper
            mapper = get_gamepad_mapper()
            if mapper.is_running():
                mapper.stop()
                self.btnGamepad.setChecked(False)
                self.btnGamepad.setStyleSheet("")
            else:
                mapper.reload_profile(deadzone=getattr(self.config, 'gamepadDeadzone', 0.35))
                mapper.start()
                self.btnGamepad.setChecked(True)
                self.btnGamepad.setStyleSheet("border: 1px solid #38bdf8; color: #38bdf8; background-color: #0c263e;")
        except Exception as exc:
            logger.warning(f"[GAMEPAD] Toggle error: {exc}")

    # -------------------------------------------------------------
    # Dialogs & Global Actions
    # -------------------------------------------------------------
    def onOpenConfigDialog(self):
        get_sound_manager().play("click")
        if is_obs_running():
            logger.warning("[PRIVACY] Blocked ConfigDialog because OBS Studio is running.")
            QMessageBox.warning(
                self,
                "🛡️ Proteção de Privacidade",
                "<b>O OBS Studio está em execução!</b><br><br>"
                "A janela de <b>Configurações</b> foi bloqueada para evitar vazamento de "
                "caminhos locais, nome de usuário, máquina ou dados pessoais durante a live.<br><br>"
                "Feche o OBS Studio para acessar as configurações."
            )
            return
        dlg = ConfigDialog(self, self.config)
        dlg.themeChanged.connect(self._on_theme_changed)
        dlg.exec()

    def _on_theme_changed(self, bg_path: str, opacity: float, theme_sounds: bool):
        self.setBackgroundPreset(bg_path, opacity)
        get_sound_manager().set_theme_mode(theme_sounds)

    def onOpenWebOverlay(self):
        get_sound_manager().play("click")
        self._openExternalUrlSafe("http://localhost:8089/overlay", "Overlay Web (OBS)")

    def _openExternalUrlSafe(self, url: str, label: str = "Navegador"):
        """Confirms before opening an external browser while OBS is running."""
        if is_obs_running():
            reply = QMessageBox.question(
                self,
                "🛡️ Abrir Navegador Durante a Live?",
                f"<b>O OBS Studio está em execução!</b><br><br>"
                f"Abrir <b>{label}</b> trará o navegador para frente e pode expor "
                f"abas pessoais, favoritos ou contas logadas.<br><br>"
                f"Deseja continuar mesmo assim?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        webbrowser.open(url)

    def _updateLiveSafeBadge(self):
        try:
            obs = is_obs_running()
            if hasattr(self, 'lblLiveSafe') and self.lblLiveSafe:
                self.lblLiveSafe.setVisible(obs)
                self.lblLiveSafe.setText("🔴 LIVE SAFE" if obs else "")
            if obs and not self._obsNotifiedDnd:
                self._obsNotifiedDnd = True
                logger.info(
                    "[PRIVACY] OBS/Streamlabs detectado — Modo LIVE SAFE ativo. "
                    "Dica: ative 'Não Perturbe' no Windows para bloquear notificações durante a live."
                )
        except Exception:
            pass

    def togglePrivacyCurtain(self):
        """Toggles a full-window 'Já Voltamos' privacy shield (F10 panic key) with 3D spinning wolf."""
        sm = get_sound_manager()
        if self._privacyCurtain is not None and self._privacyCurtain.isVisible():
            self._privacyCurtain.hide()
            if hasattr(self, '_curtainWolf') and self._curtainWolf:
                self._curtainWolf.stop()
            sm.set_mute(self._curtainPrevMuted)
            logger.info("[PRIVACY] Privacy curtain hidden (F10).")
            return

        if self._privacyCurtain is None:
            from aesgard.wheel_dialog import draw_3d_wolf
            from PyQt6.QtGui import QPainter
            import math as _math

            class _CurtainWolfWidget(QWidget):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self.setFixedSize(260, 260)
                    self._angle = 0.0
                    self._timer = QTimer(self)
                    self._timer.setInterval(33)  # ~30 FPS
                    self._timer.timeout.connect(self._tick)

                def start(self):
                    if not self._timer.isActive():
                        self._timer.start()

                def stop(self):
                    self._timer.stop()

                def _tick(self):
                    self._angle = (self._angle + 0.045) % (2.0 * _math.pi)
                    self.update()

                def paintEvent(self, event):
                    p = QPainter(self)
                    p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    draw_3d_wolf(p, self.width() / 2.0, self.height() / 2.0 + 10.0, 92.0, self._angle)
                    p.end()

            curtain = QFrame(self)
            curtain.setObjectName("PrivacyCurtain")
            curtain.setStyleSheet(
                "QFrame#PrivacyCurtain { background-color: #050a12; border: 2px solid #38bdf8; }"
            )
            cl = QVBoxLayout(curtain)
            cl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cl.setSpacing(14)

            self._curtainWolf = _CurtainWolfWidget(curtain)
            lbl_title = QLabel("JÁ VOLTAMOS")
            lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_title.setStyleSheet("font-size: 44px; font-weight: bold; color: #f0f9ff; letter-spacing: 4px; background: transparent; border: none;")
            lbl_sub = QLabel("CANINO GAMING  •  Pressione F10 ou clique para retomar")
            lbl_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_sub.setStyleSheet("font-size: 16px; color: #7dd3fc; background: transparent; border: none;")
            btn_resume = QPushButton("▶ Retomar Transmissão")
            btn_resume.setObjectName("BtnConfig")
            btn_resume.setFixedWidth(240)
            btn_resume.setFixedHeight(44)
            btn_resume.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_resume.clicked.connect(self.togglePrivacyCurtain)

            cl.addWidget(self._curtainWolf, alignment=Qt.AlignmentFlag.AlignCenter)
            cl.addWidget(lbl_title)
            cl.addWidget(lbl_sub)
            cl.addSpacing(12)
            cl.addWidget(btn_resume, alignment=Qt.AlignmentFlag.AlignCenter)
            self._privacyCurtain = curtain

        self._curtainPrevMuted = sm.is_muted()
        sm.set_mute(True)
        self._privacyCurtain.setGeometry(0, 0, self.width(), self.height())
        self._privacyCurtain.raise_()
        self._privacyCurtain.show()
        if hasattr(self, '_curtainWolf') and self._curtainWolf:
            self._curtainWolf.start()
        logger.info("[PRIVACY] Privacy curtain activated (F10) — screen covered & SFX muted.")

    def _openNightChallenge(self):
        from aesgard.live_features import NightChallengeDialog
        from aesgard.i18n import apply_dialog_theme
        dlg = NightChallengeDialog(self)
        apply_dialog_theme(dlg, self.config)
        dlg.exec()

    def _launchWheelPoll(self):
        from aesgard.live_features import launch_poll_from_candidates
        cands = getattr(self.wheel_panel, 'candidates', []) if hasattr(self, 'wheel_panel') else self.content
        opts = launch_poll_from_candidates(cands)
        if opts:
            names = "\n• ".join(o["title"] for o in opts)
            QMessageBox.information(
                self,
                "📊 Enquete Lançada",
                f"Enquete enviada para o overlay do OBS!\n\nOpções:\n• {names}\n\nURL: http://localhost:8089/overlay/poll"
            )
        else:
            QMessageBox.warning(self, "Enquete", "Nenhum jogo disponível para montar a enquete.")

    def _openMarathonQueue(self):
        from aesgard.live_features import MarathonQueueDialog
        from aesgard.i18n import apply_dialog_theme
        dlg = MarathonQueueDialog(self, self._marathonQueue, self)
        apply_dialog_theme(dlg, self.config)
        dlg.exec()

    def _openHuntDiary(self):
        from aesgard.live_features import HuntDiaryDialog
        from aesgard.i18n import apply_dialog_theme
        target = getattr(self, 'lastDrawnGame', None) or self.currentChoice
        if not target:
            QMessageBox.information(self, "Diário", "Nenhum jogo selecionado no momento.")
            return
        dlg = HuntDiaryDialog(target, self)
        apply_dialog_theme(dlg, self.config)
        dlg.exec()

    def _openPreLiveCheck(self):
        from aesgard.live_features import PreLiveCheckDialog
        from aesgard.i18n import apply_dialog_theme
        dlg = PreLiveCheckDialog(self.config, self)
        apply_dialog_theme(dlg, self.config)
        dlg.exec()

    def _reloadCurrentCover(self):
        from aesgard.live_features import reload_game_cover
        target = getattr(self, 'lastDrawnGame', None) or self.currentChoice
        if not target:
            return
        ok = reload_game_cover(target, self.config)
        if ok:
            if hasattr(self, 'hero_card') and target == self.currentChoice:
                self.hero_card.updateHeroDisplay(target)
            QMessageBox.information(self, "Recarregar Capa", f"Capa de '{formatDisplayName(target)}' atualizada com sucesso!")
        else:
            QMessageBox.warning(self, "Recarregar Capa", "Não foi possível recarregar a capa deste jogo.")

    def _openCurrentManual(self):
        from aesgard.live_features import find_exodos_manual
        target = getattr(self, 'lastDrawnGame', None) or self.currentChoice
        if not target:
            return
        manual_path = find_exodos_manual(target, self.config)
        if not manual_path:
            QMessageBox.information(self, "Manual", f"Nenhum manual encontrado para '{formatDisplayName(target)}'.")
            return
        try:
            os.startfile(manual_path)
            logger.info(f"[MANUAL] Opened manual for '{formatDisplayName(target)}'.")
        except Exception as exc:
            safe_err = redact_sensitive_text(str(exc), redact_paths=True)
            QMessageBox.warning(self, "Manual", f"Erro ao abrir o manual:\n{safe_err}")

    def toggleStartingSoon(self):
        """Toggles the 'INICIANDO EM BREVE' (F9) screen with rotating 3D wolf and countdown timer."""
        if self._startingSoonOverlay is not None and self._startingSoonOverlay.isVisible():
            self._startingSoonOverlay.hide()
            if self._startingSoonTimer:
                self._startingSoonTimer.stop()
            if hasattr(self, '_soonWolf') and self._soonWolf:
                self._soonWolf.stop()
            return

        if self._startingSoonOverlay is None:
            from aesgard.wheel_dialog import draw_3d_wolf
            from PyQt6.QtGui import QPainter
            import math as _math

            class _SoonWolfWidget(QWidget):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self.setFixedSize(260, 260)
                    self._angle = 0.0
                    self._timer = QTimer(self)
                    self._timer.setInterval(33)
                    self._timer.timeout.connect(self._tick)

                def start(self):
                    if not self._timer.isActive():
                        self._timer.start()

                def stop(self):
                    self._timer.stop()

                def _tick(self):
                    self._angle = (self._angle + 0.04) % (2.0 * _math.pi)
                    self.update()

                def paintEvent(self, event):
                    p = QPainter(self)
                    p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    draw_3d_wolf(p, self.width() / 2.0, self.height() / 2.0 + 10.0, 92.0, self._angle)
                    p.end()

            ov = QFrame(self)
            ov.setObjectName("StartingSoonOverlay")
            ov.setStyleSheet(
                "QFrame#StartingSoonOverlay { background-color: #050a12; border: 2px solid #0ea5e9; }"
            )
            ol = QVBoxLayout(ov)
            ol.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ol.setSpacing(12)

            self._soonWolf = _SoonWolfWidget(ov)
            lbl_t = QLabel("INICIANDO EM BREVE")
            lbl_t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_t.setStyleSheet("font-size: 40px; font-weight: bold; color: #f0f9ff; letter-spacing: 4px; border: none; background: transparent;")
            self._lblSoonCountdown = QLabel("05:00")
            self._lblSoonCountdown.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._lblSoonCountdown.setStyleSheet("font-size: 62px; font-weight: bold; color: #38bdf8; font-family: 'Consolas', monospace; border: none; background: transparent;")

            btnRow = QHBoxLayout()
            btnReset = QPushButton("↺ Reiniciar")
            btnReset.setObjectName("BtnSecondary")
            btnReset.clicked.connect(self._resetStartingSoon)
            btnStart = QPushButton("▶ Começar Live")
            btnStart.setObjectName("BtnConfig")
            btnStart.clicked.connect(self.toggleStartingSoon)
            btnRow.addWidget(btnReset)
            btnRow.addWidget(btnStart)

            ol.addWidget(self._soonWolf, alignment=Qt.AlignmentFlag.AlignCenter)
            ol.addWidget(lbl_t)
            ol.addWidget(self._lblSoonCountdown)
            ol.addLayout(btnRow)
            self._startingSoonOverlay = ov

            self._startingSoonTimer = QTimer(self)
            self._startingSoonTimer.setInterval(1000)
            self._startingSoonTimer.timeout.connect(self._tickStartingSoon)

        self._resetStartingSoon()
        self._startingSoonOverlay.setGeometry(0, 0, self.width(), self.height())
        self._startingSoonOverlay.raise_()
        self._startingSoonOverlay.show()
        self._soonWolf.start()
        self._startingSoonTimer.start()

    def _resetStartingSoon(self):
        self._startingSoonRemaining = int(getattr(self.config, 'startingSoonMinutes', 5)) * 60
        self._updateStartingSoonLabel()

    def _tickStartingSoon(self):
        if self._startingSoonRemaining > 0:
            self._startingSoonRemaining -= 1
        self._updateStartingSoonLabel()

    def _updateStartingSoonLabel(self):
        if hasattr(self, '_lblSoonCountdown') and self._lblSoonCountdown:
            mins, secs = divmod(max(0, self._startingSoonRemaining), 60)
            self._lblSoonCountdown.setText(f"{mins:02d}:{secs:02d}")

    def onOpenAnalytics(self):
        get_sound_manager().play("click")
        from aesgard.i18n import apply_dialog_theme
        dlg = AnalyticsDialog(self.content, self)
        apply_dialog_theme(dlg, self.config)
        dlg.exec()

    def onOpenAchievements(self):
        get_sound_manager().play("click")
        from aesgard.i18n import apply_dialog_theme
        dlg = AchievementsDialog(self)
        apply_dialog_theme(dlg, self.config)
        dlg.exec()

    def onToggleSound(self):
        sm = get_sound_manager()
        new_state = not sm.is_muted()
        sm.set_mute(new_state)
        self.btnSound.setText("🔇" if new_state else "🔊")
        if not new_state:
            sm.play("click")

    def onOpenObsOverlay(self):
        target = getattr(self, 'lastDrawnGame', None) or self.currentChoice
        cover_pixmap = None
        if hasattr(self, 'wheel_panel') and target in getattr(self.wheel_panel.wheel, '_covers', {}):
            cover_pixmap = self.wheel_panel.wheel._covers.get(target)
        if cover_pixmap is None and hasattr(self, 'hero_card'):
            lbl = getattr(self.hero_card, 'imageLabel', None)
            cover_pixmap = lbl.pixmap() if lbl else None
        platform = detectPlatform(target)
        if not self.overlayWindow or not self.overlayWindow.isVisible():
            self.overlayWindow = StreamerOverlayWindow(
                gameTitle=formatDisplayName(target),
                coverPixmap=cover_pixmap,
                platformText=platform
            )
            self.overlayWindow.show()
        else:
            self.overlayWindow.updateGame(formatDisplayName(target), cover_pixmap, platform)
            self.overlayWindow.activateWindow()

    def setBackgroundPreset(self, path: str, opacity: float = None):
        """Applies a background image preset and persists settings to choose_random_game.ini."""
        if opacity is not None:
            self.bgOpacity = opacity
        self.bgImagePath = path or ""
        if self.bgImagePath and os.path.exists(self.bgImagePath):
            self._bgPixmap = QPixmap(self.bgImagePath)
        else:
            self._bgPixmap = None

        if hasattr(self, 'centralContainer'):
            self.centralContainer.setBackground(self._bgPixmap, self.bgOpacity)

        if hasattr(self.config, 'save_theme_setting'):
            self.config.save_theme_setting(self.bgImagePath, self.bgOpacity)
        get_sound_manager().play("snow_crunch")

    def onPlayniteExportFinished(self, count: int = 0):
        """Called when Playnite export finishes to reload library and refresh dashboard UI."""
        logger.info(f"Playnite export finished ({count} games). Refreshing dashboard...")
        try:
            from aesgard.gameutil import scanAllSources
            from aesgard.database import importContentToDatabase
            new_items = scanAllSources(self.config)
            importContentToDatabase(new_items)
            clean_content = [item[0] if isinstance(item, (tuple, list)) else item for item in new_items]
            self.content = clean_content
            self.refreshStats()
            self.refreshTable()
            self.refreshGotyTable()
            logger.info(f"Dashboard refreshed successfully with {len(self.content)} games.")
        except Exception as e:
            logger.exception(f"Error refreshing dashboard after Playnite export: {e}")

    def onExportPlaynite(self):
        """Triggers the Playnite export flow via the unified config dialog."""
        self.onOpenConfigDialog()

    def onSyncSources(self):
        """Triggers full scan of sources and refreshes the dashboard."""
        try:
            from aesgard.gameutil import scanAllSources
            from aesgard.database import importContentToDatabase
            new_items = scanAllSources(self.config)
            importContentToDatabase(new_items)
            clean_content = [item[0] if isinstance(item, (tuple, list)) else item for item in new_items]
            self.content = clean_content
            self.refreshStats()
            self.refreshTable()
            self.refreshGotyTable()
        except Exception as e:
            logger.exception(f"Error in onSyncSources: {e}")

    def _onLogMessage(self, msg: str, levelno: int):
        safe_msg = redact_sensitive_text(msg, redact_paths=True)
        self._logBuffer.append((safe_msg, levelno))
        if len(self._logBuffer) > 500:
            self._logBuffer = self._logBuffer[-500:]
        if self._logDialog is not None:
            self._logDialog.append_line(safe_msg, levelno)

    def onToggleLogConsole(self):
        if self._logDialog is None:
            self._logDialog = LogConsoleDialog(self._logBuffer, parent=self)
            self._logDialog._base_log_qss = self._logDialog.styleSheet()
        mode = (getattr(self.config, "themeMode", "dark") or "dark").strip().lower()
        if mode == "light":
            from aesgard.i18n import transform_qss_to_pastel_light
            self._logDialog.setStyleSheet(transform_qss_to_pastel_light(self._logDialog._base_log_qss))
        else:
            self._logDialog.setStyleSheet(self._logDialog._base_log_qss)
        if self._logDialog.isVisible():
            self._logDialog.hide()
        else:
            self._logDialog.show()
            self._logDialog.raise_()
            self._logDialog.activateWindow()

    def onExitApp(self):
        """Gracefully closes resources and exits the application (blocked if OBS is running)."""
        if is_obs_running():
            from aesgard.i18n import t
            logger.warning("[PRIVACY] Blocked exit (onExitApp) because OBS/Streamlabs is running.")
            QMessageBox.warning(
                self,
                t("privacy.live_title"),
                t("privacy.obs_exit")
            )
            return
        self.close()

    def cleanupResources(self):
        """Stops all background timers, sockets, overlay window, and HTTP server cleanly."""
        if getattr(self, '_resourcesCleaned', False):
            return
        self._resourcesCleaned = True
        logger.info("Encerrando recursos do Canino Gaming...")

        # 1. Stop install monitor timer
        try:
            if hasattr(self, '_installMonitorTimer') and self._installMonitorTimer:
                self._installMonitorTimer.stop()
        except Exception:
            pass

        # 2. Stop wheel animation, idle LED & background timers
        try:
            if hasattr(self, 'wheel_panel') and self.wheel_panel:
                if hasattr(self.wheel_panel, 'stop_bg_animation'):
                    self.wheel_panel.stop_bg_animation()
                if hasattr(self.wheel_panel, 'wheel'):
                    self.wheel_panel.wheel.timer.stop()
                    if hasattr(self.wheel_panel.wheel, '_idle_timer'):
                        self.wheel_panel.wheel._idle_timer.stop()
        except Exception:
            pass

        # 3. Stop hero card timers (HLTB timeout / roulette)
        try:
            if hasattr(self, 'hero_card') and self.hero_card:
                if hasattr(self.hero_card, '_hltbTimeoutTimer') and self.hero_card._hltbTimeoutTimer:
                    self.hero_card._hltbTimeoutTimer.stop()
                if hasattr(self.hero_card, '_rouletteTimer') and self.hero_card._rouletteTimer:
                    self.hero_card._rouletteTimer.stop()
                if hasattr(self.hero_card, 'cubeSpinner') and self.hero_card.cubeSpinner:
                    self.hero_card.cubeSpinner.stop()
        except Exception:
            pass

        # 4. Stop active session stopwatch timer if running
        try:
            if hasattr(self, 'session_bar') and self.session_bar:
                if hasattr(self.session_bar, 'timer') and self.session_bar.timer:
                    self.session_bar.timer.stop()
                if hasattr(self.session_bar, 'sessionTimer') and self.session_bar.sessionTimer:
                    self.session_bar.sessionTimer.stop()
        except Exception:
            pass

        # 5. Disconnect Twitch chat bot if connected
        try:
            from aesgard.chat_bot import get_chat_bot
            bot = get_chat_bot()
            if bot and bot.is_connected():
                bot.stop_bot()
        except Exception:
            pass

        # 6. Close OBS floating overlay window
        try:
            if hasattr(self, 'overlayWindow') and self.overlayWindow:
                self.overlayWindow.close()
                self.overlayWindow = None
        except Exception:
            pass

        # 7. Shutdown OBS web overlay HTTP server
        try:
            stop_overlay_server()
        except Exception as e:
            logger.debug(f"Erro ao encerrar servidor web overlay: {e}")

        # 8. Detach real-time log handler cleanly
        try:
            if hasattr(self, '_qtLogHandler') and self._qtLogHandler:
                logging.getLogger().removeHandler(self._qtLogHandler)
            if hasattr(self, '_logDialog') and self._logDialog:
                self._logDialog.close()
        except Exception:
            pass

        # 9. Stop native gamepad mapper & release any held keys
        try:
            if hasattr(self, '_obsTimer') and self._obsTimer:
                self._obsTimer.stop()
            if hasattr(self, '_curtainWolf') and self._curtainWolf:
                self._curtainWolf.stop()
            if hasattr(self, '_soonWolf') and self._soonWolf:
                self._soonWolf.stop()
            if hasattr(self, '_startingSoonTimer') and self._startingSoonTimer:
                self._startingSoonTimer.stop()
        except Exception:
            pass
        try:
            from aesgard.gamepad_mapper import get_gamepad_mapper
            get_gamepad_mapper().stop()
        except Exception:
            pass

        logger.info("Recursos encerrados com sucesso.")

    def closeEvent(self, event):
        if is_obs_running():
            logger.warning("[PRIVACY] Blocked closeEvent because OBS/Streamlabs is running.")
            QMessageBox.warning(
                self,
                "🛡️ Proteção de Live",
                "<b>O OBS Studio está em execução!</b><br><br>"
                "O encerramento do app foi bloqueado para evitar fechar o overlay "
                "ou expor o desktop acidentalmente durante a transmissão.<br><br>"
                "Feche o OBS antes de encerrar o aplicativo."
            )
            event.ignore()
            return
        self.cleanupResources()
        super().closeEvent(event)
        app = QApplication.instance()
        if app:
            app.quit()

    def onCleanDatabase(self):
        """Refreshes stats and tables after database cleanup."""
        self.refreshStats()
        self.refreshTable()
        self.refreshGotyTable()


def showDashboard(choosedGame, steamOwnedGames, content, config):
    """Entry point to start the PyQt6 Gaming Dashboard."""
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)

    dashboard = GamingDashboard(content, choosedGame, steamOwnedGames, config)
    if getattr(config, 'uiStartFullscreen', True):
        dashboard.setWindowFlags(dashboard.windowFlags() | Qt.WindowType.FramelessWindowHint)
        dashboard.showFullScreen()
    else:
        dashboard.showMaximized()
    app.exec()
