# -*- coding: utf-8 -*-
"""
Hall of Metacritic View Component for Canino Gaming.
Allows drawing from the Top 10 Metacritic games of each year present in the user's library.
"""
import logging
import threading
import webbrowser
from contextlib import closing
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QComboBox,
    QCheckBox, QDialog, QFormLayout, QSpinBox, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap, QImage, QColor

from aesgard.database import opencon, getInstalledGamesSet
from aesgard.metacritic import (
    initMetacriticDatabase, resyncMetacriticWithLibrary, upsertMetacriticGame,
    fetchMetacriticTop10FromWeb, getAllMetacriticGames, getRandomMetacriticGame, getMetacriticYears
)
from aesgard.gameutil import executeGame, findGameIcon
from aesgard.intel_dialog import GameIntelDialog
from aesgard.sound import get_sound_manager

logger = logging.getLogger(__name__)


def _score_style(score: int) -> str:
    if score >= 90:
        bg, fg = "#059669", "#ffffff"
    elif score >= 75:
        bg, fg = "#d97706", "#0e0903"
    else:
        bg, fg = "#b91c1c", "#ffffff"
    return (
        f"background-color: {bg}; color: {fg}; border-radius: 8px; "
        f"padding: 4px 12px; font-size: 16px; font-weight: 900;"
    )


class MetacriticView(QWidget):
    """View container for Hall of Metacritic (Top 10 por ano na biblioteca)."""
    fetchFinished = pyqtSignal(dict)

    def __init__(self, dashboard, parent=None):
        super().__init__(parent)
        self.dashboard = dashboard
        self.currentGame = None
        self.fetchFinished.connect(self._onFetchFinished)
        self._ensure_seeded()
        self._build_ui()
        self._populate_years()
        self.refreshTable()
        self.onReroll(initial=True)

    def _ensure_seeded(self):
        try:
            installed = list(getInstalledGamesSet()) or list(getattr(self.dashboard, 'content', []))
            with closing(opencon()) as conn:
                if not getAllMetacriticGames(conn):
                    initMetacriticDatabase(conn, userGamesList=installed)
        except Exception as e:
            logger.debug(f"Metacritic init skipped: {e}")

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # Upper Spotlight Card
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0b1626, stop:1 #0d1f18);
                border: 1px solid #1e3a52;
                border-radius: 14px;
            }
            QLabel { background: transparent; border: none; }
        """)
        cardLayout = QVBoxLayout(card)
        cardLayout.setContentsMargins(22, 18, 22, 18)
        cardLayout.setSpacing(10)

        topRow = QHBoxLayout()
        self.lblHeaderBadge = QLabel("⭐ HALL OF METACRITIC • TOP 10 POR ANO")
        self.lblHeaderBadge.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self.lblHeaderBadge.setStyleSheet("color: #34d399; letter-spacing: 1px;")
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
        self.lblTitle = QLabel("Selecione ou sorteie um jogo")
        self.lblTitle.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        self.lblTitle.setStyleSheet("color: #ffffff;")
        self.lblTitle.setWordWrap(True)
        detailsCol.addWidget(self.lblTitle)

        self.lblMeta = QLabel("")
        self.lblMeta.setStyleSheet("color: #fbbf24; font-size: 13px; font-weight: bold;")
        detailsCol.addWidget(self.lblMeta)

        hint = QLabel("💡 Sorteie entre os 10 melhores jogos do Metacritic de cada ano presentes na sua biblioteca (inicia sempre pelo Playnite quando disponível).")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #94a3b8; font-size: 11px; font-style: italic;")
        detailsCol.addWidget(hint)
        detailsCol.addStretch()

        contentRow.addLayout(detailsCol, 1)
        cardLayout.addLayout(contentRow)

        # Controls Row
        btnRow = QHBoxLayout()
        btnRow.setSpacing(10)

        self.comboYear = QComboBox()
        self.comboYear.setMinimumWidth(130)
        self.comboYear.currentIndexChanged.connect(lambda: self.refreshTable())
        btnRow.addWidget(self.comboYear)

        self.chkOnlyLibrary = QCheckBox("✔ Só na minha biblioteca")
        self.chkOnlyLibrary.setChecked(True)
        self.chkOnlyLibrary.setStyleSheet("color: #7dd3fc; font-weight: bold; font-size: 11px;")
        self.chkOnlyLibrary.toggled.connect(lambda: self.refreshTable())
        btnRow.addWidget(self.chkOnlyLibrary)

        self.btnReroll = QPushButton("🎲 Sortear Top 10")
        self.btnReroll.setObjectName("BtnReroll")
        self.btnReroll.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnReroll.clicked.connect(lambda: self.onReroll(initial=False))
        btnRow.addWidget(self.btnReroll)

        self.btnPlay = QPushButton("▶  JOGAR")
        self.btnPlay.setObjectName("BtnPlay")
        self.btnPlay.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnPlay.clicked.connect(self.onPlay)
        btnRow.addWidget(self.btnPlay)

        self.btnIntel = QPushButton("ℹ️ Guia & Análises")
        self.btnIntel.setObjectName("BtnSecondary")
        self.btnIntel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnIntel.clicked.connect(self.onOpenIntel)
        btnRow.addWidget(self.btnIntel)

        self.btnOpenMc = QPushButton("🌐 Metacritic")
        self.btnOpenMc.setObjectName("BtnSecondary")
        self.btnOpenMc.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnOpenMc.clicked.connect(self.onOpenMetacriticWeb)
        btnRow.addWidget(self.btnOpenMc)

        btnRow.addStretch()
        cardLayout.addLayout(btnRow)
        layout.addWidget(card)

        # Lower Table
        tableContainer = QFrame()
        tableContainer.setStyleSheet("background-color: #0b131f; border: 1px solid #1c324b; border-radius: 12px; padding: 12px;")
        tLayout = QVBoxLayout(tableContainer)
        tLayout.setSpacing(8)

        tHeader = QHBoxLayout()
        tTitle = QLabel("🏅 RANKING METACRITIC — TOP 10 POR ANO")
        tTitle.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        tTitle.setStyleSheet("color: #34d399; letter-spacing: 1px;")
        tHeader.addWidget(tTitle)
        tHeader.addStretch()

        self.btnFetchWeb = QPushButton("🌐 Baixar do Site")
        self.btnFetchWeb.setObjectName("BtnSecondary")
        self.btnFetchWeb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnFetchWeb.setToolTip("Baixa o Top 10 do ano selecionado diretamente do site metacritic.com")
        self.btnFetchWeb.clicked.connect(self.onFetchFromWeb)
        tHeader.addWidget(self.btnFetchWeb)

        self.btnResync = QPushButton("🔄 Atualizar Biblioteca")
        self.btnResync.setObjectName("BtnSecondary")
        self.btnResync.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnResync.clicked.connect(self.onResync)
        tHeader.addWidget(self.btnResync)

        self.btnAdd = QPushButton("➕ Adicionar Jogo")
        self.btnAdd.setObjectName("BtnSecondary")
        self.btnAdd.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnAdd.clicked.connect(self.onAddDialog)
        tHeader.addWidget(self.btnAdd)

        self.searchBox = QLineEdit()
        self.searchBox.setPlaceholderText("🔍 Filtrar por título, ano ou estúdio...")
        self.searchBox.setFixedWidth(260)
        self.searchBox.textChanged.connect(lambda: self.refreshTable())
        tHeader.addWidget(self.searchBox)
        tLayout.addLayout(tHeader)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["Ano", "Rank", "Nota", "Título", "Estúdio", "Gênero", "No Seu PC?"])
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

    def _populate_years(self):
        current = self.comboYear.currentData()
        self.comboYear.blockSignals(True)
        self.comboYear.clear()
        self.comboYear.addItem("Todos os Anos", None)
        try:
            with closing(opencon()) as conn:
                for y in getMetacriticYears(conn):
                    self.comboYear.addItem(str(y), y)
        except Exception:
            pass
        if current is not None:
            idx = self.comboYear.findData(current)
            if idx >= 0:
                self.comboYear.setCurrentIndex(idx)
        self.comboYear.blockSignals(False)

    def _selected_year(self):
        return self.comboYear.currentData()

    def onReroll(self, initial=False):
        if not initial:
            get_sound_manager().play("reveal")
        year = self._selected_year()
        only_inst = self.chkOnlyLibrary.isChecked()
        try:
            with closing(opencon()) as conn:
                game = getRandomMetacriticGame(conn, year=year, only_installed=only_inst)
        except Exception as e:
            logger.debug(f"Error drawing Metacritic game: {e}")
            game = None
        if not game:
            if not initial:
                QMessageBox.information(
                    self,
                    "Hall of Metacritic",
                    "Nenhum jogo encontrado na sua biblioteca para o filtro de ano selecionado."
                )
            return
        self.currentGame = game
        self.updateDisplay(game)

    def updateDisplay(self, game: dict):
        if not game:
            return
        self.lblHeaderBadge.setText(f"⭐ HALL OF METACRITIC • {game['year']} • #{game['rank']}")
        self.lblScoreBadge.setText(str(game['score']))
        self.lblScoreBadge.setStyleSheet(_score_style(int(game['score'] or 0)))
        self.lblTitle.setText(game['title'])
        self.lblMeta.setText(f"{game['developer']} • {game['genre']} • {game['platform']}")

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
            logger.debug(f"Error rendering Metacritic cover: {e}")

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

    def onOpenMetacriticWeb(self):
        if not self.currentGame:
            return
        import urllib.parse
        q = urllib.parse.quote(self.currentGame['title'])
        webbrowser.open(f"https://www.metacritic.com/search/{q}/?page=1&category=13")

    def onFetchFromWeb(self):
        import datetime
        year = self._selected_year() or datetime.date.today().year
        get_sound_manager().play("click")
        self.btnFetchWeb.setEnabled(False)
        self.btnFetchWeb.setText(f"⏳ Baixando {year}...")

        def _worker():
            try:
                items = fetchMetacriticTop10FromWeb(year)
                if not items:
                    self.fetchFinished.emit({"success": False, "year": year, "empty": True})
                    return
                installed = list(getInstalledGamesSet()) or list(getattr(self.dashboard, 'content', []))
                matched = 0
                with closing(opencon()) as conn:
                    for item in items:
                        is_inst, _ = upsertMetacriticGame(conn, item, installed)
                        if is_inst:
                            matched += 1
                self.fetchFinished.emit({"success": True, "year": year, "total": len(items), "matched": matched})
            except Exception as e:
                self.fetchFinished.emit({"success": False, "year": year, "error": str(e)})

        threading.Thread(target=_worker, daemon=True).start()

    def _onFetchFinished(self, res: dict):
        self.btnFetchWeb.setEnabled(True)
        self.btnFetchWeb.setText("🌐 Baixar do Site")
        year = res.get("year")
        if not res.get("success"):
            if res.get("empty"):
                QMessageBox.warning(
                    self, "Metacritic",
                    f"Não foi possível obter o Top 10 de <b>{year}</b> do site metacritic.com agora.\n"
                    f"Tente novamente mais tarde ou adicione manualmente."
                )
            else:
                QMessageBox.warning(self, "Erro ao Baixar do Metacritic", res.get("error", ""))
            return
        self._populate_years()
        idx = self.comboYear.findData(year)
        if idx >= 0:
            self.comboYear.setCurrentIndex(idx)
        self.refreshTable()
        QMessageBox.information(
            self, "Metacritic Atualizado",
            f"Top 10 de <b>{year}</b> baixado diretamente do metacritic.com!<br><br>"
            f"• Jogos obtidos: <b>{res['total']}</b><br>"
            f"• Encontrados na sua biblioteca: <b>{res['matched']}</b>"
        )

    def onResync(self):
        get_sound_manager().play("click")
        try:
            installed = list(getInstalledGamesSet()) or list(getattr(self.dashboard, 'content', []))
            with closing(opencon()) as conn:
                res = resyncMetacriticWithLibrary(conn, installed)
            self._populate_years()
            self.refreshTable()
            QMessageBox.information(
                self,
                "Metacritic Atualizado",
                f"Ranking sincronizado com sua biblioteca!<br><br>"
                f"• Total de jogos: <b>{res['total']}</b><br>"
                f"• Encontrados na sua biblioteca: <b>{res['installed']}</b>"
            )
        except Exception as e:
            QMessageBox.warning(self, "Erro", str(e))

    def onAddDialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Adicionar / Atualizar Jogo no Metacritic")
        dlg.setMinimumWidth(440)
        dlg.setStyleSheet("QDialog { background-color: #0b131f; color: #e2ecf5; }")
        form = QFormLayout(dlg)
        form.setContentsMargins(18, 18, 18, 18)
        form.setSpacing(10)

        spinYear = QSpinBox()
        spinYear.setRange(1980, 2100)
        spinYear.setValue(2025)
        spinRank = QSpinBox()
        spinRank.setRange(1, 10)
        spinRank.setValue(1)
        spinScore = QSpinBox()
        spinScore.setRange(0, 100)
        spinScore.setValue(92)
        editTitle = QLineEdit()
        editDev = QLineEdit()
        editGenre = QLineEdit()
        editPlat = QLineEdit()

        form.addRow("Ano:", spinYear)
        form.addRow("Posição (1-10):", spinRank)
        form.addRow("Nota Metacritic:", spinScore)
        form.addRow("Título *:", editTitle)
        form.addRow("Estúdio:", editDev)
        form.addRow("Gênero:", editGenre)
        form.addRow("Plataforma:", editPlat)

        btns = QHBoxLayout()
        btns.addStretch()
        btnCancel = QPushButton("Cancelar")
        btnCancel.setObjectName("BtnSecondary")
        btnCancel.clicked.connect(dlg.reject)
        btnSave = QPushButton("💾 Salvar")
        btnSave.setObjectName("BtnPlay")
        btnSave.clicked.connect(dlg.accept)
        btns.addWidget(btnCancel)
        btns.addWidget(btnSave)
        form.addRow(btns)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        title = editTitle.text().strip()
        if not title:
            QMessageBox.warning(self, "Campo Obrigatório", "Informe o título do jogo.")
            return
        try:
            installed = list(getInstalledGamesSet()) or list(getattr(self.dashboard, 'content', []))
            with closing(opencon()) as conn:
                is_inst, _ = upsertMetacriticGame(conn, {
                    "year": spinYear.value(),
                    "rank": spinRank.value(),
                    "score": spinScore.value(),
                    "title": title,
                    "developer": editDev.text().strip(),
                    "genre": editGenre.text().strip(),
                    "platform": editPlat.text().strip(),
                }, installed)
            self._populate_years()
            self.refreshTable()
            QMessageBox.information(
                self, "Salvo",
                f"<b>{title}</b> ({spinYear.value()}) salvo!\n\n"
                + ("✔ Encontrado na sua biblioteca!" if is_inst else "Não encontrado instalado no momento.")
            )
        except Exception as e:
            QMessageBox.warning(self, "Erro", str(e))

    def refreshTable(self):
        year = self._selected_year()
        only_inst = self.chkOnlyLibrary.isChecked()
        query = self.searchBox.text().strip().lower()
        try:
            with closing(opencon()) as conn:
                games = getAllMetacriticGames(conn, year=year, only_installed=only_inst)
        except Exception:
            games = []
        if query:
            games = [
                g for g in games
                if query in g['title'].lower() or query in str(g['year']) or query in g['developer'].lower()
            ]

        self.table.setRowCount(len(games))
        for row, g in enumerate(games):
            y_it = QTableWidgetItem(str(g['year']))
            y_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            y_it.setForeground(QColor("#fbbf24"))

            r_it = QTableWidgetItem(f"#{g['rank']}")
            r_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            sc_it = QTableWidgetItem(str(g['score']))
            sc_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            sc_it.setForeground(QColor("#34d399" if g['score'] >= 90 else "#fbbf24"))
            sc_it.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))

            t_it = QTableWidgetItem(g['title'])
            t_it.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            t_it.setData(Qt.ItemDataRole.UserRole, g)

            d_it = QTableWidgetItem(g['developer'])
            g_it = QTableWidgetItem(g['genre'])

            i_it = QTableWidgetItem("✔ Sim" if g['is_installed'] else "—")
            i_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            i_it.setForeground(QColor("#10b981" if g['is_installed'] else "#64748b"))

            self.table.setItem(row, 0, y_it)
            self.table.setItem(row, 1, r_it)
            self.table.setItem(row, 2, sc_it)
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
