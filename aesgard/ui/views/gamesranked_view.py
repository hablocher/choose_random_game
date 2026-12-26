# -*- coding: utf-8 -*-
"""
GamesRanked View Component for Canino Gaming.
Displays live rankings from gamesranked.app cross-referenced with the user's library.
"""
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
from aesgard.gamesranked import (
    GAMESRANKED_URL, syncGamesRankedFromWeb, resyncGamesRankedWithLibrary,
    getAllGamesRanked, getRandomGamesRanked, getGamesRankedGenres
)
from aesgard.gameutil import executeGame, findGameIcon
from aesgard.intel_dialog import GameIntelDialog
from aesgard.sound import get_sound_manager

logger = logging.getLogger(__name__)


def _score_style(score: float) -> str:
    if score >= 90:
        bg, fg = "#0284c7", "#ffffff"
    elif score >= 75:
        bg, fg = "#0f766e", "#ffffff"
    else:
        bg, fg = "#334155", "#e2ecf5"
    return (
        f"background-color: {bg}; color: {fg}; border-radius: 8px; "
        f"padding: 4px 12px; font-size: 16px; font-weight: 900;"
    )


class GamesRankedView(QWidget):
    """View container for GamesRanked live chart."""
    fetchFinished = pyqtSignal(dict)

    def __init__(self, dashboard, parent=None):
        super().__init__(parent)
        self.dashboard = dashboard
        self.currentGame = None
        self.fetchFinished.connect(self._onFetchFinished)
        self._build_ui()
        self._populate_genres()
        self.refreshTable()
        self.onReroll(initial=True)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # Spotlight Card
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0b1626, stop:1 #16142e);
                border: 1px solid #1e3a52;
                border-radius: 14px;
            }
            QLabel { background: transparent; border: none; }
        """)
        cardLayout = QVBoxLayout(card)
        cardLayout.setContentsMargins(22, 18, 22, 18)
        cardLayout.setSpacing(10)

        topRow = QHBoxLayout()
        self.lblHeaderBadge = QLabel("📈 HALL DO GAMESRANKED • RANKING MULTIPLATAFORMA")
        self.lblHeaderBadge.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self.lblHeaderBadge.setStyleSheet("color: #38bdf8; letter-spacing: 1px;")
        topRow.addWidget(self.lblHeaderBadge)
        topRow.addStretch()

        self.lblScoreBadge = QLabel("--")
        self.lblScoreBadge.setStyleSheet(_score_style(90))
        topRow.addWidget(self.lblScoreBadge)

        self.lblInstalledBadge = QLabel("NÃO INSTALADO")
        self.lblInstalledBadge.setObjectName("PlatformBadge")
        topRow.addWidget(self.lblInstalledBadge)
        cardLayout.addLayout(topRow)

        contentRow = QHBoxLayout()
        contentRow.setSpacing(20)

        imgFrame = QFrame()
        imgFrame.setStyleSheet("background-color: #080d14; border: 1px solid #1c324b; border-radius: 12px;")
        imgLayout = QVBoxLayout(imgFrame)
        imgLayout.setContentsMargins(6, 6, 6, 6)
        self.lblCover = QLabel()
        self.lblCover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblCover.setFixedSize(160, 160)
        imgLayout.addWidget(self.lblCover, 0, Qt.AlignmentFlag.AlignCenter)
        contentRow.addWidget(imgFrame, 0, Qt.AlignmentFlag.AlignTop)

        detailsCol = QVBoxLayout()
        detailsCol.setSpacing(6)
        self.lblTitle = QLabel("Clique em '🌐 Baixar do Site' para carregar o ranking")
        self.lblTitle.setFont(QFont("Segoe UI", 19, QFont.Weight.Bold))
        self.lblTitle.setStyleSheet("color: #ffffff;")
        self.lblTitle.setWordWrap(True)
        detailsCol.addWidget(self.lblTitle)

        self.lblMeta = QLabel("")
        self.lblMeta.setStyleSheet("color: #7dd3fc; font-size: 13px; font-weight: bold;")
        detailsCol.addWidget(self.lblMeta)

        hint = QLabel("💡 Ranking ao vivo do gamesranked.app (Steam, GOG, itch.io, etc.). Jogos encontrados na sua biblioteca iniciam pelo Playnite quando disponível.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #94a3b8; font-size: 11px; font-style: italic;")
        detailsCol.addWidget(hint)
        detailsCol.addStretch()

        contentRow.addLayout(detailsCol, 1)
        cardLayout.addLayout(contentRow)

        btnRow = QHBoxLayout()
        btnRow.setSpacing(10)

        self.comboGenre = QComboBox()
        self.comboGenre.setMinimumWidth(150)
        self.comboGenre.currentIndexChanged.connect(lambda: self.refreshTable())
        btnRow.addWidget(self.comboGenre)

        self.chkOnlyLibrary = QCheckBox("✔ Só na minha biblioteca")
        self.chkOnlyLibrary.setChecked(True)
        self.chkOnlyLibrary.setStyleSheet("color: #7dd3fc; font-weight: bold; font-size: 11px;")
        self.chkOnlyLibrary.toggled.connect(lambda: self.refreshTable())
        btnRow.addWidget(self.chkOnlyLibrary)

        self.btnReroll = QPushButton("🎲 Sortear Ranked")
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

        self.btnOpenSite = QPushButton("🌐 GamesRanked")
        self.btnOpenSite.setObjectName("BtnSecondary")
        self.btnOpenSite.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnOpenSite.clicked.connect(lambda: webbrowser.open(GAMESRANKED_URL))
        btnRow.addWidget(self.btnOpenSite)

        btnRow.addStretch()
        cardLayout.addLayout(btnRow)
        layout.addWidget(card)

        # Lower Table
        tableContainer = QFrame()
        tableContainer.setStyleSheet("background-color: #0b131f; border: 1px solid #1c324b; border-radius: 12px; padding: 12px;")
        tLayout = QVBoxLayout(tableContainer)
        tLayout.setSpacing(8)

        tHeader = QHBoxLayout()
        tTitle = QLabel("📈 HALL DO GAMESRANKED")
        tTitle.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        tTitle.setStyleSheet("color: #38bdf8; letter-spacing: 1px;")
        tHeader.addWidget(tTitle)
        tHeader.addStretch()

        self.btnFetchWeb = QPushButton("🌐 Baixar do Site")
        self.btnFetchWeb.setObjectName("BtnSecondary")
        self.btnFetchWeb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnFetchWeb.clicked.connect(self.onFetchFromWeb)
        tHeader.addWidget(self.btnFetchWeb)

        self.btnResync = QPushButton("🔄 Atualizar Biblioteca")
        self.btnResync.setObjectName("BtnSecondary")
        self.btnResync.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnResync.clicked.connect(self.onResync)
        tHeader.addWidget(self.btnResync)

        self.searchBox = QLineEdit()
        self.searchBox.setPlaceholderText("🔍 Filtrar por título, estúdio ou gênero...")
        self.searchBox.setFixedWidth(260)
        self.searchBox.textChanged.connect(lambda: self.refreshTable())
        tHeader.addWidget(self.searchBox)
        tLayout.addLayout(tHeader)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["Rank", "Nota", "Rating", "Título", "Estúdio", "Gênero", "No Seu PC?"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self.onTableDoubleClicked)
        tLayout.addWidget(self.table, 1)

        layout.addWidget(tableContainer, 1)

    def _populate_genres(self):
        current = self.comboGenre.currentData()
        self.comboGenre.blockSignals(True)
        self.comboGenre.clear()
        self.comboGenre.addItem("Todos os Gêneros", None)
        try:
            with closing(opencon()) as conn:
                for g in getGamesRankedGenres(conn):
                    self.comboGenre.addItem(g, g)
        except Exception:
            pass
        if current:
            idx = self.comboGenre.findData(current)
            if idx >= 0:
                self.comboGenre.setCurrentIndex(idx)
        self.comboGenre.blockSignals(False)

    def onFetchFromWeb(self):
        get_sound_manager().play("click")
        self.btnFetchWeb.setEnabled(False)
        self.btnFetchWeb.setText("⏳ Baixando...")

        def _worker():
            try:
                installed = list(getInstalledGamesSet()) or list(getattr(self.dashboard, 'content', []))
                with closing(opencon()) as conn:
                    res = syncGamesRankedFromWeb(conn, installed, limit=200)
                self.fetchFinished.emit(res)
            except Exception as e:
                self.fetchFinished.emit({"success": False, "error": str(e)})

        threading.Thread(target=_worker, daemon=True).start()

    def _onFetchFinished(self, res: dict):
        self.btnFetchWeb.setEnabled(True)
        self.btnFetchWeb.setText("🌐 Baixar do Site")
        if not res.get("success"):
            msg = res.get("error") or "Não foi possível obter os dados do gamesranked.app agora."
            QMessageBox.warning(self, "GamesRanked", msg)
            return
        self._populate_genres()
        self.refreshTable()
        self.onReroll(initial=True)
        QMessageBox.information(
            self, "GamesRanked Atualizado",
            f"Ranking baixado de gamesranked.app!<br><br>"
            f"• Jogos obtidos: <b>{res['total']}</b><br>"
            f"• Encontrados na sua biblioteca: <b>{res['installed']}</b>"
        )

    def onResync(self):
        get_sound_manager().play("click")
        try:
            installed = list(getInstalledGamesSet()) or list(getattr(self.dashboard, 'content', []))
            with closing(opencon()) as conn:
                res = resyncGamesRankedWithLibrary(conn, installed)
            self.refreshTable()
            QMessageBox.information(
                self,
                "GamesRanked Atualizado",
                f"• Total no banco: <b>{res['total']}</b><br>"
                f"• Na sua biblioteca: <b>{res['installed']}</b>"
            )
        except Exception as e:
            QMessageBox.warning(self, "Erro", str(e))

    def onReroll(self, initial=False):
        if not initial:
            get_sound_manager().play("reveal")
        genre = self.comboGenre.currentData()
        only_inst = self.chkOnlyLibrary.isChecked()
        try:
            with closing(opencon()) as conn:
                game = getRandomGamesRanked(conn, genre=genre, only_installed=only_inst)
        except Exception:
            game = None
        if not game:
            if not initial:
                QMessageBox.information(
                    self,
                    "GamesRanked",
                    "Nenhum jogo encontrado. Clique em '🌐 Baixar do Site' para carregar o ranking."
                )
            return
        self.currentGame = game
        self.updateDisplay(game)

    def updateDisplay(self, game: dict):
        if not game:
            return
        self.lblHeaderBadge.setText(f"📈 HALL DO GAMESRANKED • #{game['rank']}")
        self.lblScoreBadge.setText(f"{game['score']:.1f}")
        self.lblScoreBadge.setStyleSheet(_score_style(game['score']))
        self.lblTitle.setText(game['title'])
        meta_parts = [p for p in (game['developer'], game['genre'], game['rating'], game['platforms']) if p]
        self.lblMeta.setText(" • ".join(meta_parts))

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
            logger.debug(f"Error rendering GamesRanked cover: {e}")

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
        genre = self.comboGenre.currentData()
        only_inst = self.chkOnlyLibrary.isChecked()
        query = self.searchBox.text().strip().lower()
        try:
            with closing(opencon()) as conn:
                games = getAllGamesRanked(conn, genre=genre, only_installed=only_inst)
        except Exception:
            games = []
        if query:
            games = [
                g for g in games
                if query in g['title'].lower() or query in g['developer'].lower() or query in g['genre'].lower()
            ]

        self.table.setRowCount(len(games))
        for row, g in enumerate(games):
            r_it = QTableWidgetItem(f"#{g['rank']}")
            r_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            r_it.setForeground(QColor("#fbbf24"))

            sc_it = QTableWidgetItem(f"{g['score']:.1f}")
            sc_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            sc_it.setForeground(QColor("#38bdf8"))
            sc_it.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))

            rt_it = QTableWidgetItem(g['rating'])
            rt_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            t_it = QTableWidgetItem(g['title'])
            t_it.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            t_it.setData(Qt.ItemDataRole.UserRole, g)

            d_it = QTableWidgetItem(g['developer'])
            g_it = QTableWidgetItem(g['genre'])

            i_it = QTableWidgetItem("✔ Sim" if g['is_installed'] else "—")
            i_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            i_it.setForeground(QColor("#10b981" if g['is_installed'] else "#64748b"))

            self.table.setItem(row, 0, r_it)
            self.table.setItem(row, 1, sc_it)
            self.table.setItem(row, 2, rt_it)
            self.table.setItem(row, 3, t_it)
            self.table.setItem(row, 4, d_it)
            self.table.setItem(row, 5, g_it)
            self.table.setItem(row, 6, i_it)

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
