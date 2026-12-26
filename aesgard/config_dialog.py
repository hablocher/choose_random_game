# -*- coding: utf-8 -*-
"""
Unified Settings & Configuration Window for Canino Gaming.
Provides full graphical configuration for:
- Caninos Brancos Theme (Book Editions, Wallpaper, Opacity, SFX)
- Streamer & Live Assistant (YouTube channels, Roulette, OBS Overlay)
- Game Sources & Integrations (Playnite, Steam, eXoDOS, DOSBox)
- Database & Library Maintenance (Sync sources, Clean DB, Backup saves)
"""
import os
import webbrowser
import logging
from PyQt6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QCheckBox, QSlider, QSpinBox, QComboBox, QFileDialog,
    QTabWidget, QFrame, QScrollArea, QMessageBox, QGroupBox
)
from PyQt6.QtCore import Qt, QSize, pyqtSignal, QThread, QTimer
from PyQt6.QtGui import QFont, QPixmap, QIcon, QColor

from aesgard.sound import get_sound_manager
from aesgard.backup import backup_game_saves

logger = logging.getLogger(__name__)

CONFIG_DIALOG_STYLESHEET = """
QDialog {
    background-color: #070d14;
    color: #e2ecf5;
    font-family: 'Segoe UI', -apple-system, Arial, sans-serif;
}

QTabWidget::pane {
    border: 1px solid #1c3247;
    background: #09111b;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background: #0d1724;
    color: #8da4b8;
    border: 1px solid #1c3247;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 10px 20px;
    font-size: 12px;
    font-weight: bold;
    margin-right: 4px;
}

QTabBar::tab:hover {
    background: #142234;
    color: #f0f6fc;
}

QTabBar::tab:selected {
    background: #09111b;
    color: #38bdf8;
    border-color: #38bdf8;
    border-bottom: 2px solid #09111b;
}

QScrollArea {
    background: #09111b;
    border: none;
}

QWidget#ScrollContent {
    background: #09111b;
}

QGroupBox {
    background-color: #0c1622;
    border: 1px solid #1e334a;
    border-radius: 8px;
    margin-top: 24px;
    padding: 20px 14px 14px 14px;
    font-size: 12px;
    font-weight: bold;
    color: #38bdf8;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 3px 10px;
    background-color: #0e1c2c;
    border: 1px solid #1e334a;
    border-radius: 4px;
    color: #7dd3fc;
}

QLabel {
    color: #cbd5e1;
    font-size: 12px;
}

QLabel.SectionHeader {
    color: #f0f6fc;
    font-size: 13px;
    font-weight: bold;
}

QLineEdit {
    background-color: #0c1420;
    border: 1px solid #1c2f44;
    border-radius: 6px;
    padding: 6px 10px;
    color: #ffffff;
    font-size: 12px;
    min-height: 32px;
}
QLineEdit:focus {
    border-color: #38bdf8;
}

QComboBox {
    background-color: #0c1420;
    border: 1px solid #1c2f44;
    border-radius: 6px;
    padding: 4px 10px;
    color: #ffffff;
    font-size: 12px;
    min-height: 32px;
}
QComboBox:hover {
    border-color: #38bdf8;
}

QSpinBox {
    background-color: #0c1420;
    border: 1px solid #1c2f44;
    border-radius: 6px;
    padding: 4px 8px;
    color: #ffffff;
    font-size: 12px;
    min-height: 32px;
}

QCheckBox {
    color: #e2ecf5;
    font-size: 12px;
    spacing: 8px;
    min-height: 24px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1px solid #1c3247;
    border-radius: 4px;
    background: #0c1420;
}
QCheckBox::indicator:checked {
    background-color: #0284c7;
    border-color: #38bdf8;
}

QSlider::groove:horizontal {
    border: 1px solid #1c3247;
    height: 6px;
    background: #0c1420;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #38bdf8);
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #ffffff;
    border: 1px solid #38bdf8;
    width: 14px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 7px;
}

/* ========================================================================= */
/* Buttons Hierarchy in Settings Window (High Visibility & Interactive)      */
/* ========================================================================= */

/* Primary Action Buttons (Playnite Export, Sync, Clean DB, Backup, Overlay) */
QPushButton.ActionBtn, QPushButton[class="ActionBtn"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:0.5 #0ea5e9, stop:1 #0284c7);
    color: #ffffff;
    font-size: 12px;
    font-weight: 800;
    border: 1.5px solid #38bdf8;
    border-radius: 7px;
    padding: 8px 18px;
    min-height: 36px;
    letter-spacing: 0.3px;
}
QPushButton.ActionBtn:hover, QPushButton[class="ActionBtn"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0ea5e9, stop:0.5 #38bdf8, stop:1 #0ea5e9);
    border: 1.5px solid #bae6fd;
    color: #ffffff;
}
QPushButton.ActionBtn:pressed, QPushButton[class="ActionBtn"]:pressed {
    background: #0369a1;
    border-color: #0284c7;
    padding-top: 10px;
    padding-left: 20px;
}
QPushButton.ActionBtn:disabled, QPushButton[class="ActionBtn"]:disabled {
    background: #142232;
    color: #627d98;
    border: 1.5px solid #1c3247;
}
QPushButton.ActionBtn[running="true"], QPushButton[class="ActionBtn"][running="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #d97706, stop:0.5 #f59e0b, stop:1 #d97706);
    color: #ffffff;
    border: 1.5px solid #fde68a;
    font-weight: 800;
}

/* Secondary Buttons (Browse, Test Sound, Cancel) */
QPushButton.SecondaryBtn, QPushButton[class="SecondaryBtn"] {
    background-color: #172639;
    border: 1.5px solid #2d4a6f;
    color: #f0f6fc;
    font-size: 12px;
    font-weight: 700;
    border-radius: 7px;
    padding: 7px 16px;
    min-height: 34px;
}
QPushButton.SecondaryBtn:hover, QPushButton[class="SecondaryBtn"]:hover {
    background-color: #243c5b;
    border-color: #38bdf8;
    color: #ffffff;
}
QPushButton.SecondaryBtn:pressed, QPushButton[class="SecondaryBtn"]:pressed {
    background-color: #0f1926;
    border-color: #0284c7;
    padding-top: 9px;
    padding-left: 18px;
}
QPushButton.SecondaryBtn:disabled, QPushButton[class="SecondaryBtn"]:disabled {
    background-color: #0e1622;
    border-color: #1b2c40;
    color: #486581;
}
QPushButton.SecondaryBtn[running="true"], QPushButton[class="SecondaryBtn"][running="true"] {
    background: #d97706;
    color: #ffffff;
    border-color: #fde68a;
}

/* Danger / Reset Button */
QPushButton.ResetBtn, QPushButton[class="ResetBtn"] {
    background-color: #212530;
    border: 1.5px solid #544329;
    color: #fbbf24;
    font-size: 12px;
    font-weight: 700;
    border-radius: 7px;
    padding: 7px 16px;
    min-height: 34px;
}
QPushButton.ResetBtn:hover, QPushButton[class="ResetBtn"]:hover {
    background-color: #332918;
    border-color: #f59e0b;
    color: #fef08a;
}
QPushButton.ResetBtn:pressed, QPushButton[class="ResetBtn"]:pressed {
    background-color: #161209;
    padding-top: 9px;
    padding-left: 18px;
}

/* Save Settings Button (Rich Emerald Green) */
QPushButton.SaveBtn, QPushButton[class="SaveBtn"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:0.5 #10b981, stop:1 #059669);
    color: #ffffff;
    font-size: 13px;
    font-weight: 800;
    border: 1.5px solid #34d399;
    border-radius: 8px;
    padding: 9px 28px;
    min-height: 38px;
    letter-spacing: 0.4px;
}
QPushButton.SaveBtn:hover, QPushButton[class="SaveBtn"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:0.5 #34d399, stop:1 #10b981);
    border-color: #a7f3d0;
    color: #ffffff;
}
QPushButton.SaveBtn:pressed, QPushButton[class="SaveBtn"]:pressed {
    background: #047857;
    border-color: #059669;
    padding-top: 11px;
    padding-left: 30px;
}
QPushButton.SaveBtn[running="true"], QPushButton[class="SaveBtn"][running="true"] {
    background: #047857;
    border-color: #6ee7b7;
}

QScrollBar:vertical {
    border: none;
    background: #09111b;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #1c3247;
    min-height: 24px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #38bdf8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
    background: none;
    border: none;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    border: none;
}
QScrollBar::corner {
    background: transparent;
}
"""


class ConfigActionWorker(QThread):
    """Worker thread to run asynchronous settings operations without freezing the UI."""
    finished = pyqtSignal(dict)

    def __init__(self, target_func, *args, **kwargs):
        super().__init__()
        self.target_func = target_func
        self.args = args
        self.kwargs = kwargs

    def run(self):
        try:
            res = self.target_func(*self.args, **self.kwargs)
            if not isinstance(res, dict):
                res = {"success": True, "result": res}
            self.finished.emit(res)
        except Exception as e:
            logger.exception("Error in ConfigActionWorker execution")
            self.finished.emit({"success": False, "error": str(e)})



class ConfigDialog(QDialog):
    """
    Dedicated unified configuration window for Canino Gaming.
    """
    themeChanged = pyqtSignal(str, float, bool)

    def __init__(self, parent=None, config=None):
        if not isinstance(parent, QWidget) and parent is not None:
            actual_config = parent
            actual_parent = config if isinstance(config, QWidget) else None
        else:
            actual_parent = parent
            actual_config = config

        super().__init__(actual_parent)
        self.dashboard = actual_parent
        self.config = actual_config
        self.setWindowTitle("⚙️ Configurações • Canino Gaming")
        self.resize(860, 680)
        self.setMinimumSize(800, 580)
        self.setStyleSheet(CONFIG_DIALOG_STYLESHEET)

        self.mainLayout = QVBoxLayout(self)
        self.mainLayout.setContentsMargins(18, 18, 18, 18)
        self.mainLayout.setSpacing(14)

        # Header Title
        headerBox = QHBoxLayout()
        iconLbl = QLabel("🐺")
        iconLbl.setFont(QFont("Segoe UI", 20))
        titleText = QVBoxLayout()
        titleText.setSpacing(2)
        hTitle = QLabel("CENTRAL DE CONFIGURAÇÕES")
        hTitle.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        hTitle.setStyleSheet("color: #f0f6fc; letter-spacing: 0.8px;")
        hSub = QLabel("Personalize o tema de Caninos Brancos, áudio selvagem, streamer e integrações.")
        hSub.setStyleSheet("color: #7dd3fc; font-size: 11px;")
        titleText.addWidget(hTitle)
        titleText.addWidget(hSub)
        headerBox.addWidget(iconLbl)
        headerBox.addLayout(titleText)
        headerBox.addStretch()
        self.mainLayout.addLayout(headerBox)

        # Tabs Widget
        self.tabs = QTabWidget()
        self.mainLayout.addWidget(self.tabs, 1)

        # Build each tab
        self.buildThemeTab()
        self.buildStreamerTab()
        self.buildSourcesTab()
        self.buildMaintenanceTab()

        # Bottom Buttons (Salvar, Cancelar, Padrões)
        bottomLayout = QHBoxLayout()
        bottomLayout.setSpacing(10)

        self.btnReset = QPushButton("🔄 Restaurar Padrões")
        self.btnReset.setProperty("class", "ResetBtn")
        self.btnReset.setMinimumHeight(38)
        self.btnReset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnReset.clicked.connect(self.onResetDefaults)
        bottomLayout.addWidget(self.btnReset)

        bottomLayout.addStretch()

        self.btnCancel = QPushButton("❌ Cancelar")
        self.btnCancel.setProperty("class", "SecondaryBtn")
        self.btnCancel.setMinimumHeight(38)
        self.btnCancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnCancel.clicked.connect(self.reject)
        bottomLayout.addWidget(self.btnCancel)

        self.btnSave = QPushButton("💾 Salvar Configurações")
        self.btnSave.setProperty("class", "SaveBtn")
        self.btnSave.setMinimumHeight(40)
        self.btnSave.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnSave.clicked.connect(self.onSaveSettings)
        bottomLayout.addWidget(self.btnSave)

        self.mainLayout.addLayout(bottomLayout)

        # Load values into UI
        self.loadCurrentSettings()

    def _wrapInScrollArea(self, widget: QWidget) -> QScrollArea:
        """Wraps a tab page inside a smooth scroll area so content is never squashed."""
        widget.setObjectName("ScrollContent")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setContentsMargins(0, 0, 0, 0)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.viewport().setStyleSheet("background: #09111b;")
        scroll.setStyleSheet("QScrollArea { background: #09111b; border: none; }")
        return scroll

    # -------------------------------------------------------------
    # Tab 1: 🐺 Tema e Fundo (Caninos Brancos)
    # -------------------------------------------------------------
    def buildThemeTab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Group 1: Plano de Fundo e Edições de Caninos Brancos
        grpBg = QGroupBox("🖼️ Plano de Fundo e Edições de Caninos Brancos")
        bgLayout = QVBoxLayout(grpBg)
        bgLayout.setSpacing(10)

        # Preset Buttons / Combo
        presetRow = QHBoxLayout()
        presetRow.addWidget(QLabel("Edição Rápida:"))
        self.comboBgPresets = QComboBox()
        self.comboBgPresets.addItems([
            "🐺 Edição L&PM Pocket (Capa Oficial)",
            "🌌 Aurora Boreal do Yukon (Edição Ártica)",
            "📜 Edição Clássica Macmillan 1906 (Trilha da Neve)",
            "⬛ Fundo Escuro Puro (Sem Imagem)",
            "📁 Personalizada (Arquivo do Computador)"
        ])
        self.comboBgPresets.currentIndexChanged.connect(self.onPresetChanged)
        presetRow.addWidget(self.comboBgPresets, 1)
        bgLayout.addLayout(presetRow)

        # Image Path input + browse button + preview
        pathRow = QHBoxLayout()
        pathRow.addWidget(QLabel("Caminho da Imagem:"))
        self.txtBgPath = QLineEdit()
        self.txtBgPath.setMinimumHeight(32)
        self.txtBgPath.textChanged.connect(self.updateImagePreview)
        pathRow.addWidget(self.txtBgPath, 1)

        self.btnBrowseBg = QPushButton("📁 Procurar...")
        self.btnBrowseBg.setProperty("class", "SecondaryBtn")
        self.btnBrowseBg.setFixedWidth(120)
        self.btnBrowseBg.setMinimumHeight(34)
        self.btnBrowseBg.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnBrowseBg.clicked.connect(self.onBrowseBackground)
        pathRow.addWidget(self.btnBrowseBg)
        bgLayout.addLayout(pathRow)

        # Opacity Slider with percentage label & thumbnail
        previewRow = QHBoxLayout()
        previewRow.setSpacing(14)

        # Preview Thumbnail
        self.lblPreviewThumb = QLabel()
        self.lblPreviewThumb.setFixedSize(110, 70)
        self.lblPreviewThumb.setStyleSheet("border: 1px solid #1c3247; border-radius: 6px; background: #070d14;")
        self.lblPreviewThumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        previewRow.addWidget(self.lblPreviewThumb)

        sliderBox = QVBoxLayout()
        sliderBox.setSpacing(4)
        sliderHeader = QHBoxLayout()
        sliderHeader.addWidget(QLabel("Opacidade do Fundo:"))
        self.lblOpacityVal = QLabel("22%")
        self.lblOpacityVal.setStyleSheet("color: #38bdf8; font-weight: bold;")
        sliderHeader.addWidget(self.lblOpacityVal)
        sliderHeader.addStretch()
        sliderBox.addLayout(sliderHeader)

        self.sliderOpacity = QSlider(Qt.Orientation.Horizontal)
        self.sliderOpacity.setRange(0, 60)
        self.sliderOpacity.setValue(22)
        self.sliderOpacity.valueChanged.connect(self.onOpacityChanged)
        sliderBox.addWidget(self.sliderOpacity)

        opHint = QLabel("Dica: 18% a 25% oferece o equilíbrio perfeito entre visibilidade da arte e leitura das cartas.")
        opHint.setStyleSheet("color: #64748b; font-size: 11px;")
        sliderBox.addWidget(opHint)
        previewRow.addLayout(sliderBox, 1)

        bgLayout.addLayout(previewRow)
        layout.addWidget(grpBg)

        # Group 2: Efeitos Sonoros Selvagens e Áudio
        grpSfx = QGroupBox("🔊 Efeitos Sonoros Selvagens e Áudio")
        sfxLayout = QVBoxLayout(grpSfx)
        sfxLayout.setSpacing(10)

        self.chkThemeSounds = QCheckBox("🐺 Ativar Sons Temáticos de Caninos Brancos (Uivos de Lobo, Nevasca, Passadas na Neve)")
        sfxLayout.addWidget(self.chkThemeSounds)

        volRow = QHBoxLayout()
        volRow.addWidget(QLabel("Volume dos Efeitos:"))
        self.sliderVolume = QSlider(Qt.Orientation.Horizontal)
        self.sliderVolume.setRange(0, 100)
        self.sliderVolume.setValue(75)
        self.sliderVolume.valueChanged.connect(self.onVolumeChanged)
        volRow.addWidget(self.sliderVolume, 1)

        self.lblVolumeVal = QLabel("75%")
        self.lblVolumeVal.setStyleSheet("color: #38bdf8; font-weight: bold;")
        volRow.addWidget(self.lblVolumeVal)

        self.btnTestSound = QPushButton("🔊 Testar Uivo")
        self.btnTestSound.setProperty("class", "SecondaryBtn")
        self.btnTestSound.setFixedWidth(135)
        self.btnTestSound.setMinimumHeight(34)
        self.btnTestSound.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnTestSound.clicked.connect(self.onTestSound)
        volRow.addWidget(self.btnTestSound)
        sfxLayout.addLayout(volRow)

        layout.addWidget(grpSfx)

        grpEffects = QGroupBox("✨ Efeitos de Revelação na Presa Sorteada (combináveis)")
        efLayout = QVBoxLayout(grpEffects)
        efLayout.setSpacing(6)
        self.chkEffShimmer = QCheckBox("✨ Shimmer Sweep + Moldura Aurora Boreal (padrão)")
        self.chkEffParticles = QCheckBox("❄️ Explosão de Flocos de Gelo e Ouro (padrão)")
        self.chkEffPulseRing = QCheckBox("🎯 Pop / Onda de Choque Luminosa (padrão)")
        self.chkEffPawTrail = QCheckBox("🐾 Trilha de Pegadas de Lobo (opcional)")
        for cb in (self.chkEffShimmer, self.chkEffParticles, self.chkEffPulseRing, self.chkEffPawTrail):
            efLayout.addWidget(cb)

        wolfDetailRow = QHBoxLayout()
        wolfDetailRow.addWidget(QLabel("🐺 Nível de detalhe do Lobo 3D:"))
        self.cmbWolfDetail = QComboBox()
        self.cmbWolfDetail.addItems([
            "1 — Baixo (Low-Poly clássico)",
            "2 — Médio (Detalhado • Padrão)",
            "3 — Alto (Ultra • mais polígonos)",
        ])
        self.cmbWolfDetail.setMinimumHeight(32)
        wolfDetailRow.addWidget(self.cmbWolfDetail, 1)
        efLayout.addLayout(wolfDetailRow)
        layout.addWidget(grpEffects)

        grpDisplay = QGroupBox("🖥️ Janela e Exibição")
        dispLayout = QVBoxLayout(grpDisplay)
        dispLayout.setSpacing(8)
        self.chkStartFullscreen = QCheckBox("Iniciar em tela cheia sem bordas (borderless fullscreen)")
        dispLayout.addWidget(self.chkStartFullscreen)

        langRow = QHBoxLayout()
        langRow.addWidget(QLabel("🌐 Idioma / Language:"))
        self.cmbLanguage = QComboBox()
        self._lang_options = [("pt-BR", "🇧🇷 Português (Brasil)"), ("en-US", "🇺🇸 English (US)")]
        for _, label in self._lang_options:
            self.cmbLanguage.addItem(label)
        self.cmbLanguage.setMinimumHeight(32)
        langRow.addWidget(self.cmbLanguage, 1)
        dispLayout.addLayout(langRow)

        tmRow = QHBoxLayout()
        tmRow.addWidget(QLabel("🌗 Tema visual:"))
        self.cmbThemeMode = QComboBox()
        self._theme_modes = [("dark", "🌙 Escuro (Arctic Dark)"), ("light", "☀️ Claro (Arctic Light)")]
        for _, label in self._theme_modes:
            self.cmbThemeMode.addItem(label)
        self.cmbThemeMode.setMinimumHeight(32)
        tmRow.addWidget(self.cmbThemeMode, 1)
        dispLayout.addLayout(tmRow)
        covRow = QHBoxLayout()
        covRow.addWidget(QLabel("Capa na Presa Sorteada — Largura:"))
        self.spinCoverWidth = QSpinBox()
        self.spinCoverWidth.setRange(80, 320)
        self.spinCoverWidth.setSuffix(" px")
        self.spinCoverWidth.setMinimumWidth(120)
        self.spinCoverWidth.setMinimumHeight(34)
        covRow.addWidget(self.spinCoverWidth)
        covRow.addWidget(QLabel("  Altura:"))
        self.spinCoverHeight = QSpinBox()
        self.spinCoverHeight.setRange(80, 320)
        self.spinCoverHeight.setSuffix(" px")
        self.spinCoverHeight.setMinimumWidth(120)
        self.spinCoverHeight.setMinimumHeight(34)
        covRow.addWidget(self.spinCoverHeight)
        covRow.addStretch()
        dispLayout.addLayout(covRow)
        layout.addWidget(grpDisplay)

        layout.addStretch()

        self.tabs.addTab(self._wrapInScrollArea(tab), "🐺 Tema e Fundo")

    # -------------------------------------------------------------
    # Tab 2: 📺 Streamer e Live Assistant
    # -------------------------------------------------------------
    def buildStreamerTab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # YouTube Channels Group
        grpYt = QGroupBox("📺 Canais do YouTube")
        ytLayout = QVBoxLayout(grpYt)
        ytLayout.setSpacing(8)

        rowMain = QHBoxLayout()
        rowMain.addWidget(QLabel("Canal Principal (URL):"))
        self.txtYtMain = QLineEdit()
        self.txtYtMain.setPlaceholderText("https://www.youtube.com/@CanalPrincipal")
        self.txtYtMain.setMinimumHeight(32)
        rowMain.addWidget(self.txtYtMain, 1)
        ytLayout.addLayout(rowMain)

        rowLive = QHBoxLayout()
        rowLive.addWidget(QLabel("Canal de Lives (URL):"))
        self.txtYtLive = QLineEdit()
        self.txtYtLive.setPlaceholderText("https://www.youtube.com/@CanalLives")
        self.txtYtLive.setMinimumHeight(32)
        rowLive.addWidget(self.txtYtLive, 1)
        ytLayout.addLayout(rowLive)

        layout.addWidget(grpYt)

        # Roulette & Animation Group
        grpRoulette = QGroupBox("🎲 Roleta do Sorteador e Sorteios ao Vivo")
        rLayout = QVBoxLayout(grpRoulette)
        rLayout.setSpacing(8)

        self.chkRouletteEnabled = QCheckBox("Ativar animação de Roleta ao sortear novos jogos")
        rLayout.addWidget(self.chkRouletteEnabled)

        durRow = QHBoxLayout()
        durRow.addWidget(QLabel("Duração da Roleta:"))
        self.spinRouletteDur = QSpinBox()
        self.spinRouletteDur.setRange(800, 8000)
        self.spinRouletteDur.setSingleStep(200)
        self.spinRouletteDur.setSuffix(" ms")
        self.spinRouletteDur.setMinimumHeight(32)
        durRow.addWidget(self.spinRouletteDur)
        durRow.addWidget(QLabel("(Ex: 2600 ms = 2.6 segundos)"))
        durRow.addStretch()
        rLayout.addLayout(durRow)

        musicRow = QHBoxLayout()
        musicRow.addWidget(QLabel("🎵 Música da Roleta:"))
        self.txtWheelMusic = QLineEdit()
        self.txtWheelMusic.setPlaceholderText("assets/sounds/roletrando.wav")
        self.txtWheelMusic.setMinimumHeight(32)
        musicRow.addWidget(self.txtWheelMusic, 1)
        btnBrowseMusic = QPushButton("📂 Procurar...")
        btnBrowseMusic.setProperty("class", "ActionBtn")
        btnBrowseMusic.setMinimumHeight(32)
        btnBrowseMusic.setCursor(Qt.CursorShape.PointingHandCursor)
        btnBrowseMusic.clicked.connect(self.onBrowseWheelMusic)
        musicRow.addWidget(btnBrowseMusic)
        rLayout.addLayout(musicRow)

        speedRow = QHBoxLayout()
        speedRow.addWidget(QLabel("⚡ Velocidade da Toaster Sorteada:"))
        self.spinWinnerSpeed = QSpinBox()
        self.spinWinnerSpeed.setRange(3, 25)
        self.spinWinnerSpeed.setValue(10)
        self.spinWinnerSpeed.setSuffix(" px/frame")
        self.spinWinnerSpeed.setMinimumWidth(160)
        self.spinWinnerSpeed.setMinimumHeight(34)
        speedRow.addWidget(self.spinWinnerSpeed)
        speedRow.addWidget(QLabel("(padrão: 10 px/frame)"))
        speedRow.addStretch()
        rLayout.addLayout(speedRow)

        ssRow = QHBoxLayout()
        ssRow.addWidget(QLabel("🌌 Protetor de tela (After Dark):"))
        self.cmbScreensaver = QComboBox()
        self._screensaver_modes = [
            ("flying_toasters", "🍞 Flying Toasters (padrão)"),
            ("starfield",       "✨ Starfield Warp (espaço 3D)"),
            ("fish_tank",       "🐟 Aquário (Fish Tank & bolhas)"),
            ("bouncing_logos",  "📀 Bouncing Covers (DVD / quicando)"),
            ("matrix_rain",     "🌧️ Digital Rain (chuva suave)"),
        ]
        for _, label in self._screensaver_modes:
            self.cmbScreensaver.addItem(label)
        self.cmbScreensaver.setMinimumHeight(32)
        ssRow.addWidget(self.cmbScreensaver, 1)
        rLayout.addLayout(ssRow)

        flyRow = QHBoxLayout()
        flyRow.addWidget(QLabel("🪁 Máx. Flying Toasters simultâneas:"))
        self.spinMaxFlyers = QSpinBox()
        self.spinMaxFlyers.setRange(2, 20)
        self.spinMaxFlyers.setValue(10)
        self.spinMaxFlyers.setMinimumWidth(115)
        self.spinMaxFlyers.setMinimumHeight(34)
        flyRow.addWidget(self.spinMaxFlyers)
        flyRow.addStretch()
        rLayout.addLayout(flyRow)

        self.chkWheelOnlyInstalledDefault = QCheckBox("Iniciar Roda das Presas com '✔ Só instalados' marcado")
        rLayout.addWidget(self.chkWheelOnlyInstalledDefault)

        hkRow = QHBoxLayout()
        hkRow.addWidget(QLabel("⌨️ Atalhos (F9 / F10 / F11 / Giro):"))
        self.txtHkSoon = QLineEdit()
        self.txtHkSoon.setFixedWidth(68)
        self.txtHkCurtain = QLineEdit()
        self.txtHkCurtain.setFixedWidth(68)
        self.txtHkFull = QLineEdit()
        self.txtHkFull.setFixedWidth(68)
        self.txtHkSpin = QLineEdit()
        self.txtHkSpin.setFixedWidth(84)
        hkRow.addWidget(self.txtHkSoon)
        hkRow.addWidget(self.txtHkCurtain)
        hkRow.addWidget(self.txtHkFull)
        hkRow.addWidget(self.txtHkSpin)
        hkRow.addStretch()
        rLayout.addLayout(hkRow)

        soonRow = QHBoxLayout()
        soonRow.addWidget(QLabel("🐺 Iniciando em Breve (minutos):"))
        self.spinSoonMinutes = QSpinBox()
        self.spinSoonMinutes.setRange(1, 60)
        self.spinSoonMinutes.setMinimumWidth(115)
        self.spinSoonMinutes.setMinimumHeight(34)
        soonRow.addWidget(self.spinSoonMinutes)
        soonRow.addStretch()
        rLayout.addLayout(soonRow)

        layout.addWidget(grpRoulette)

        # Web Overlay for OBS Studio
        grpObs = QGroupBox("📡 Overlay HTML5 para OBS Studio")
        obsLayout = QVBoxLayout(grpObs)
        obsLayout.setSpacing(10)

        obsInfo = QLabel("O Canino Gaming roda um servidor local transparente em <b>http://localhost:8089/overlay</b> para capturar no OBS como Navegador.")
        obsInfo.setWordWrap(True)
        obsLayout.addWidget(obsInfo)

        chromaRow = QHBoxLayout()
        chromaRow.addWidget(QLabel("Chroma Key Padrão:"))
        self.comboChroma = QComboBox()
        self.comboChroma.addItems(["dark (Transparência Escura)", "green (Verde #00FF00)", "magenta (Magenta #FF00FF)", "transparent (Transparente)"])
        self.comboChroma.setMinimumHeight(32)
        chromaRow.addWidget(self.comboChroma, 1)

        self.btnOpenOverlay = QPushButton("🌐 Abrir Overlay no Navegador")
        self.btnOpenOverlay.setProperty("class", "ActionBtn")
        self.btnOpenOverlay.setMinimumHeight(38)
        self.btnOpenOverlay.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnOpenOverlay.clicked.connect(self.onOpenOverlayBrowser)
        chromaRow.addWidget(self.btnOpenOverlay)
        obsLayout.addLayout(chromaRow)

        layout.addWidget(grpObs)
        layout.addStretch()

        self.tabs.addTab(self._wrapInScrollArea(tab), "📺 Streamer e Live")

    # -------------------------------------------------------------
    # Tab 3: 🎮 Fontes de Jogos e Integrações
    # -------------------------------------------------------------
    def buildSourcesTab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Playnite Group
        grpPlaynite = QGroupBox("⚡ Integração Playnite (Steam, GOG, Epic, Emuladores)")
        pnLayout = QVBoxLayout(grpPlaynite)
        pnLayout.setSpacing(10)

        self.chkPlayniteEnabled = QCheckBox("Ativar integração com biblioteca do Playnite")
        pnLayout.addWidget(self.chkPlayniteEnabled)

        pnRow = QHBoxLayout()
        pnRow.addWidget(QLabel("Pasta do Playnite:"))
        self.txtPlaynitePath = QLineEdit()
        self.txtPlaynitePath.setMinimumHeight(32)
        pnRow.addWidget(self.txtPlaynitePath, 1)
        self.btnBrowsePlaynite = QPushButton("📁 Procurar...")
        self.btnBrowsePlaynite.setProperty("class", "SecondaryBtn")
        self.btnBrowsePlaynite.setFixedWidth(120)
        self.btnBrowsePlaynite.setMinimumHeight(34)
        self.btnBrowsePlaynite.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnBrowsePlaynite.clicked.connect(self.onBrowsePlaynite)
        pnRow.addWidget(self.btnBrowsePlaynite)
        pnLayout.addLayout(pnRow)

        self.chkPlayniteOnlyInstalled = QCheckBox("Importar apenas jogos atualmente marcados como instalados no Playnite")
        pnLayout.addWidget(self.chkPlayniteOnlyInstalled)

        btnExportRow = QHBoxLayout()
        self.btnRunExport = QPushButton("⚡ Re-exportar Biblioteca do Playnite Agora")
        self.btnRunExport.setProperty("class", "ActionBtn")
        self.btnRunExport.setMinimumHeight(38)
        self.btnRunExport.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnRunExport.clicked.connect(self.onExportPlayniteTriggered)
        btnExportRow.addWidget(self.btnRunExport)
        btnExportRow.addStretch()
        pnLayout.addLayout(btnExportRow)

        self.lblExportStatus = QLabel("")
        self.lblExportStatus.setWordWrap(True)
        self.lblExportStatus.setStyleSheet("font-size: 11px; font-weight: 600; padding: 2px 0;")
        pnLayout.addWidget(self.lblExportStatus)

        layout.addWidget(grpPlaynite)

        # Steam Group
        grpSteam = QGroupBox("💨 Integração Steam")
        steamLayout = QVBoxLayout(grpSteam)
        steamLayout.setSpacing(10)

        self.chkSteamEnabled = QCheckBox("Ativar integração direta com Steam")
        steamLayout.addWidget(self.chkSteamEnabled)

        steamRow = QHBoxLayout()
        steamRow.addWidget(QLabel("Pasta do Steam:"))
        self.txtSteamPath = QLineEdit()
        self.txtSteamPath.setMinimumHeight(32)
        steamRow.addWidget(self.txtSteamPath, 1)
        self.btnBrowseSteam = QPushButton("📁 Procurar...")
        self.btnBrowseSteam.setProperty("class", "SecondaryBtn")
        self.btnBrowseSteam.setFixedWidth(120)
        self.btnBrowseSteam.setMinimumHeight(34)
        self.btnBrowseSteam.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnBrowseSteam.clicked.connect(self.onBrowseSteam)
        steamRow.addWidget(self.btnBrowseSteam)
        steamLayout.addLayout(steamRow)

        layout.addWidget(grpSteam)

        # Retro / eXoDOS Group
        grpRetro = QGroupBox("📜 eXoDOS e Clássicos MS-DOS")
        retroLayout = QVBoxLayout(grpRetro)
        retroLayout.setSpacing(10)

        exoRow = QHBoxLayout()
        exoRow.addWidget(QLabel("Pasta do eXoDOS:"))
        self.txtExodosPath = QLineEdit()
        self.txtExodosPath.setMinimumHeight(32)
        exoRow.addWidget(self.txtExodosPath, 1)
        self.btnBrowseExodos = QPushButton("📁 Procurar...")
        self.btnBrowseExodos.setProperty("class", "SecondaryBtn")
        self.btnBrowseExodos.setFixedWidth(120)
        self.btnBrowseExodos.setMinimumHeight(34)
        self.btnBrowseExodos.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnBrowseExodos.clicked.connect(self.onBrowseExodos)
        exoRow.addWidget(self.btnBrowseExodos)
        retroLayout.addLayout(exoRow)

        self.chkExodosOnlyInstalled = QCheckBox("Carregar apenas jogos instalados do eXoDOS")
        retroLayout.addWidget(self.chkExodosOnlyInstalled)

        exoMetaRow = QHBoxLayout()
        exoMetaRow.addWidget(QLabel("Pasta de metadados:"))
        self.txtExodosMetaFolder = QLineEdit()
        self.txtExodosMetaFolder.setPlaceholderText("!dos")
        self.txtExodosMetaFolder.setMinimumWidth(140)
        self.txtExodosMetaFolder.setMinimumHeight(32)
        exoMetaRow.addWidget(self.txtExodosMetaFolder)
        exoMetaRow.addStretch()
        retroLayout.addLayout(exoMetaRow)

        self.chkLaunchboxCovers = QCheckBox("Usar capas do LaunchBox / eXoDOS (Images\\MS-DOS + LaunchBox.Metadata.db)")
        retroLayout.addWidget(self.chkLaunchboxCovers)

        lbRow = QHBoxLayout()
        lbRow.addWidget(QLabel("Pasta raiz LaunchBox (opcional):"))
        self.txtLaunchboxRoot = QLineEdit()
        self.txtLaunchboxRoot.setPlaceholderText("Auto-detectado a partir da pasta do eXoDOS")
        self.txtLaunchboxRoot.setMinimumHeight(32)
        lbRow.addWidget(self.txtLaunchboxRoot, 1)
        self.btnBrowseLaunchbox = QPushButton("📁 Procurar...")
        self.btnBrowseLaunchbox.setProperty("class", "SecondaryBtn")
        self.btnBrowseLaunchbox.setFixedWidth(120)
        self.btnBrowseLaunchbox.setMinimumHeight(34)
        self.btnBrowseLaunchbox.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnBrowseLaunchbox.clicked.connect(self.onBrowseLaunchbox)
        lbRow.addWidget(self.btnBrowseLaunchbox)
        retroLayout.addLayout(lbRow)

        layout.addWidget(grpRetro)

        grpDesktop = QGroupBox("🔗 Atalhos & Desktop")
        dkLayout = QVBoxLayout(grpDesktop)
        self.chkIncludeDesktop = QCheckBox("Incluir atalhos (.lnk / .url) da Área de Trabalho na varredura")
        dkLayout.addWidget(self.chkIncludeDesktop)
        layout.addWidget(grpDesktop)

        grpGamepad = QGroupBox("🎮 Controle (Joystick → Teclado para DOSBox / eXoDOS)")
        gpLayout = QVBoxLayout(grpGamepad)
        gpLayout.setSpacing(8)
        self.chkGamepadAuto = QCheckBox("Auto-ativar mapeador ao iniciar jogos eXoDOS / DOSBox")
        gpLayout.addWidget(self.chkGamepadAuto)
        dzRow = QHBoxLayout()
        dzRow.addWidget(QLabel("Deadzone do Analógico:"))
        from PyQt6.QtWidgets import QDoubleSpinBox
        self.spinGamepadDeadzone = QDoubleSpinBox()
        self.spinGamepadDeadzone.setRange(0.10, 0.80)
        self.spinGamepadDeadzone.setSingleStep(0.05)
        self.spinGamepadDeadzone.setValue(0.35)
        self.spinGamepadDeadzone.setMinimumWidth(120)
        self.spinGamepadDeadzone.setMinimumHeight(34)
        dzRow.addWidget(self.spinGamepadDeadzone)
        btnRemap = QPushButton("⚙️ Configurar Botões")
        btnRemap.setProperty("class", "SecondaryBtn")
        btnRemap.setMinimumHeight(34)
        btnRemap.setCursor(Qt.CursorShape.PointingHandCursor)
        btnRemap.clicked.connect(self.onOpenGamepadRemapper)
        dzRow.addWidget(btnRemap)
        dzRow.addStretch()
        gpLayout.addLayout(dzRow)
        layout.addWidget(grpGamepad)

        layout.addStretch()

        self.tabs.addTab(self._wrapInScrollArea(tab), "🎮 Fontes e Integrações")

    # -------------------------------------------------------------
    # Tab 4: 🛠️ Manutenção do Banco
    # -------------------------------------------------------------
    def buildMaintenanceTab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # General Library Options
        grpGeneral = QGroupBox("🎲 Parâmetros de Sorteio e Capas")
        genLayout = QVBoxLayout(grpGeneral)
        genLayout.setSpacing(10)

        sampleRow = QHBoxLayout()
        sampleRow.addWidget(QLabel("Tamanho da Amostra Randômica (Sample Size):"))
        self.spinSampleSize = QSpinBox()
        self.spinSampleSize.setRange(5, 200)
        self.spinSampleSize.setValue(25)
        self.spinSampleSize.setMinimumWidth(115)
        self.spinSampleSize.setMinimumHeight(34)
        sampleRow.addWidget(self.spinSampleSize)
        lblSampleDesc = QLabel("jogos por sorteio (variedade estocástica)")
        lblSampleDesc.setStyleSheet("color: #8da4b8;")
        sampleRow.addWidget(lblSampleDesc)
        sampleRow.addStretch()
        genLayout.addLayout(sampleRow)

        slicesRow = QHBoxLayout()
        slicesRow.addWidget(QLabel("Fatias da Roleta — Mínimo:"))
        self.spinWheelMinSlices = QSpinBox()
        self.spinWheelMinSlices.setRange(2, 24)
        self.spinWheelMinSlices.setValue(4)
        self.spinWheelMinSlices.setMinimumWidth(115)
        self.spinWheelMinSlices.setMinimumHeight(34)
        slicesRow.addWidget(self.spinWheelMinSlices)

        slicesRow.addWidget(QLabel("  Máximo:"))
        self.spinWheelMaxSlices = QSpinBox()
        self.spinWheelMaxSlices.setRange(2, 36)
        self.spinWheelMaxSlices.setValue(12)
        self.spinWheelMaxSlices.setMinimumWidth(115)
        self.spinWheelMaxSlices.setMinimumHeight(34)
        slicesRow.addWidget(self.spinWheelMaxSlices)

        # Keep min <= max automatically
        self.spinWheelMinSlices.valueChanged.connect(
            lambda v: self.spinWheelMaxSlices.setValue(v) if v > self.spinWheelMaxSlices.value() else None
        )
        self.spinWheelMaxSlices.valueChanged.connect(
            lambda v: self.spinWheelMinSlices.setValue(v) if v < self.spinWheelMinSlices.value() else None
        )
        slicesRow.addStretch()
        genLayout.addLayout(slicesRow)

        self.chkFetchCovers = QCheckBox("Buscar capas online automaticamente (Steam / IGDB) quando indisponíveis localmente")
        genLayout.addWidget(self.chkFetchCovers)

        self.chkOnlyFavorites = QCheckBox("Sortear apenas jogos marcados como Favoritos")
        genLayout.addWidget(self.chkOnlyFavorites)

        advRow = QHBoxLayout()
        advRow.addWidget(QLabel("Itens por página (Biblioteca):"))
        self.spinTableLimit = QSpinBox()
        self.spinTableLimit.setRange(50, 5000)
        self.spinTableLimit.setSingleStep(50)
        self.spinTableLimit.setValue(400)
        self.spinTableLimit.setMinimumWidth(120)
        self.spinTableLimit.setMinimumHeight(34)
        advRow.addWidget(self.spinTableLimit)

        advRow.addWidget(QLabel("  Distância Levenshtein:"))
        self.spinLevenshtein = QSpinBox()
        self.spinLevenshtein.setRange(0, 5)
        self.spinLevenshtein.setValue(2)
        self.spinLevenshtein.setMinimumWidth(105)
        self.spinLevenshtein.setMinimumHeight(34)
        advRow.addWidget(self.spinLevenshtein)
        advRow.addStretch()
        genLayout.addLayout(advRow)

        jwRow = QHBoxLayout()
        from PyQt6.QtWidgets import QDoubleSpinBox
        jwRow.addWidget(QLabel("Limiar Jaro-Winkler (match de EXE):"))
        self.spinJaroWinkler = QDoubleSpinBox()
        self.spinJaroWinkler.setRange(0.50, 1.00)
        self.spinJaroWinkler.setSingleStep(0.05)
        self.spinJaroWinkler.setValue(0.85)
        self.spinJaroWinkler.setMinimumWidth(120)
        self.spinJaroWinkler.setMinimumHeight(34)
        jwRow.addWidget(self.spinJaroWinkler)
        jwRow.addStretch()
        genLayout.addLayout(jwRow)

        focusRow = QHBoxLayout()
        focusRow.addWidget(QLabel("Trazer janela do jogo para frente (timeout):"))
        self.spinFocusTimeout = QSpinBox()
        self.spinFocusTimeout.setRange(0, 120)
        self.spinFocusTimeout.setSingleStep(5)
        self.spinFocusTimeout.setValue(20)
        self.spinFocusTimeout.setSuffix(" s")
        self.spinFocusTimeout.setMinimumWidth(125)
        self.spinFocusTimeout.setMinimumHeight(34)
        self.spinFocusTimeout.setToolTip("Tempo máximo verificando se o jogo abriu para trazê-lo para frente suavemente (0 = desativado)")
        focusRow.addWidget(self.spinFocusTimeout)
        focusRow.addWidget(QLabel("(0 = desativado)"))
        focusRow.addStretch()
        genLayout.addLayout(focusRow)

        layout.addWidget(grpGeneral)

        # Maintenance Actions
        grpActions = QGroupBox("🛠️ Operações de Banco de Dados")
        actLayout = QVBoxLayout(grpActions)
        actLayout.setSpacing(12)

        syncRow = QHBoxLayout()
        self.btnDoSync = QPushButton("🔄 Sincronizar Fontes")
        self.btnDoSync.setProperty("class", "ActionBtn")
        self.btnDoSync.setFixedWidth(240)
        self.btnDoSync.setMinimumHeight(38)
        self.btnDoSync.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnDoSync.clicked.connect(self.onTriggerSyncSources)
        syncRow.addWidget(self.btnDoSync)
        syncLbl = QLabel("Re-escaneia Playnite, atalhos do desktop e pastas locais para cadastrar novos jogos.")
        syncLbl.setWordWrap(True)
        syncRow.addWidget(syncLbl, 1)
        actLayout.addLayout(syncRow)

        cleanRow = QHBoxLayout()
        self.btnDoClean = QPushButton("🧹 Limpar Banco de Dados")
        self.btnDoClean.setProperty("class", "ActionBtn")
        self.btnDoClean.setFixedWidth(240)
        self.btnDoClean.setMinimumHeight(38)
        self.btnDoClean.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnDoClean.clicked.connect(self.onTriggerCleanDb)
        cleanRow.addWidget(self.btnDoClean)
        cleanLbl = QLabel("Verifica jogos não mais instalados e os atualiza sem apagar histórico ou favoritos.")
        cleanLbl.setWordWrap(True)
        cleanRow.addWidget(cleanLbl, 1)
        actLayout.addLayout(cleanRow)

        rebuildRow = QHBoxLayout()
        self.btnDoRebuild = QPushButton("🏗️ Reconstruir Banco (Preview)")
        self.btnDoRebuild.setProperty("class", "ActionBtn")
        self.btnDoRebuild.setFixedWidth(240)
        self.btnDoRebuild.setMinimumHeight(38)
        self.btnDoRebuild.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnDoRebuild.clicked.connect(self.onTriggerRebuildDb)
        rebuildRow.addWidget(self.btnDoRebuild)
        rebuildLbl = QLabel(
            "Reimporta TODAS as fontes com backup automático, preview antes de aplicar, "
            "remoção lógica (sem perder histórico) e compactação (VACUUM)."
        )
        rebuildLbl.setWordWrap(True)
        rebuildRow.addWidget(rebuildLbl, 1)
        actLayout.addLayout(rebuildRow)

        backupRow = QHBoxLayout()
        self.btnDoBackup = QPushButton("💾 Fazer Backup de Saves e Banco")
        self.btnDoBackup.setProperty("class", "ActionBtn")
        self.btnDoBackup.setFixedWidth(240)
        self.btnDoBackup.setMinimumHeight(38)
        self.btnDoBackup.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnDoBackup.clicked.connect(self.onTriggerBackup)
        backupRow.addWidget(self.btnDoBackup)
        backupLbl = QLabel("Cria um backup compactado de segurança com o banco de dados e arquivos locais.")
        backupLbl.setWordWrap(True)
        backupRow.addWidget(backupLbl, 1)
        actLayout.addLayout(backupRow)

        mergeRow = QHBoxLayout()
        self.btnMergeLinks = QPushButton("🔗 Mesclar Atalhos Legados")
        self.btnMergeLinks.setProperty("class", "ActionBtn")
        self.btnMergeLinks.setFixedWidth(240)
        self.btnMergeLinks.setMinimumHeight(38)
        self.btnMergeLinks.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnMergeLinks.clicked.connect(self.onTriggerMergeShortcuts)
        mergeRow.addWidget(self.btnMergeLinks)
        mergeLbl = QLabel("Une entradas antigas 'link::' sem .lnk/.url às atuais, preservando histórico e marcando a antiga como removida logicamente.")
        mergeLbl.setWordWrap(True)
        mergeRow.addWidget(mergeLbl, 1)
        actLayout.addLayout(mergeRow)

        restoreRow = QHBoxLayout()
        self.btnRestoreBackup = QPushButton("⏪ Restaurar Backup")
        self.btnRestoreBackup.setProperty("class", "ActionBtn")
        self.btnRestoreBackup.setFixedWidth(240)
        self.btnRestoreBackup.setMinimumHeight(38)
        self.btnRestoreBackup.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnRestoreBackup.clicked.connect(self.onTriggerRestoreBackup)
        restoreRow.addWidget(self.btnRestoreBackup)
        restoreLbl = QLabel("Restaura um backup anterior do Games.db salvo em saves_backup/ (cria cópia de segurança do banco atual antes).")
        restoreLbl.setWordWrap(True)
        restoreRow.addWidget(restoreLbl, 1)
        actLayout.addLayout(restoreRow)

        self.lblMaintenanceStatus = QLabel("")
        self.lblMaintenanceStatus.setWordWrap(True)
        self.lblMaintenanceStatus.setStyleSheet("font-size: 11px; font-weight: 600; padding: 2px 0;")
        actLayout.addWidget(self.lblMaintenanceStatus)

        layout.addWidget(grpActions)
        layout.addStretch()

        self.tabs.addTab(self._wrapInScrollArea(tab), "🛠️ Manutenção do Banco")

    # -------------------------------------------------------------
    # Logic: Load & Save
    # -------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        try:
            from aesgard.privacy import exclude_window_from_capture
            exclude_window_from_capture(self)
        except Exception:
            pass
        try:
            from aesgard.i18n import get_language, translate_widget_tree, transform_qss_to_pastel_light, apply_pastel_theme_to_tree
            translate_widget_tree(self, get_language())
            if not hasattr(self, "_base_cfg_qss"):
                self._base_cfg_qss = self.styleSheet()
            mode = (getattr(self.config, 'themeMode', 'dark') or 'dark').strip().lower()
            if mode == 'light':
                self.setStyleSheet(transform_qss_to_pastel_light(self._base_cfg_qss))
                apply_pastel_theme_to_tree(self, 'light')
            else:
                self.setStyleSheet(self._base_cfg_qss)
                apply_pastel_theme_to_tree(self, 'dark')
        except Exception:
            pass

    def exec(self):
        from aesgard.privacy import is_obs_running
        if is_obs_running():
            QMessageBox.warning(
                self.parent(),
                "🛡️ Proteção de Privacidade",
                "<b>O OBS Studio está em execução!</b><br><br>"
                "Feche o OBS antes de abrir as Configurações para evitar exposição de dados pessoais."
            )
            return QDialog.DialogCode.Rejected
        return super().exec()

    def loadCurrentSettings(self):
        cfg = self.config
        if not cfg:
            return

        # 1. Theme
        bg_path = getattr(cfg, 'themeBackgroundImage', 'assets/backgrounds/caninos_brancos_lpm.png')
        self.txtBgPath.setText(bg_path)
        self.syncPresetCombo(bg_path)

        opacity = int(getattr(cfg, 'themeBackgroundOpacity', 0.22) * 100)
        self.sliderOpacity.setValue(max(0, min(60, opacity)))
        self.lblOpacityVal.setText(f"{opacity}%")

        sm = get_sound_manager()
        self.chkThemeSounds.setChecked(getattr(cfg, 'themeSounds', True))
        self.chkEffShimmer.setChecked(getattr(cfg, 'heroEffectShimmer', True))
        self.chkEffParticles.setChecked(getattr(cfg, 'heroEffectParticles', True))
        self.chkEffPulseRing.setChecked(getattr(cfg, 'heroEffectPulseRing', True))
        self.chkEffPawTrail.setChecked(getattr(cfg, 'heroEffectPawTrail', False))
        w_detail = max(1, min(3, int(getattr(cfg, 'wolf3dDetail', 2))))
        self.cmbWolfDetail.setCurrentIndex(w_detail - 1)
        self.chkStartFullscreen.setChecked(getattr(cfg, 'uiStartFullscreen', True))
        cur_lang = (getattr(cfg, 'language', 'pt-BR') or 'pt-BR').strip().lower()
        self.cmbLanguage.setCurrentIndex(1 if cur_lang.startswith('en') else 0)
        cur_mode = (getattr(cfg, 'themeMode', 'dark') or 'dark').strip().lower()
        self.cmbThemeMode.setCurrentIndex(1 if cur_mode == 'light' else 0)
        self.spinCoverWidth.setValue(getattr(cfg, 'uiCoverWidth', 160))
        self.spinCoverHeight.setValue(getattr(cfg, 'uiCoverHeight', 160))
        vol = int(sm.get_volume() * 100)
        self.sliderVolume.setValue(vol)
        self.lblVolumeVal.setText(f"{vol}%")

        # 2. Streamer
        self.txtYtMain.setText(getattr(cfg, 'streamerYouTubeMainChannel', ''))
        self.txtYtLive.setText(getattr(cfg, 'streamerYouTubeLiveChannel', ''))
        self.chkRouletteEnabled.setChecked(getattr(cfg, 'streamerRouletteEnabled', True))
        self.spinRouletteDur.setValue(getattr(cfg, 'streamerRouletteDurationMs', 2600))
        self.spinWinnerSpeed.setValue(int(round(getattr(cfg, 'wheelWinnerSpeed', 10.0))))
        self.spinMaxFlyers.setValue(getattr(cfg, 'wheelMaxFlyers', 10))
        ss_mode = (getattr(cfg, 'wheelScreensaver', 'flying_toasters') or 'flying_toasters').strip().lower()
        for idx, (code, _) in enumerate(self._screensaver_modes):
            if code == ss_mode:
                self.cmbScreensaver.setCurrentIndex(idx)
                break
        self.chkWheelOnlyInstalledDefault.setChecked(getattr(cfg, 'wheelOnlyInstalledDefault', True))
        self.txtHkSoon.setText(getattr(cfg, 'hotkeyStartingSoon', 'F9'))
        self.txtHkCurtain.setText(getattr(cfg, 'hotkeyCurtain', 'F10'))
        self.txtHkFull.setText(getattr(cfg, 'hotkeyFullscreen', 'F11'))
        self.txtHkSpin.setText(getattr(cfg, 'hotkeySpin', 'Space'))
        self.spinSoonMinutes.setValue(int(getattr(cfg, 'startingSoonMinutes', 5)))
        self.txtWheelMusic.setText(getattr(cfg, 'wheelMusicPath', 'assets/sounds/roletrando.wav'))
        
        chroma = getattr(cfg, 'streamerOverlayChromaKey', 'dark')
        idx = self.comboChroma.findText(chroma, Qt.MatchFlag.MatchContains)
        if idx >= 0:
            self.comboChroma.setCurrentIndex(idx)

        # 3. Sources
        self.chkPlayniteEnabled.setChecked(getattr(cfg, 'playniteEnabled', True))
        self.txtPlaynitePath.setText(getattr(cfg, 'playnitePath', ''))
        self.chkPlayniteOnlyInstalled.setChecked(getattr(cfg, 'playniteOnlyInstalled', False))

        self.chkSteamEnabled.setChecked(getattr(cfg, 'steamEnabled', True))
        self.txtSteamPath.setText(getattr(cfg, 'steamPath', ''))

        self.txtExodosPath.setText(getattr(cfg, 'EXODOSLocation', ''))
        self.chkExodosOnlyInstalled.setChecked(getattr(cfg, 'EXODOSOnlyInstalled', True))
        self.txtExodosMetaFolder.setText(getattr(cfg, 'EXODOSMetadataFolder', '!dos'))
        self.chkLaunchboxCovers.setChecked(getattr(cfg, 'launchboxCoversEnabled', True))
        self.txtLaunchboxRoot.setText(getattr(cfg, 'launchboxRoot', ''))
        self.chkIncludeDesktop.setChecked(getattr(cfg, 'includeDesktop', True))
        self.chkGamepadAuto.setChecked(getattr(cfg, 'gamepadAutoEnable', True))
        self.spinGamepadDeadzone.setValue(getattr(cfg, 'gamepadDeadzone', 0.35))

        # 4. Maintenance
        self.spinSampleSize.setValue(getattr(cfg, 'randomSampleSize', 25))
        min_sl = getattr(cfg, 'wheelMinSlices', 4)
        max_sl = getattr(cfg, 'wheelMaxSlices', 12)
        self.spinWheelMinSlices.setValue(min_sl)
        self.spinWheelMaxSlices.setValue(max(min_sl, max_sl))
        self.chkFetchCovers.setChecked(getattr(cfg, 'fetchOnlineCovers', True))
        self.chkOnlyFavorites.setChecked(getattr(cfg, 'onlyFavorites', False))
        self.spinTableLimit.setValue(getattr(cfg, 'uiTableLimit', 400))
        self.spinLevenshtein.setValue(getattr(cfg, 'levenshteinMaxDistance', 2))
        self.spinJaroWinkler.setValue(getattr(cfg, 'jaroWinklerThreshold', 0.85))
        self.spinFocusTimeout.setValue(getattr(cfg, 'gameFocusTimeoutSeconds', 20))

        self.updateImagePreview(bg_path)

    def onSaveSettings(self):
        """Persists all configuration to choose_random_game.ini and applies live updates."""
        get_sound_manager().play("click")
        self.btnSave.setText("⏳ Salvando Configurações...")
        self.btnSave.setProperty("running", "true")
        self.btnSave.style().unpolish(self.btnSave)
        self.btnSave.style().polish(self.btnSave)

        settings = {
            "THEME": {
                "backgroundImage": self.txtBgPath.text().strip(),
                "backgroundOpacity": f"{(self.sliderOpacity.value() / 100.0):.2f}",
                "themeSounds": str(self.chkThemeSounds.isChecked()),
                "heroEffectShimmer": str(self.chkEffShimmer.isChecked()),
                "heroEffectParticles": str(self.chkEffParticles.isChecked()),
                "heroEffectPulseRing": str(self.chkEffPulseRing.isChecked()),
                "heroEffectPawTrail": str(self.chkEffPawTrail.isChecked()),
                "wolf3dDetail": str(self.cmbWolfDetail.currentIndex() + 1),
            },
            "STREAMER": {
                "youtubeMainChannel": self.txtYtMain.text().strip(),
                "youtubeLiveChannel": self.txtYtLive.text().strip(),
                "rouletteEnabled": str(self.chkRouletteEnabled.isChecked()),
                "rouletteDurationMs": str(self.spinRouletteDur.value()),
                "wheelMinSlices": str(self.spinWheelMinSlices.value()),
                "wheelMaxSlices": str(max(self.spinWheelMinSlices.value(), self.spinWheelMaxSlices.value())),
                "wheelWinnerSpeed": str(self.spinWinnerSpeed.value()),
                "wheelMaxFlyers": str(self.spinMaxFlyers.value()),
                "wheelScreensaver": self._screensaver_modes[self.cmbScreensaver.currentIndex()][0],
                "wheelOnlyInstalledDefault": str(self.chkWheelOnlyInstalledDefault.isChecked()),
                "startingSoonMinutes": str(self.spinSoonMinutes.value()),
                "wheelMusicPath": self.txtWheelMusic.text().strip() or "assets/sounds/roletrando.wav",
                "overlayChromaKey": self.comboChroma.currentText().split()[0],
            },
            "HOTKEYS": {
                "startingSoon": self.txtHkSoon.text().strip() or "F9",
                "curtain": self.txtHkCurtain.text().strip() or "F10",
                "fullscreen": self.txtHkFull.text().strip() or "F11",
                "spin": self.txtHkSpin.text().strip() or "Space",
            },
            "UI": {
                "startFullscreen": str(self.chkStartFullscreen.isChecked()),
                "language": self._lang_options[self.cmbLanguage.currentIndex()][0],
                "themeMode": self._theme_modes[self.cmbThemeMode.currentIndex()][0],
                "coverWidth": str(self.spinCoverWidth.value()),
                "coverHeight": str(self.spinCoverHeight.value()),
                "tableLimit": str(self.spinTableLimit.value()),
            },
            "PLAYNITE": {
                "enabled": str(self.chkPlayniteEnabled.isChecked()),
                "path": self.txtPlaynitePath.text().strip(),
                "onlyInstalled": str(self.chkPlayniteOnlyInstalled.isChecked())
            },
            "STEAM": {
                "enabled": str(self.chkSteamEnabled.isChecked()),
                "steamPath": self.txtSteamPath.text().strip()
            },
            "EXODOS": {
                "EXODOSLocation": self.txtExodosPath.text().strip(),
                "onlyInstalled": str(self.chkExodosOnlyInstalled.isChecked()),
                "metadataFolder": self.txtExodosMetaFolder.text().strip() or "!dos",
                "launchboxCoversEnabled": str(self.chkLaunchboxCovers.isChecked()),
                "launchboxRoot": self.txtLaunchboxRoot.text().strip(),
            },
            "CONFIG": {
                "randomSampleSize": str(self.spinSampleSize.value()),
                "fetchOnlineCovers": str(self.chkFetchCovers.isChecked()),
                "includeDesktop": str(self.chkIncludeDesktop.isChecked()),
                "onlyFavorites": str(self.chkOnlyFavorites.isChecked()),
                "levenshteinMaxDistance": str(self.spinLevenshtein.value()),
                "jaroWinklerThreshold": f"{self.spinJaroWinkler.value():.2f}",
                "gameFocusTimeoutSeconds": str(self.spinFocusTimeout.value()),
            },
            "GAMEPAD": {
                "autoEnable": str(self.chkGamepadAuto.isChecked()),
                "deadzone": f"{self.spinGamepadDeadzone.value():.2f}",
            }
        }

        success = self.config.save_all_settings(settings)
        if success:
            try:
                from aesgard.i18n import set_language, translate_widget_tree
                lang_code = self._lang_options[self.cmbLanguage.currentIndex()][0]
                set_language(lang_code)
                translate_widget_tree(self, lang_code)
                if self.dashboard and hasattr(self.dashboard, 'retranslateUi'):
                    self.dashboard.retranslateUi()
            except Exception:
                pass
            try:
                if self.dashboard and hasattr(self.dashboard, 'applyThemeMode'):
                    self.dashboard.applyThemeMode(self._theme_modes[self.cmbThemeMode.currentIndex()][0])
            except Exception:
                pass
            try:
                from aesgard.wheel_dialog import set_wolf_3d_detail
                set_wolf_3d_detail(self.cmbWolfDetail.currentIndex() + 1)
            except Exception:
                pass
            try:
                from aesgard.launchbox import clearLaunchBoxCache
                clearLaunchBoxCache()
            except Exception:
                pass
            # Apply to sound manager
            sm = get_sound_manager()
            sm.set_theme_mode(self.chkThemeSounds.isChecked())
            sm.set_volume(self.sliderVolume.value() / 100.0)

            # Apply background immediately to parent dashboard
            new_bg = self.txtBgPath.text().strip()
            new_op = self.sliderOpacity.value() / 100.0
            theme_sounds = self.chkThemeSounds.isChecked()

            if self.dashboard and hasattr(self.dashboard, 'setBackgroundPreset'):
                self.dashboard.setBackgroundPreset(new_bg, new_op)
            if self.dashboard and hasattr(self.dashboard, 'refreshWheelCandidates'):
                self.dashboard.refreshWheelCandidates()
            if self.dashboard and hasattr(self.dashboard, 'wheel_panel') and hasattr(self.dashboard.wheel_panel, 'set_screensaver_mode'):
                self.dashboard.wheel_panel.set_screensaver_mode(self._screensaver_modes[self.cmbScreensaver.currentIndex()][0])

            self.themeChanged.emit(new_bg, new_op, theme_sounds)

            # Audio confirmation
            sm.play("snow_crunch")
            self.btnSave.setText("✅ Configurações Salvas!")
            self.btnSave.style().unpolish(self.btnSave)
            self.btnSave.style().polish(self.btnSave)

            QTimer.singleShot(400, self.accept)
        else:
            self.btnSave.setText("💾 Salvar Configurações")
            self.btnSave.setProperty("running", "false")
            self.btnSave.style().unpolish(self.btnSave)
            self.btnSave.style().polish(self.btnSave)
            QMessageBox.critical(self, "Erro", "Não foi possível gravar no arquivo choose_random_game.ini.")

    def onResetDefaults(self):
        get_sound_manager().play("click")
        confirm = QMessageBox.question(
            self,
            "Restaurar Padrões",
            "Deseja restaurar as configurações padrão recomendadas de Caninos Brancos?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.txtBgPath.setText("assets/backgrounds/caninos_brancos_lpm.png")
            self.comboBgPresets.setCurrentIndex(0)
            self.sliderOpacity.setValue(22)
            self.chkThemeSounds.setChecked(True)
            self.sliderVolume.setValue(75)
            self.chkRouletteEnabled.setChecked(True)
            self.spinRouletteDur.setValue(2600)
            self.spinSampleSize.setValue(25)
            self.chkFetchCovers.setChecked(True)

    # -------------------------------------------------------------
    # Helper Handlers & Visual Click Feedback
    # -------------------------------------------------------------
    def onPresetChanged(self, idx):
        presets = [
            ("assets/backgrounds/caninos_brancos_lpm.png", 22),
            ("assets/backgrounds/white_fang_boreal_aurora.jpg", 20),
            ("assets/backgrounds/white_fang_classic_1906.jpg", 18),
            ("", 0),
            (None, None)
        ]
        if idx < len(presets) and presets[idx][0] is not None:
            path, op = presets[idx]
            self.txtBgPath.setText(path)
            self.sliderOpacity.setValue(op)

    def syncPresetCombo(self, path):
        norm = path.replace("\\", "/").strip()
        if "caninos_brancos_lpm" in norm:
            self.comboBgPresets.setCurrentIndex(0)
        elif "white_fang_boreal_aurora" in norm:
            self.comboBgPresets.setCurrentIndex(1)
        elif "white_fang_classic_1906" in norm:
            self.comboBgPresets.setCurrentIndex(2)
        elif not norm:
            self.comboBgPresets.setCurrentIndex(3)
        else:
            self.comboBgPresets.setCurrentIndex(4)

    def updateImagePreview(self, path):
        path = path.strip()
        if path and os.path.exists(path):
            pix = QPixmap(path)
            if not pix.isNull():
                self.lblPreviewThumb.setPixmap(pix.scaled(110, 70, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
                return
        self.lblPreviewThumb.setText("Sem Fundo")
        self.lblPreviewThumb.setPixmap(QPixmap())

    def onOpacityChanged(self, val):
        self.lblOpacityVal.setText(f"{val}%")

    def onVolumeChanged(self, val):
        self.lblVolumeVal.setText(f"{val}%")
        get_sound_manager().set_volume(val / 100.0)

    def onTestSound(self):
        """Visual indication when testing sound."""
        self.btnTestSound.setText("🐺 Uivando... 🐾")
        self.btnTestSound.setProperty("running", "true")
        self.btnTestSound.style().unpolish(self.btnTestSound)
        self.btnTestSound.style().polish(self.btnTestSound)

        sm = get_sound_manager()
        sm.set_volume(self.sliderVolume.value() / 100.0)
        sm.play("wolf_howl")

        QTimer.singleShot(1400, self._restoreTestSoundBtn)

    def _restoreTestSoundBtn(self):
        self.btnTestSound.setText("🔊 Testar Uivo")
        self.btnTestSound.setProperty("running", "false")
        self.btnTestSound.style().unpolish(self.btnTestSound)
        self.btnTestSound.style().polish(self.btnTestSound)

    def onOpenOverlayBrowser(self):
        """Visual indication when opening OBS overlay in browser."""
        get_sound_manager().play("click")
        self.btnOpenOverlay.setText("🌐 Abrindo no Navegador...")
        self.btnOpenOverlay.setProperty("running", "true")
        self.btnOpenOverlay.style().unpolish(self.btnOpenOverlay)
        self.btnOpenOverlay.style().polish(self.btnOpenOverlay)

        webbrowser.open("http://localhost:8089/overlay")
        QTimer.singleShot(1500, self._restoreOverlayBtn)

    def _restoreOverlayBtn(self):
        self.btnOpenOverlay.setText("🌐 Abrir Overlay no Navegador")
        self.btnOpenOverlay.setProperty("running", "false")
        self.btnOpenOverlay.style().unpolish(self.btnOpenOverlay)
        self.btnOpenOverlay.style().polish(self.btnOpenOverlay)

    def onBrowseBackground(self):
        get_sound_manager().play("click")
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Imagem de Fundo",
            "",
            "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if file_path:
            self.txtBgPath.setText(file_path)
            self.comboBgPresets.setCurrentIndex(4)

    def onOpenGamepadRemapper(self):
        from PyQt6.QtWidgets import QFormLayout
        from aesgard.gamepad_mapper import (
            BUTTON_LABELS, SUPPORTED_KEYS, load_gamepad_profile,
            save_gamepad_profile, get_connected_controllers, get_gamepad_mapper
        )
        profile = load_gamepad_profile()
        dlg = QDialog(self)
        dlg.setWindowTitle("🎮 Configurar Botões do Controle (DOSBox / eXoDOS)")
        dlg.setMinimumWidth(420)
        dlg.setStyleSheet("QDialog { background-color: #0b131f; color: #e2ecf5; }")
        form = QFormLayout(dlg)
        form.setContentsMargins(18, 18, 18, 18)
        form.setSpacing(10)

        controllers = get_connected_controllers()
        status_txt = f"Detectados: {', '.join(controllers)}" if controllers else "Nenhum controle detectado no momento (conecte via USB/Bluetooth)."
        lbl_ctrl = QLabel(status_txt)
        lbl_ctrl.setWordWrap(True)
        lbl_ctrl.setStyleSheet("color: #7dd3fc; font-size: 11px;")
        form.addRow(lbl_ctrl)

        hint = QLabel("Stick analógico esquerdo e D-Pad sempre mapeiam para as Setas (↑ ↓ ← →).")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #94a3b8; font-size: 11px; font-style: italic;")
        form.addRow(hint)

        combos = {}
        for btn_id, btn_label in BUTTON_LABELS.items():
            cb = QComboBox()
            cb.addItems(SUPPORTED_KEYS)
            curr = profile["buttons"].get(btn_id, "NONE")
            idx = cb.findText(curr)
            if idx >= 0:
                cb.setCurrentIndex(idx)
            cb.setMinimumWidth(140)
            combos[btn_id] = cb
            form.addRow(btn_label + ":", cb)

        btns = QHBoxLayout()
        btns.addStretch()
        btnCancel = QPushButton("Cancelar")
        btnCancel.setProperty("class", "SecondaryBtn")
        btnCancel.clicked.connect(dlg.reject)
        btnSave = QPushButton("💾 Salvar Perfil")
        btnSave.setProperty("class", "ActionBtn")
        btnSave.clicked.connect(dlg.accept)
        btns.addWidget(btnCancel)
        btns.addWidget(btnSave)
        form.addRow(btns)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_map = {bid: cb.currentText() for bid, cb in combos.items()}
            save_gamepad_profile(new_map, deadzone=self.spinGamepadDeadzone.value())
            get_gamepad_mapper().reload_profile(deadzone=self.spinGamepadDeadzone.value())
            QMessageBox.information(self, "Controle", "Perfil de botões salvo com sucesso!")

    def onBrowseWheelMusic(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Música da Roleta",
            self.txtWheelMusic.text().strip() or "assets/sounds",
            "Áudio (*.mp3 *.wav *.ogg *.m4a *.flac);;Todos os arquivos (*.*)"
        )
        if path:
            self.txtWheelMusic.setText(path)

    def onBrowsePlaynite(self):
        get_sound_manager().play("click")
        folder = QFileDialog.getExistingDirectory(self, "Selecionar Pasta de Instalação do Playnite")
        if folder:
            self.txtPlaynitePath.setText(folder)

    def onBrowseSteam(self):
        get_sound_manager().play("click")
        folder = QFileDialog.getExistingDirectory(self, "Selecionar Pasta do Steam")
        if folder:
            self.txtSteamPath.setText(folder)

    def onBrowseExodos(self):
        get_sound_manager().play("click")
        folder = QFileDialog.getExistingDirectory(self, "Selecionar Pasta do eXoDOS")
        if folder:
            self.txtExodosPath.setText(folder)

    def onBrowseLaunchbox(self):
        get_sound_manager().play("click")
        folder = QFileDialog.getExistingDirectory(self, "Selecionar Pasta Raiz do LaunchBox")
        if folder:
            self.txtLaunchboxRoot.setText(folder)

    # -------------------------------------------------------------
    # Action Operations with Immediate Visual Click Feedback & Worker Threads
    # -------------------------------------------------------------
    def onExportPlayniteTriggered(self):
        """
        Triggers Playnite library export with immediate visual click indication,
        progress state, and background execution to keep UI responsive.
        """
        get_sound_manager().play("click")
        playnite_path = self.txtPlaynitePath.text().strip()
        only_installed = self.chkPlayniteOnlyInstalled.isChecked()

        # Immediate visual feedback indicating the action started
        self.btnRunExport.setText("⏳ Exportando Playnite... (aguarde)")
        self.btnRunExport.setProperty("running", "true")
        self.btnRunExport.setEnabled(False)
        self.btnRunExport.style().unpolish(self.btnRunExport)
        self.btnRunExport.style().polish(self.btnRunExport)

        self.lblExportStatus.setText("⏳ Conectando ao Playnite e extraindo metadados do LiteDB (games.db)...")
        self.lblExportStatus.setStyleSheet("color: #f59e0b; font-size: 11px; font-weight: 600; padding: 2px 0;")

        from aesgard.playnite import exportPlayniteLibrary

        self._export_worker = ConfigActionWorker(
            exportPlayniteLibrary,
            playnitePath=playnite_path,
            onlyInstalled=only_installed,
            timeout=120
        )
        self._export_worker.finished.connect(self._onExportPlayniteFinished)
        self._export_worker.start()

    def _onExportPlayniteFinished(self, res: dict):
        self.btnRunExport.setProperty("running", "false")
        self.btnRunExport.setEnabled(True)
        self.btnRunExport.style().unpolish(self.btnRunExport)
        self.btnRunExport.style().polish(self.btnRunExport)

        if res.get("success"):
            count = res.get("count", 0)
            self.btnRunExport.setText("✅ Re-exportar Biblioteca do Playnite Agora")
            self.lblExportStatus.setText(f"✅ Sucesso! {count:,} jogos exportados para playnite_games.json.")
            self.lblExportStatus.setStyleSheet("color: #10b981; font-size: 11px; font-weight: 600; padding: 2px 0;")
            get_sound_manager().play("snow_crunch")

            # Notify dashboard to refresh
            if self.dashboard and hasattr(self.dashboard, 'onPlayniteExportFinished'):
                self.dashboard.onPlayniteExportFinished(count)

            QMessageBox.information(
                self,
                "Exportação do Playnite Concluída",
                f"🎉 Biblioteca do Playnite exportada com sucesso!\n\n"
                f"• Total de jogos catalogados: {count:,}\n"
                f"• Arquivo gerado: playnite_games.json\n\n"
                f"Os jogos do Playnite foram recarregados no Canino Gaming e já estão prontos para sorteio."
            )
        else:
            err = res.get("error", "Erro desconhecido ao exportar a biblioteca.")
            self.btnRunExport.setText("⚡ Re-exportar Biblioteca do Playnite Agora")
            self.lblExportStatus.setText(f"❌ Falha: {err}")
            self.lblExportStatus.setStyleSheet("color: #ef4444; font-size: 11px; font-weight: 600; padding: 2px 0;")

            QMessageBox.warning(
                self,
                "Falha na Exportação do Playnite",
                f"Não foi possível exportar a biblioteca do Playnite:\n\n{err}\n\n"
                f"Certifique-se de que a pasta de instalação do Playnite está correta."
            )

    def onTriggerRebuildDb(self):
        self.btnDoRebuild.setEnabled(False)
        self.btnDoRebuild.setText("⏳ Analisando fontes...")
        self.lblMaintenanceStatus.setText("Escaneando fontes para gerar preview da reconstrução...")
        self.lblMaintenanceStatus.setStyleSheet("color: #38bdf8; font-size: 11px; font-weight: bold;")

        def _do_scan_preview():
            from aesgard.gameutil import scanAllSources
            from aesgard.database import previewRebuildFromSources
            items = scanAllSources(self.config, includeUninstalled=True)
            preview = previewRebuildFromSources(items)
            return {"success": True, "items": items, "preview": preview}

        self._rebuild_worker = ConfigActionWorker(_do_scan_preview)
        self._rebuild_worker.finished.connect(self._onRebuildPreviewReady)
        self._rebuild_worker.start()

    def _onRebuildPreviewReady(self, res: dict):
        self.btnDoRebuild.setEnabled(True)
        self.btnDoRebuild.setText("🏗️ Reconstruir Banco (Preview)")
        if not res.get("success"):
            err = res.get("error", "Erro ao analisar fontes.")
            self.lblMaintenanceStatus.setText(f"❌ {err}")
            self.lblMaintenanceStatus.setStyleSheet("color: #f87171; font-size: 11px; font-weight: bold;")
            QMessageBox.warning(self, "Reconstrução do Banco", err)
            return

        items = res.get("items") or []
        p = res.get("preview") or {}

        msg = (
            f"<b>Preview da Reconstrução do Banco</b><br><br>"
            f"• Encontrados nas fontes: <b>{p.get('scanned_total', 0):,}</b><br>"
            f"• Novos jogos a inserir: <b>{p.get('new_count', 0):,}</b><br>"
            f"• Ativos a atualizar: <b>{p.get('updated_count', 0):,}</b><br>"
            f"• Removidos que serão restaurados: <b>{p.get('restored_count', 0):,}</b><br>"
            f"• Ausentes → <b>remoção lógica</b> (is_deleted=1): <b>{p.get('soft_delete_count', 0):,}</b><br>"
            f"• Jogos com histórico preservado: <b>{p.get('preserved_history_count', 0):,}</b><br><br>"
            f"Um backup automático será criado em <code>saves_backup/</code> antes de aplicar.<br>"
            f"Deseja reconstruir e compactar (VACUUM) o banco agora?"
        )
        reply = QMessageBox.question(
            self,
            "Confirmar Reconstrução do Banco",
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes
        )
        if reply != QMessageBox.StandardButton.Yes:
            self.lblMaintenanceStatus.setText("Reconstrução cancelada pelo usuário.")
            self.lblMaintenanceStatus.setStyleSheet("color: #94a3b8; font-size: 11px;")
            return

        self.btnDoRebuild.setEnabled(False)
        self.btnDoRebuild.setText("⏳ Reconstruindo...")

        def _do_rebuild():
            from aesgard.database import rebuildDatabaseFromSources
            r = rebuildDatabaseFromSources(items, create_backup=True, vacuum=True)
            if r.get("error"):
                return {"success": False, "error": r["error"]}
            r["success"] = True
            return r

        self._rebuild_exec_worker = ConfigActionWorker(_do_rebuild)
        self._rebuild_exec_worker.finished.connect(self._onRebuildFinished)
        self._rebuild_exec_worker.start()

    def _onRebuildFinished(self, res: dict):
        self.btnDoRebuild.setEnabled(True)
        self.btnDoRebuild.setText("🏗️ Reconstruir Banco (Preview)")
        if not res.get("success") or res.get("error"):
            err = res.get("error", "Erro na reconstrução.")
            self.lblMaintenanceStatus.setText(f"❌ {err}")
            self.lblMaintenanceStatus.setStyleSheet("color: #f87171; font-size: 11px; font-weight: bold;")
            QMessageBox.warning(self, "Reconstrução do Banco", err)
            return

        bkp = res.get("backup_path") or "(não criado)"
        self.lblMaintenanceStatus.setText(
            f"✅ Banco reconstruído: +{res.get('new_count', 0)} novos, "
            f"{res.get('restored_count', 0)} restaurados, "
            f"{res.get('soft_delete_count', 0)} removidos logicamente."
        )
        self.lblMaintenanceStatus.setStyleSheet("color: #10b981; font-size: 11px; font-weight: bold;")
        if self.dashboard:
            if hasattr(self.dashboard, 'refreshStats'):
                self.dashboard.refreshStats()
            if hasattr(self.dashboard, 'refreshTable'):
                self.dashboard.refreshTable()
            if hasattr(self.dashboard, 'refreshGotyTable'):
                self.dashboard.refreshGotyTable()
        QMessageBox.information(
            self,
            "Reconstrução Concluída",
            f"Banco organizado com sucesso!<br><br>"
            f"• Novos: <b>{res.get('new_count', 0):,}</b><br>"
            f"• Atualizados: <b>{res.get('updated_count', 0):,}</b><br>"
            f"• Restaurados: <b>{res.get('restored_count', 0):,}</b><br>"
            f"• Removidos logicamente: <b>{res.get('soft_delete_count', 0):,}</b><br>"
            f"• Backup salvo em:<br><code>{bkp}</code>"
        )

    def onTriggerMergeShortcuts(self):
        from aesgard.database import mergeLegacyShortcutDuplicates
        res = mergeLegacyShortcutDuplicates()
        if res.get("error"):
            QMessageBox.warning(self, "Mesclar Atalhos", res["error"])
            return
        cnt = res.get("merged_count", 0)
        plays = res.get("preserved_plays", 0)
        self.lblMaintenanceStatus.setText(f"✅ {cnt} atalho(s) legado(s) mesclado(s) ({plays} execuções preservadas).")
        self.lblMaintenanceStatus.setStyleSheet("color: #10b981; font-size: 11px; font-weight: bold;")
        if self.dashboard:
            if hasattr(self.dashboard, 'refreshStats'):
                self.dashboard.refreshStats()
            if hasattr(self.dashboard, 'refreshTable'):
                self.dashboard.refreshTable()
        QMessageBox.information(
            self,
            "Mesclagem Concluída",
            f"Atalhos legados mesclados: <b>{cnt}</b><br>"
            f"Execuções preservadas: <b>{plays}</b>"
        )

    def onTriggerRestoreBackup(self):
        from PyQt6.QtWidgets import QInputDialog
        from aesgard.database import listDatabaseBackups, restoreDatabaseBackup
        backups = listDatabaseBackups()
        if not backups:
            QMessageBox.information(self, "Restaurar Backup", "Nenhum arquivo Games_backup_*.db encontrado em saves_backup/.")
            return
        labels = [f"{b['name']} ({b['size_bytes'] / (1024*1024):.1f} MB)" for b in backups]
        choice, ok = QInputDialog.getItem(
            self,
            "Restaurar Backup do Banco",
            "Escolha o backup para restaurar (um backup de segurança do estado atual será criado antes):",
            labels, 0, False
        )
        if not ok or not choice:
            return
        selected = backups[labels.index(choice)]
        reply = QMessageBox.warning(
            self,
            "Confirmar Restauração",
            f"Restaurar o banco a partir de:<br><b>{selected['name']}</b>?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        res = restoreDatabaseBackup(selected["path"])
        if not res.get("success"):
            QMessageBox.warning(self, "Erro ao Restaurar", res.get("error", "Falha desconhecida."))
            return
        if self.dashboard:
            if hasattr(self.dashboard, 'refreshStats'):
                self.dashboard.refreshStats()
            if hasattr(self.dashboard, 'refreshTable'):
                self.dashboard.refreshTable()
        QMessageBox.information(
            self,
            "Backup Restaurado",
            f"Banco restaurado de:<br><b>{selected['name']}</b><br><br>"
            f"Cópia de segurança salva em:<br><code>{res.get('safety_backup', '')}</code>"
        )

    def onTriggerSyncSources(self):
        """
        Triggers full library synchronization with visual click indication
        and background worker execution.
        """
        get_sound_manager().play("click")

        # Immediate visual feedback indicating the action started
        self.btnDoSync.setText("⏳ Sincronizando Fontes...")
        self.btnDoSync.setProperty("running", "true")
        self.btnDoSync.setEnabled(False)
        self.btnDoSync.style().unpolish(self.btnDoSync)
        self.btnDoSync.style().polish(self.btnDoSync)

        self.lblMaintenanceStatus.setText("⏳ Escaneando fontes de jogos configuradas (Playnite, Steam, Desktop, eXoDOS)...")
        self.lblMaintenanceStatus.setStyleSheet("color: #f59e0b; font-size: 11px; font-weight: 600; padding: 2px 0;")

        def _do_sync():
            from aesgard.gameutil import scanAllSources
            from aesgard.database import importContentToDatabase
            new_items = scanAllSources(self.config)
            importContentToDatabase(new_items)
            clean_content = [item[0] if isinstance(item, (tuple, list)) else item for item in new_items]
            return {"success": True, "count": len(clean_content), "clean_content": clean_content}

        self._sync_worker = ConfigActionWorker(_do_sync)
        self._sync_worker.finished.connect(self._onSyncSourcesFinished)
        self._sync_worker.start()

    def _onSyncSourcesFinished(self, res: dict):
        self.btnDoSync.setProperty("running", "false")
        self.btnDoSync.setEnabled(True)
        self.btnDoSync.setText("✅ Sincronizar Fontes")
        self.btnDoSync.style().unpolish(self.btnDoSync)
        self.btnDoSync.style().polish(self.btnDoSync)

        if res.get("success"):
            clean_content = res.get("clean_content", [])
            count = res.get("count", len(clean_content))
            self.lblMaintenanceStatus.setText(f"✅ Sincronização concluída! {count:,} jogos cadastrados na biblioteca.")
            self.lblMaintenanceStatus.setStyleSheet("color: #10b981; font-size: 11px; font-weight: 600; padding: 2px 0;")
            get_sound_manager().play("snow_crunch")

            if self.dashboard:
                self.dashboard.content = clean_content
                if hasattr(self.dashboard, 'refreshStats'):
                    self.dashboard.refreshStats()
                if hasattr(self.dashboard, 'refreshTable'):
                    self.dashboard.refreshTable()
                if hasattr(self.dashboard, 'refreshGotyTable'):
                    self.dashboard.refreshGotyTable()

            QMessageBox.information(
                self,
                "Sincronização Concluída",
                f"🎉 Sincronização finalizada com sucesso!\n\n"
                f"Foram encontrados e catalogados {count:,} jogos."
            )
        else:
            err = res.get("error", "Erro desconhecido ao sincronizar.")
            self.btnDoSync.setText("🔄 Sincronizar Fontes")
            self.lblMaintenanceStatus.setText(f"❌ Erro na sincronização: {err}")
            self.lblMaintenanceStatus.setStyleSheet("color: #ef4444; font-size: 11px; font-weight: 600; padding: 2px 0;")
            QMessageBox.warning(self, "Erro de Sincronização", f"Falha ao sincronizar fontes:\n{err}")

    def onTriggerCleanDb(self):
        """
        Triggers database verification with visual click indication
        and background worker execution.
        """
        get_sound_manager().play("click")

        # Immediate visual feedback indicating the action started
        self.btnDoClean.setText("⏳ Verificando Banco...")
        self.btnDoClean.setProperty("running", "true")
        self.btnDoClean.setEnabled(False)
        self.btnDoClean.style().unpolish(self.btnDoClean)
        self.btnDoClean.style().polish(self.btnDoClean)

        self.lblMaintenanceStatus.setText("⏳ Checando integridade do banco e títulos atualmente instalados...")
        self.lblMaintenanceStatus.setStyleSheet("color: #f59e0b; font-size: 11px; font-weight: 600; padding: 2px 0;")

        def _do_clean():
            from aesgard.database import getInstalledGamesSet
            installed = getInstalledGamesSet()
            return {"success": True, "count": len(installed)}

        self._clean_worker = ConfigActionWorker(_do_clean)
        self._clean_worker.finished.connect(self._onCleanDbFinished)
        self._clean_worker.start()

    def _onCleanDbFinished(self, res: dict):
        self.btnDoClean.setProperty("running", "false")
        self.btnDoClean.setEnabled(True)
        self.btnDoClean.setText("✅ Limpar Banco de Dados")
        self.btnDoClean.style().unpolish(self.btnDoClean)
        self.btnDoClean.style().polish(self.btnDoClean)

        if res.get("success"):
            count = res.get("count", 0)
            self.lblMaintenanceStatus.setText(f"✅ Verificação concluída! {count:,} jogos instalados confirmados.")
            self.lblMaintenanceStatus.setStyleSheet("color: #10b981; font-size: 11px; font-weight: 600; padding: 2px 0;")
            get_sound_manager().play("snow_crunch")

            if self.dashboard:
                if hasattr(self.dashboard, 'refreshStats'):
                    self.dashboard.refreshStats()
                if hasattr(self.dashboard, 'refreshTable'):
                    self.dashboard.refreshTable()

            QMessageBox.information(
                self,
                "Limpeza do Banco",
                f"Verificação do banco concluída com sucesso!\n\n{count:,} jogos instalados confirmados."
            )
        else:
            err = res.get("error", "Erro ao verificar banco.")
            self.btnDoClean.setText("🧹 Limpar Banco de Dados")
            self.lblMaintenanceStatus.setText(f"❌ Erro: {err}")
            self.lblMaintenanceStatus.setStyleSheet("color: #ef4444; font-size: 11px; font-weight: 600; padding: 2px 0;")
            QMessageBox.warning(self, "Limpeza do Banco", f"Erro ao verificar banco:\n{err}")

    def onTriggerBackup(self):
        """
        Triggers save/database backup with visual click indication
        and background worker execution.
        """
        get_sound_manager().play("click")

        # Immediate visual feedback indicating the action started
        self.btnDoBackup.setText("⏳ Gerando Backup...")
        self.btnDoBackup.setProperty("running", "true")
        self.btnDoBackup.setEnabled(False)
        self.btnDoBackup.style().unpolish(self.btnDoBackup)
        self.btnDoBackup.style().polish(self.btnDoBackup)

        self.lblMaintenanceStatus.setText("⏳ Compactando banco de dados e saves em arquivo ZIP de segurança...")
        self.lblMaintenanceStatus.setStyleSheet("color: #f59e0b; font-size: 11px; font-weight: 600; padding: 2px 0;")

        self._backup_worker = ConfigActionWorker(backup_game_saves)
        self._backup_worker.finished.connect(self._onBackupFinished)
        self._backup_worker.start()

    def _onBackupFinished(self, res: dict):
        self.btnDoBackup.setProperty("running", "false")
        self.btnDoBackup.setEnabled(True)
        self.btnDoBackup.setText("✅ Fazer Backup de Saves e Banco")
        self.btnDoBackup.style().unpolish(self.btnDoBackup)
        self.btnDoBackup.style().polish(self.btnDoBackup)

        if res.get("success"):
            archive_path = res.get("archive_path", "")
            self.lblMaintenanceStatus.setText(f"✅ Backup concluído! Arquivo gerado.")
            self.lblMaintenanceStatus.setStyleSheet("color: #10b981; font-size: 11px; font-weight: 600; padding: 2px 0;")
            get_sound_manager().play("snow_crunch")

            QMessageBox.information(
                self,
                "Backup Concluído",
                f"Backup de segurança gerado com sucesso em:\n{archive_path}"
            )
        else:
            err = res.get("error", "Não foi possível concluir o backup.")
            self.btnDoBackup.setText("💾 Fazer Backup de Saves e Banco")
            self.lblMaintenanceStatus.setText(f"❌ Falha no backup: {err}")
            self.lblMaintenanceStatus.setStyleSheet("color: #ef4444; font-size: 11px; font-weight: 600; padding: 2px 0;")
            QMessageBox.warning(self, "Falha no Backup", f"Não foi possível concluir o backup:\n{err}")

