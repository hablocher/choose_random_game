# -*- coding: utf-8 -*-
"""
Reusable Hall view widget for OpenCritic and Steam Top 250.
Supports live per-year fetching, library filtering, and Playnite-first launching.
"""
import datetime
import logging
import threading
import webbrowser
from contextlib import closing

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QComboBox,
    QCheckBox, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap, QImage, QColor

from aesgard.database import opencon, getInstalledGamesSet
from aesgard.ranking_halls import (
    sync_hall_from_web, resync_hall_with_library,
    get_hall_years, get_hall_games, get_random_hall_game
)
from aesgard.gameutil import executeGame, findGameIcon
from aesgard.intel_dialog import GameIntelDialog
from aesgard.sound import get_sound_manager

logger = logging.getLogger(__name__)


class RankingHallView(QWidget):
    """Generic Yukon Night styled ranking hall view for OpenCritic or Steam Top 250."""
    fetchFinished = pyqtSignal(dict)

    def __init__(
        self,
        dashboard,
        source_key: str,
        title: str,
        accent: str,
        site_url: str,
        allow_all_time: bool = False,
        parent=None
    ):
        super().__init__(parent)
        self.dashboard = dashboard
        self.source_key = source_key
        self.hall_title = title
        self.accent = accent
        self.site_url = site_url
        self.allow_all_time = allow_all_time
        self.currentGame = None
        self.fetchFinished.connect(self._onFetchFinished)
        self._build_ui()
        self._populate_years()
        self.refreshTable()
        self.onReroll(initial=True)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0b1626, stop:1 #111b2c);
                border: 1px solid #1e3a52;
                border-radius: 14px;
            }}
            QLabel {{ background: transparent; border: none; }}
        """)
        cLayout = QVBoxLayout(card)
        cLayout.setContentsMargins(22, 18, 22, 18)
        cLayout.setSpacing(10)

        topRow = QHBoxLayout()
        self.lblHeaderBadge = QLabel(self.hall_title.upper())
        self.lblHeaderBadge.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self.lblHeaderBadge.setStyleSheet(f"color: {self.accent}; letter-spacing: 1px;")
        topRow.addWidget(self.lblHeaderBadge)
        topRow.addStretch()

        self.lblScoreBadge = QLabel("--")
        self.lblScoreBadge.setStyleSheet(
            f"background-color: {self.accent}; color: #070d16; border-radius: 8px; "
            f"padding: 4px 12px; font-size: 16px; font-weight: 900;"
        )
        topRow.addWidget(self.lblScoreBadge)

        self.lblInstalledBadge = QLabel("NÃO INSTALADO")
        self.lblInstalledBadge.setObjectName("PlatformBadge")
        topRow.addWidget(self.lblInstalledBadge)
        cLayout.addLayout(topRow)

        contentRow = QHBoxLayout()
        contentRow.setSpacing(20)

        imgFrame = QFrame()
        imgFrame.setStyleSheet("background-color: #080d14; border: 1px solid #1c324b; border-radius: 12px;")
        il = QVBoxLayout(imgFrame)
        il.setContentsMargins(6, 6, 6, 6)
        self.lblCover = QLabel()
        self.lblCover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblCover.setFixedSize(160, 160)
        il.addWidget(self.lblCover, 0, Qt.AlignmentFlag.AlignCenter)
        contentRow.addWidget(imgFrame, 0, Qt.AlignmentFlag.AlignTop)

        dCol = QVBoxLayout()
        dCol.setSpacing(6)
        self.lblTitle = QLabel("Clique em '🌐 Baixar do Site' para carregar o ranking do ano")
        self.lblTitle.setFont(QFont("Segoe UI", 19, QFont.Weight.Bold))
        self.lblTitle.setStyleSheet("color: #ffffff;")
        self.lblTitle.setWordWrap(True)
        dCol.addWidget(self.lblTitle)

        self.lblMeta = QLabel("")
        self.lblMeta.setStyleSheet(f"color: {self.accent}; font-size: 13px; font-weight: bold;")
        dCol.addWidget(self.lblMeta)

        hint = QLabel("💡 Dados obtidos diretamente do site oficial. Jogos da sua biblioteca iniciam pelo Playnite quando disponível.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #94a3b8; font-size: 11px; font-style: italic;")
        dCol.addWidget(hint)
        dCol.addStretch()
        contentRow.addLayout(dCol, 1)
        cLayout.addLayout(contentRow)

        btnRow = QHBoxLayout()
        btnRow.setSpacing(10)

        self.comboYear = QComboBox()
        self.comboYear.setMinimumWidth(140)
        self.comboYear.currentIndexChanged.connect(lambda: self.refreshTable())
        btnRow.addWidget(self.comboYear)

        self.chkOnlyLibrary = QCheckBox("✔ Só na minha biblioteca")
        self.chkOnlyLibrary.setChecked(True)
        self.chkOnlyLibrary.setStyleSheet("color: #7dd3fc; font-weight: bold; font-size: 11px;")
        self.chkOnlyLibrary.toggled.connect(lambda: self.refreshTable())
        btnRow.addWidget(self.chkOnlyLibrary)

        self.btnReroll = QPushButton("🎲 Sortear")
        self.btnReroll.setObjectName("BtnReroll")
        self.btnReroll.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnReroll.clicked.connect(lambda: self.onReroll(initial=False))
        btnRow.addWidget(self.btnReroll)

        self.btnPlay = QPushButton("▶  JOGAR")
        self.btnPlay.setObjectName("BtnPlay")
        self.btnPlay.setEnabled(False)
        self.btnPlay.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnPlay.clicked.connect(self.onPlay)
        btnRow.addWidget(self.btnPlay)

        self.btnIntel = QPushButton("ℹ️ Guia & Análises")
        self.btnIntel.setObjectName("BtnSecondary")
        self.btnIntel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnIntel.clicked.connect(self.onOpenIntel)
        btnRow.addWidget(self.btnIntel)

        self.btnOpenSite = QPushButton("🌐 Abrir Site")
        self.btnOpenSite.setObjectName("BtnSecondary")
        self.btnOpenSite.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnOpenSite.clicked.connect(lambda: webbrowser.open(self.site_url))
        btnRow.addWidget(self.btnOpenSite)

        btnRow.addStretch()
        cLayout.addLayout(btnRow)
        layout.addWidget(card)

        # Table Container
        tc = QFrame()
        tc.setStyleSheet("background-color: #0b131f; border: 1px solid #1c324b; border-radius: 12px; padding: 12px;")
        tl = QVBoxLayout(tc)
        tl.setSpacing(8)

        th = QHBoxLayout()
        tLbl = QLabel(self.hall_title.upper())
        tLbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        tLbl.setStyleSheet(f"color: {self.accent}; letter-spacing: 1px;")
        th.addWidget(tLbl)
        th.addStretch()

        self.btnFetchWeb = QPushButton("🌐 Baixar do Site")
        self.btnFetchWeb.setObjectName("BtnSecondary")
        self.btnFetchWeb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnFetchWeb.clicked.connect(self.onFetchFromWeb)
        th.addWidget(self.btnFetchWeb)

        self.btnResync = QPushButton("🔄 Atualizar Biblioteca")
        self.btnResync.setObjectName("BtnSecondary")
        self.btnResync.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnResync.clicked.connect(self.onResync)
        th.addWidget(self.btnResync)

        self.searchBox = QLineEdit()
        self.searchBox.setPlaceholderText("🔍 Filtrar por título ou ano...")
        self.searchBox.setFixedWidth(240)
        self.searchBox.textChanged.connect(lambda: self.refreshTable())
        th.addWidget(self.searchBox)
        tl.addLayout(th)

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["Ano", "Rank", "Nota / Pos.", "Título", "No Seu PC?"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self.onTableDoubleClicked)
        tl.addWidget(self.table, 1)

        layout.addWidget(tc, 1)

    def _populate_years(self):
        curr = self.comboYear.currentData()
        self.comboYear.blockSignals(True)
        self.comboYear.clear()
        self.comboYear.addItem("Todos os Baixados", None)
        if self.allow_all_time:
            self.comboYear.addItem("Top 250 Geral", 0)
        current_year = datetime.date.today().year
        years = set(range(current_year, 2014, -1))
        try:
            with closing(opencon()) as conn:
                for y in get_hall_years(conn, self.source_key):
                    if y > 0:
                        years.add(y)
        except Exception:
            pass
        for y in sorted(years, reverse=True):
            self.comboYear.addItem(str(y), y)
        if curr is not None:
            idx = self.comboYear.findData(curr)
            if idx >= 0:
                self.comboYear.setCurrentIndex(idx)
        self.comboYear.blockSignals(False)

    def onFetchFromWeb(self):
        selected = self.comboYear.currentData()
        if selected is None:
            selected = 0 if self.allow_all_time else 2024
        get_sound_manager().play("click")
        self.btnFetchWeb.setEnabled(False)
        label = "Geral" if selected == 0 else str(selected)
        self.btnFetchWeb.setText(f"⏳ Baixando {label}...")

        def _worker():
            try:
                installed = list(getInstalledGamesSet()) or list(getattr(self.dashboard, 'content', []))
                with closing(opencon()) as conn:
                    res = sync_hall_from_web(conn, self.source_key, selected, installed)
                res["selected"] = selected
                res["label"] = label
                self.fetchFinished.emit(res)
            except Exception as e:
                self.fetchFinished.emit({"success": False, "selected": selected, "label": label, "error": str(e)})

        threading.Thread(target=_worker, daemon=True).start()

    def _onFetchFinished(self, res: dict):
        self.btnFetchWeb.setEnabled(True)
        self.btnFetchWeb.setText("🌐 Baixar do Site")
        selected = res.get("selected")
        label = res.get("label", "")
        if not res.get("success"):
            msg = res.get("error") or f"Não foi possível baixar os dados ({label}) agora."
            QMessageBox.warning(self, self.hall_title, msg)
            return
        self._populate_years()
        idx = self.comboYear.findData(selected)
        if idx >= 0:
            self.comboYear.setCurrentIndex(idx)
        self.refreshTable()
        self.onReroll(initial=True)
        QMessageBox.information(
            self, f"{self.hall_title} Atualizado",
            f"Dados ({label}) baixados com sucesso!<br><br>"
            f"• Jogos obtidos: <b>{res['total']}</b><br>"
            f"• Na sua biblioteca: <b>{res['installed']}</b>"
        )

    def onResync(self):
        get_sound_manager().play("click")
        try:
            installed = list(getInstalledGamesSet()) or list(getattr(self.dashboard, 'content', []))
            with closing(opencon()) as conn:
                res = resync_hall_with_library(conn, self.source_key, installed)
            self.refreshTable()
            QMessageBox.information(
                self,
                self.hall_title,
                f"• Total no banco: <b>{res['total']}</b><br>"
                f"• Na sua biblioteca: <b>{res['installed']}</b>"
            )
        except Exception as e:
            QMessageBox.warning(self, "Erro", str(e))

    def onReroll(self, initial=False):
        if not initial:
            get_sound_manager().play("reveal")
        year = self.comboYear.currentData()
        only_inst = self.chkOnlyLibrary.isChecked()
        try:
            with closing(opencon()) as conn:
                game = get_random_hall_game(conn, self.source_key, year=year, only_installed=only_inst)
        except Exception:
            game = None
        if not game:
            if not initial:
                QMessageBox.information(
                    self,
                    self.hall_title,
                    "Nenhum jogo encontrado. Selecione o ano e clique em '🌐 Baixar do Site'."
                )
            return
        self.currentGame = game
        self.updateDisplay(game)

    def updateDisplay(self, game: dict):
        if not game:
            return
        y_str = "Geral" if game['year'] == 0 else str(game['year'])
        self.lblHeaderBadge.setText(f"{self.hall_title.upper()} • {y_str} • #{game['rank']}")
        self.lblScoreBadge.setText(game['score'] or f"#{game['rank']}")
        self.lblTitle.setText(game['title'])
        self.lblMeta.setText(f"{y_str} • {game['extra']}")

        is_inst = game.get('is_installed', False)
        if is_inst:
            self.lblInstalledBadge.setText("✔ NA BIBLIOTECA")
            self.lblInstalledBadge.setStyleSheet("background-color: #059669; color: #ffffff; border-radius: 6px; padding: 4px 10px; font-weight: bold;")
            self.btnPlay.setEnabled(True)
            self.btnPlay.setText("▶  JOGAR")
        else:
            self.lblInstalledBadge.setText("NÃO INSTALADO")
            self.lblInstalledBadge.setStyleSheet("background-color: #2d3748; color: #94a3b8; border-radius: 6px; padding: 4px 10px; font-weight: bold;")
            self.btnPlay.setEnabled(False)
            self.btnPlay.setText("🔒 Não Instalado")

        try:
            lookup = game.get('library_entry') if is_inst and game.get('library_entry') else game['title']
            cfg = getattr(self.dashboard, 'config', None)
            pn_path = getattr(cfg, 'playnitePath', '') if cfg else ''
            pil_img = findGameIcon(lookup, playnitePath=pn_path)
            pil_img = pil_img.convert("RGBA")
            qim = QImage(pil_img.tobytes("raw", "RGBA"), pil_img.size[0], pil_img.size[1], QImage.Format.Format_RGBA8888).copy()
            pix = QPixmap.fromImage(qim).scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.lblCover.setPixmap(pix)
        except Exception as e:
            logger.debug(f"Error rendering cover in {self.source_key}: {e}")

    def onPlay(self):
        if not self.currentGame or not self.currentGame.get('is_installed'):
            return
        target = self.currentGame.get('library_entry') or ""
        if not target.lower().startswith("playnite:"):
            try:
                from aesgard.goty import isGotyInstalledInLibrary
                pn_games = [g for g in getInstalledGamesSet() if str(g).lower().startswith("playnite:")]
                ok, pn_entry = isGotyInstalledInLibrary(self.currentGame.get('title', ''), pn_games)
                if ok and pn_entry:
                    target = pn_entry
            except Exception:
                pass
        if target:
            if hasattr(self.dashboard, 'startGameplaySession'):
                self.dashboard.startGameplaySession(target)
            executeGame(target, getattr(self.dashboard, 'steamOwnedGames', []))
            if hasattr(self.dashboard, 'refreshStats'):
                self.dashboard.refreshStats()
            if hasattr(self.dashboard, 'refreshTable'):
                self.dashboard.refreshTable()

    def onOpenIntel(self):
        if not self.currentGame:
            return
        GameIntelDialog(self.currentGame['title'], coverPixmap=self.lblCover.pixmap(), parent=self).exec()

    def refreshTable(self):
        year = self.comboYear.currentData()
        only_inst = self.chkOnlyLibrary.isChecked()
        query = self.searchBox.text().strip().lower()
        try:
            with closing(opencon()) as conn:
                games = get_hall_games(conn, self.source_key, year=year, only_installed=only_inst)
        except Exception:
            games = []
        if query:
            games = [g for g in games if query in g['title'].lower() or query in str(g['year'])]

        self.table.setRowCount(len(games))
        for row, g in enumerate(games):
            y_it = QTableWidgetItem("Geral" if g['year'] == 0 else str(g['year']))
            y_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            y_it.setForeground(QColor("#fbbf24"))

            r_it = QTableWidgetItem(f"#{g['rank']}")
            r_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            sc_it = QTableWidgetItem(g['score'] or f"#{g['rank']}")
            sc_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            sc_it.setForeground(QColor(self.accent))
            sc_it.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))

            t_it = QTableWidgetItem(g['title'])
            t_it.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            t_it.setData(Qt.ItemDataRole.UserRole, g)

            i_it = QTableWidgetItem("✔ Sim" if g['is_installed'] else "—")
            i_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            i_it.setForeground(QColor("#10b981" if g['is_installed'] else "#64748b"))

            self.table.setItem(row, 0, y_it)
            self.table.setItem(row, 1, r_it)
            self.table.setItem(row, 2, sc_it)
            self.table.setItem(row, 3, t_it)
            self.table.setItem(row, 4, i_it)

    def onTableDoubleClicked(self, index):
        row = self.table.currentRow()
        if row >= 0:
            it = self.table.item(row, 3)
            if it:
                game = it.data(Qt.ItemDataRole.UserRole)
                if game:
                    self.currentGame = game
                    self.updateDisplay(game)
                    if game.get('is_installed') and game.get('library_entry'):
                        self.onPlay()
