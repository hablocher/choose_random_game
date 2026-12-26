# -*- coding: utf-8 -*-
"""
Database Browser (Biblioteca do Território) Component for Canino Gaming.
Features real-time search, status filtering, table sorting, right-click context menu, and direct launch.
"""
import logging
from PyQt6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QMessageBox, QMenu
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QColor

from aesgard.database import getGamesList, findGameInfo, setFavorite, setFinished
from aesgard.ui import formatDisplayName, detectPlatform, getPlatformColor
from aesgard.gameutil import executeGame, installGame
from aesgard.intel_dialog import GameIntelDialog

logger = logging.getLogger(__name__)


class DatabaseBrowserWidget(QFrame):
    """Component for browsing, searching, and filtering library games."""
    def __init__(self, dashboard, parent=None):
        super().__init__(parent)
        self.dashboard = dashboard
        self._searchTimer = QTimer(self)
        self._searchTimer.setSingleShot(True)
        self._searchTimer.setInterval(200)
        self._searchTimer.timeout.connect(self.refreshTable)
        self._build_ui()

    def _build_ui(self):
        self.setStyleSheet("""
            DatabaseBrowserWidget {
                background-color: #0b131f;
                border: 1px solid #1c324b;
                border-radius: 14px;
                padding: 12px;
            }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # 1. Header with Search and Filter
        topRow = QHBoxLayout()
        topRow.setSpacing(10)

        titleBox = QHBoxLayout()
        titleBox.setSpacing(8)
        browserTitle = QLabel("📚 BIBLIOTECA DO TERRITÓRIO")
        browserTitle.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        browserTitle.setStyleSheet("color: #f0f6fc; letter-spacing: 0.8px;")
        titleBox.addWidget(browserTitle)

        self.countBadge = QLabel("0 jogos")
        self.countBadge.setStyleSheet("""
            background-color: #172638;
            color: #38bdf8;
            border: 1px solid #233b54;
            border-radius: 10px;
            padding: 2px 8px;
            font-size: 10px;
            font-weight: bold;
        """)
        titleBox.addWidget(self.countBadge)
        topRow.addLayout(titleBox)

        topRow.addStretch()

        # Search Bar
        self.searchBox = QLineEdit()
        self.searchBox.setPlaceholderText("🔍 Buscar jogo...")
        self.searchBox.setClearButtonEnabled(True)
        self.searchBox.setFixedWidth(220)
        self.searchBox.textChanged.connect(self.onSearchChanged)
        topRow.addWidget(self.searchBox)

        # Filter Dropdown
        self.filterCombo = QComboBox()
        self.filterCombo.addItems(["Todos", "Instalados", "Não Instalados", "Não Jogados", "Zerados", "Favoritos"])
        self.filterCombo.currentIndexChanged.connect(self.onFilterChanged)
        topRow.addWidget(self.filterCombo)

        layout.addLayout(topRow)

        # 2. Table Widget
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["Título do Jogo", "Plataforma", "Instalado", "Vezes", "Último Acesso", "Status"])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet("""
            QTableWidget {
                alternate-background-color: #0e1724;
            }
        """)

        # Balanced column sizing
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)

        self.table.setColumnWidth(1, 135)
        self.table.setColumnWidth(2, 85)
        self.table.setColumnWidth(3, 65)
        self.table.setColumnWidth(4, 125)
        self.table.setColumnWidth(5, 95)
        self.table.verticalHeader().setDefaultSectionSize(34)

        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.onTableDoubleClicked)
        self.table.itemSelectionChanged.connect(self.onTableSelectionChanged)

        # Right-Click Context Menu
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.onTableContextMenu)

        layout.addWidget(self.table, 1)

        # 3. Bottom Actions
        botRow = QHBoxLayout()
        hintLabel = QLabel("💡 Duplo clique para jogar • Botão direito para opções")
        hintLabel.setStyleSheet("color: #64748b; font-size: 11px;")
        botRow.addWidget(hintLabel)
        botRow.addStretch()

        self.btnPlaySelected = QPushButton("▶ Jogar Selecionado")
        self.btnPlaySelected.setObjectName("BtnSecondary")
        self.btnPlaySelected.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnPlaySelected.clicked.connect(self.onPlaySelected)
        botRow.addWidget(self.btnPlaySelected)

        layout.addLayout(botRow)

    def refreshTable(self):
        query = self.searchBox.text().strip()
        status_filter = self.filterCombo.currentText()
        cfg = getattr(self.dashboard, 'config', None)
        limit = getattr(cfg, 'uiTableLimit', 400) if cfg else 400
        rows = getGamesList(filterText=query, statusFilter=status_filter, limit=limit)

        self.countBadge.setText(f"{len(rows)} jogos")
        self.table.setRowCount(len(rows))
        for row_idx, r in enumerate(rows):
            game_name = r[1]
            times_played = r[2] or 0
            last_played = r[3] or "Nunca"
            finished = r[4] or 0
            favorite = r[5] or 0
            installed = r[6] if len(r) >= 7 else 1

            display_title = formatDisplayName(game_name)
            platform = detectPlatform(game_name)

            titleItem = QTableWidgetItem(f"{'⭐ ' if favorite else ''}{display_title}")
            titleItem.setData(Qt.ItemDataRole.UserRole, game_name)
            titleItem.setData(Qt.ItemDataRole.UserRole + 1, installed)
            titleItem.setData(Qt.ItemDataRole.UserRole + 2, favorite)
            titleItem.setData(Qt.ItemDataRole.UserRole + 3, finished)

            platItem = QTableWidgetItem(platform)
            platItem.setForeground(QColor(getPlatformColor(platform)))

            installedItem = QTableWidgetItem("✔ Sim" if installed else "⏳ Não")
            installedItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if installed:
                installedItem.setForeground(QColor("#10b981"))
            else:
                installedItem.setForeground(QColor("#818cf8"))

            timesItem = QTableWidgetItem(f"{times_played}x")
            timesItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            timesItem.setForeground(QColor("#94a3b8"))

            lastItem = QTableWidgetItem(str(last_played).split(".")[0])
            lastItem.setForeground(QColor("#94a3b8"))

            statusItem = QTableWidgetItem("✔ Zerado" if finished else "Em aberto")
            statusItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if finished:
                statusItem.setForeground(QColor("#10b981"))
            else:
                statusItem.setForeground(QColor("#64748b"))

            self.table.setItem(row_idx, 0, titleItem)
            self.table.setItem(row_idx, 1, platItem)
            self.table.setItem(row_idx, 2, installedItem)
            self.table.setItem(row_idx, 3, timesItem)
            self.table.setItem(row_idx, 4, lastItem)
            self.table.setItem(row_idx, 5, statusItem)

    def onSearchChanged(self, text):
        self._searchTimer.start(200)

    def onFilterChanged(self, idx):
        self.refreshTable()

    def onTableSelectionChanged(self):
        row = self.table.currentRow()
        if row >= 0:
            item = self.table.item(row, 0)
            if item:
                is_installed = item.data(Qt.ItemDataRole.UserRole + 1)
                if is_installed is None:
                    target = item.data(Qt.ItemDataRole.UserRole)
                    info = findGameInfo(target)
                    is_installed = (info[6] == 1) if (info and len(info) >= 7) else 1
                if is_installed:
                    self.btnPlaySelected.setText("▶ Jogar Selecionado")
                else:
                    self.btnPlaySelected.setText("📥 Instalar Selecionado")

    def onPlaySelected(self):
        row = self.table.currentRow()
        if row >= 0:
            item = self.table.item(row, 0)
            if item:
                target = item.data(Qt.ItemDataRole.UserRole)
                info = findGameInfo(target)
                is_installed = (info[6] == 1) if (info and len(info) >= 7) else 1

                if is_installed:
                    logger.info(f"Launching game from Database Table: {target}")
                    if hasattr(self.dashboard, 'startGameplaySession'):
                        self.dashboard.startGameplaySession(target)
                    self.dashboard.showMinimized()
                    executeGame(target, getattr(self.dashboard, 'steamOwnedGames', []))
                else:
                    logger.info(f"Installing uninstalled game from Database Table: {target}")
                    success = installGame(target)
                    if success:
                        QMessageBox.information(
                            self,
                            "Instalação Acionada",
                            f"A instalação/preparação do jogo foi acionada:<br><br><b>{formatDisplayName(target)}</b>"
                        )
                    else:
                        QMessageBox.warning(
                            self,
                            "Instalação",
                            f"Não foi possível disparar o instalador automaticamente para:<br><br><b>{formatDisplayName(target)}</b>"
                        )

                if hasattr(self.dashboard, 'refreshStats'):
                    self.dashboard.refreshStats()
                self.refreshTable()
                if hasattr(self.dashboard, 'updateHeroDisplay'):
                    self.dashboard.updateHeroDisplay(target)
        else:
            QMessageBox.information(self, "Aviso", "Por favor, selecione um jogo na tabela primeiro.")

    def onTableDoubleClicked(self, index):
        self.onPlaySelected()

    def onTableContextMenu(self, pos):
        item = self.table.itemAt(pos)
        if not item:
            return
        row = item.row()
        title_item = self.table.item(row, 0)
        if not title_item:
            return
        target = title_item.data(Qt.ItemDataRole.UserRole)
        is_installed = title_item.data(Qt.ItemDataRole.UserRole + 1)
        favorite = title_item.data(Qt.ItemDataRole.UserRole + 2)
        finished = title_item.data(Qt.ItemDataRole.UserRole + 3)

        menu = QMenu(self)
        action_play = menu.addAction("▶ Jogar Jogo" if is_installed else "📥 Instalar Jogo")
        action_intel = menu.addAction("ℹ️ Ver Guia & Dicas (Intel)")
        menu.addSeparator()
        action_fav = menu.addAction("⭐ Desfavoritar" if favorite else "⭐ Favoritar")
        action_fin = menu.addAction("✔ Desmarcar Zerado" if finished else "✔ Marcar como Zerado")

        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if not chosen:
            return

        if chosen == action_play:
            self.onPlaySelected()
        elif chosen == action_intel:
            dlg = GameIntelDialog(target, parent=self)
            dlg.exec()
        elif chosen == action_fav:
            setFavorite(target, 0 if favorite else 1)
            self.refreshTable()
            if getattr(self.dashboard, 'currentChoice', None) == target:
                self.dashboard.updateHeroDisplay(target)
            if hasattr(self.dashboard, 'refreshStats'):
                self.dashboard.refreshStats()
        elif chosen == action_fin:
            setFinished(target, 0 if finished else 1)
            self.refreshTable()
            if getattr(self.dashboard, 'currentChoice', None) == target:
                self.dashboard.updateHeroDisplay(target)
            if hasattr(self.dashboard, 'refreshStats'):
                self.dashboard.refreshStats()
