# -*- coding: utf-8 -*-
"""
Database Browser (Biblioteca do Território) Component for Canino Gaming.
Features real-time search, status filtering, table sorting, right-click context menu, and direct launch.
"""
import logging
import threading
from PyQt6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QMessageBox, QMenu
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QPixmap, QImage

from aesgard.database import (
    getGamesList, countGamesList, getSourceSummary, findGameInfo, setFavorite, setFinished,
    softDeleteGames, restoreGames, hardDeleteGames, cleanDeletedWithoutHistory
)
from aesgard.ui import formatDisplayName, detectPlatform, getPlatformColor
from aesgard.gameutil import executeGame, installGame, openGameFolder, findGameIcon
from aesgard.intel_dialog import GameIntelDialog

logger = logging.getLogger(__name__)


class DatabaseBrowserWidget(QFrame):
    """Component for browsing, searching, filtering, and managing active & logically removed games."""
    previewCoverReady = pyqtSignal(int, object)

    def __init__(self, dashboard, parent=None):
        super().__init__(parent)
        self.dashboard = dashboard
        self._pageSize = 300
        self._currentLimit = self._pageSize
        self._totalMatching = 0
        self._previewSeq = 0
        self._searchTimer = QTimer(self)
        self._searchTimer.setSingleShot(True)
        self._searchTimer.setInterval(200)
        self._searchTimer.timeout.connect(self._resetAndRefresh)
        self.previewCoverReady.connect(self._onPreviewCoverReady)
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
        self.searchBox.setFixedWidth(210)
        self.searchBox.textChanged.connect(self.onSearchChanged)
        topRow.addWidget(self.searchBox)

        # Source Dropdown
        self.sourceCombo = QComboBox()
        self.sourceCombo.addItems(["Todas as Fontes", "Playnite", "eXoDOS", "Atalhos", "Local"])
        self.sourceCombo.currentIndexChanged.connect(self.onFilterChanged)
        topRow.addWidget(self.sourceCombo)

        # Status Filter Dropdown
        self.filterCombo = QComboBox()
        self.filterCombo.addItems([
            "Todos",
            "Instalados",
            "Backlog Acionável",
            "Jogando Agora",
            "Pausados",
            "Dropados",
            "Não Instalados",
            "Não Jogados",
            "Zerados",
            "Favoritos",
            "🗑️ Removidos"
        ])
        self.filterCombo.currentIndexChanged.connect(self.onFilterChanged)
        topRow.addWidget(self.filterCombo)

        layout.addLayout(topRow)

        # 1.5 Per-source summary pills (clickable quick filters)
        self.sourceSummaryRow = QHBoxLayout()
        self.sourceSummaryRow.setSpacing(6)
        self._sourceSummaryButtons = []
        layout.addLayout(self.sourceSummaryRow)

        # 2. Table Widget
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "Título do Jogo", "Fonte", "Plataforma", "Instalado", "Vezes", "Nota", "Último Acesso", "Status / Remoção"
        ])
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
        for col_idx in range(1, 8):
            header.setSectionResizeMode(col_idx, QHeaderView.ResizeMode.Interactive)

        self.table.setColumnWidth(1, 78)
        self.table.setColumnWidth(2, 125)
        self.table.setColumnWidth(3, 76)
        self.table.setColumnWidth(4, 58)
        self.table.setColumnWidth(5, 76)
        self.table.setColumnWidth(6, 120)
        self.table.setColumnWidth(7, 150)
        self.table.verticalHeader().setDefaultSectionSize(34)

        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.onTableDoubleClicked)
        self.table.itemSelectionChanged.connect(self.onTableSelectionChanged)

        # Right-Click Context Menu
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.onTableContextMenu)

        layout.addWidget(self.table, 1)

        # 2.5 Compact selected-game cover preview strip
        self.previewStrip = QFrame()
        self.previewStrip.setStyleSheet(
            "QFrame { background-color: #09101a; border: 1px solid #1c324b; border-radius: 10px; padding: 6px 10px; }"
        )
        pv_l = QHBoxLayout(self.previewStrip)
        pv_l.setContentsMargins(6, 4, 6, 4)
        pv_l.setSpacing(12)
        self.lblPreviewCover = QLabel()
        self.lblPreviewCover.setFixedSize(56, 56)
        self.lblPreviewCover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblPreviewCover.setStyleSheet("background-color: #060c16; border: 1px solid #1f354e; border-radius: 6px;")
        pv_l.addWidget(self.lblPreviewCover)
        pv_text = QVBoxLayout()
        pv_text.setSpacing(2)
        self.lblPreviewTitle = QLabel("Selecione um jogo para ver a capa")
        self.lblPreviewTitle.setStyleSheet("color: #f0f6fc; font-weight: bold; font-size: 12px;")
        self.lblPreviewMeta = QLabel("")
        self.lblPreviewMeta.setStyleSheet("color: #7dd3fc; font-size: 11px;")
        pv_text.addWidget(self.lblPreviewTitle)
        pv_text.addWidget(self.lblPreviewMeta)
        pv_l.addLayout(pv_text, 1)
        layout.addWidget(self.previewStrip)

        # 3. Bottom Actions
        botRow = QHBoxLayout()
        botRow.setSpacing(8)
        self.hintLabel = QLabel("💡 Duplo clique para jogar • Botão direito para opções (Ctrl/Shift para seleção múltipla)")
        self.hintLabel.setStyleSheet("color: #64748b; font-size: 11px;")
        botRow.addWidget(self.hintLabel)
        botRow.addStretch()

        # Buttons for Removidos (Soft-Deleted) view
        self.btnRestoreSelected = QPushButton("↩ Restaurar")
        self.btnRestoreSelected.setObjectName("BtnSecondary")
        self.btnRestoreSelected.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnRestoreSelected.clicked.connect(self.onRestoreSelected)
        self.btnRestoreSelected.hide()
        botRow.addWidget(self.btnRestoreSelected)

        self.btnHardDeleteSelected = QPushButton("🔥 Excluir Fisicamente")
        self.btnHardDeleteSelected.setObjectName("BtnSecondary")
        self.btnHardDeleteSelected.setStyleSheet("color: #fca5a5; border-color: #b91c1c;")
        self.btnHardDeleteSelected.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnHardDeleteSelected.clicked.connect(self.onHardDeleteSelected)
        self.btnHardDeleteSelected.hide()
        botRow.addWidget(self.btnHardDeleteSelected)

        self.btnCleanNoHistory = QPushButton("🧹 Limpar sem Histórico")
        self.btnCleanNoHistory.setObjectName("BtnSecondary")
        self.btnCleanNoHistory.setStyleSheet("color: #fde68a; border-color: #b45309;")
        self.btnCleanNoHistory.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnCleanNoHistory.setToolTip("Exclui fisicamente apenas jogos removidos logicamente que nunca foram jogados, zerados ou favoritados")
        self.btnCleanNoHistory.clicked.connect(self.onCleanDeletedNoHistory)
        self.btnCleanNoHistory.hide()
        botRow.addWidget(self.btnCleanNoHistory)

        # Pagination
        self.btnLoadMore = QPushButton("⏬ Carregar mais")
        self.btnLoadMore.setObjectName("BtnSecondary")
        self.btnLoadMore.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnLoadMore.clicked.connect(self.onLoadMore)
        self.btnLoadMore.hide()
        botRow.addWidget(self.btnLoadMore)

        self.btnPlaySelected = QPushButton("▶ Jogar Selecionado")
        self.btnPlaySelected.setObjectName("BtnSecondary")
        self.btnPlaySelected.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnPlaySelected.clicked.connect(self.onPlaySelected)
        botRow.addWidget(self.btnPlaySelected)

        layout.addLayout(botRow)

    def _is_deleted_mode(self) -> bool:
        return "removidos" in self.filterCombo.currentText().lower()

    def _get_source_filter(self) -> str:
        txt = self.sourceCombo.currentText().lower()
        if "todas" in txt:
            return "all"
        return txt

    def _resetAndRefresh(self):
        self._currentLimit = self._pageSize
        self.refreshTable()

    def _get_selected_game_names(self):
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        names = []
        for r in rows:
            it = self.table.item(r, 0)
            if it:
                g = it.data(Qt.ItemDataRole.UserRole)
                if g:
                    names.append(g)
        return names

    def _refreshSourceSummary(self):
        # Clear previous buttons
        while self.sourceSummaryRow.count():
            item = self.sourceSummaryRow.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        summary = getSourceSummary()
        label_map = {
            "playnite": ("🎮 Playnite", "Playnite"),
            "exodos": ("🕹️ eXoDOS", "eXoDOS"),
            "link": ("🔗 Atalhos", "Atalhos"),
            "local": ("📁 Local", "Local"),
        }
        total_deleted = 0
        for s in summary:
            src = s["source"]
            total_deleted += s.get("deleted", 0)
            title, combo_val = label_map.get(src, (src.capitalize(), "Todas as Fontes"))
            extra = f" • {s['dosbox_active']} DOSBox" if src == "local" and s.get("dosbox_active", 0) > 0 else ""
            btn = QPushButton(f"{title}: {s['active']:,} ({s['installed']:,} inst.{extra})")
            btn.setProperty("class", "FilterChip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(
                f"Fonte: {title}\n"
                f"Ativos: {s['active']:,} | Instalados: {s['installed']:,} | Não instalados: {s['uninstalled']:,}\n"
                f"Jogados: {s['played']:,} | Removidos lógicos: {s['deleted']:,}\n"
                f"Clique para filtrar a tabela."
            )
            btn.clicked.connect(lambda _, cv=combo_val: self._applySourcePill(cv))
            self.sourceSummaryRow.addWidget(btn)

        if total_deleted > 0:
            btn_del = QPushButton(f"🗑️ Removidos: {total_deleted:,}")
            btn_del.setProperty("class", "FilterChip")
            btn_del.setStyleSheet("color: #fca5a5; border-color: #7f1d1d;")
            btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_del.setToolTip("Clique para visualizar todos os jogos removidos logicamente.")
            btn_del.clicked.connect(self._applyDeletedPill)
            self.sourceSummaryRow.addWidget(btn_del)

        self.sourceSummaryRow.addStretch()

    def _applySourcePill(self, combo_val: str):
        idx_src = self.sourceCombo.findText(combo_val, Qt.MatchFlag.MatchContains)
        if idx_src >= 0:
            self.sourceCombo.setCurrentIndex(idx_src)
        if self._is_deleted_mode():
            self.filterCombo.setCurrentIndex(0)

    def _applyDeletedPill(self):
        self.sourceCombo.setCurrentIndex(0)
        idx = self.filterCombo.findText("Removidos", Qt.MatchFlag.MatchContains)
        if idx >= 0:
            self.filterCombo.setCurrentIndex(idx)

    def refreshTable(self):
        self._refreshSourceSummary()
        query = self.searchBox.text().strip()
        status_filter = self.filterCombo.currentText()
        source_filter = self._get_source_filter()
        is_deleted = self._is_deleted_mode()

        self._totalMatching = countGamesList(
            filterText=query,
            statusFilter=status_filter,
            sourceFilter=source_filter
        )
        rows = getGamesList(
            filterText=query,
            statusFilter=status_filter,
            sourceFilter=source_filter,
            limit=self._currentLimit
        )

        # Toggle contextual toolbar buttons
        self.btnRestoreSelected.setVisible(is_deleted)
        self.btnHardDeleteSelected.setVisible(is_deleted)
        self.btnCleanNoHistory.setVisible(is_deleted)
        self.btnPlaySelected.setVisible(not is_deleted)
        self.btnLoadMore.setVisible(len(rows) < self._totalMatching)

        if self._totalMatching > len(rows):
            self.countBadge.setText(f"{len(rows):,} de {self._totalMatching:,} jogos")
        else:
            self.countBadge.setText(f"{len(rows):,} jogos")

        self.table.setRowCount(len(rows))
        for row_idx, r in enumerate(rows):
            game_name = r[1]
            times_played = r[2] or 0
            last_played = r[3] or "Nunca"
            finished = r[4] or 0
            favorite = r[5] or 0
            installed = r[6] if len(r) >= 7 else 1
            source = (r[7] if len(r) >= 8 and r[7] else "local").upper()
            deleted_at = r[8] if len(r) >= 9 else None
            deleted_reason = r[9] if len(r) >= 10 else None
            user_rating = int(r[10] or 0) if len(r) >= 11 else 0
            play_status = (r[11] if len(r) >= 12 and r[11] else "backlog")
            tags = (r[12] if len(r) >= 13 and r[12] else "")

            display_title = formatDisplayName(game_name)
            platform = detectPlatform(game_name)

            titleItem = QTableWidgetItem(f"{'⭐ ' if favorite else ''}{display_title}")
            titleItem.setData(Qt.ItemDataRole.UserRole, game_name)
            titleItem.setData(Qt.ItemDataRole.UserRole + 1, installed)
            titleItem.setData(Qt.ItemDataRole.UserRole + 2, favorite)
            titleItem.setData(Qt.ItemDataRole.UserRole + 3, finished)
            titleItem.setData(Qt.ItemDataRole.UserRole + 4, tags)

            sourceItem = QTableWidgetItem(source)
            sourceItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            sourceItem.setForeground(QColor("#7dd3fc" if source == "PLAYNITE" else "#a78bfa" if source == "EXODOS" else "#94a3b8"))

            platItem = QTableWidgetItem(platform)
            platItem.setForeground(QColor(getPlatformColor(platform)))

            installedItem = QTableWidgetItem("✔ Sim" if installed else "⏳ Não")
            installedItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            installedItem.setForeground(QColor("#10b981" if installed else "#818cf8"))

            timesItem = QTableWidgetItem(f"{times_played}x")
            timesItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            timesItem.setForeground(QColor("#fbbf24" if times_played > 0 else "#94a3b8"))

            ratingItem = QTableWidgetItem("★" * user_rating if user_rating > 0 else "—")
            ratingItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            ratingItem.setForeground(QColor("#fbbf24" if user_rating > 0 else "#475569"))

            lastItem = QTableWidgetItem(str(last_played).split(".")[0])
            lastItem.setForeground(QColor("#94a3b8"))

            if is_deleted:
                reason_label = deleted_reason or "removido"
                del_date = str(deleted_at).split(" ")[0] if deleted_at else ""
                statusItem = QTableWidgetItem(f"🗑️ {reason_label} {del_date}".strip())
                statusItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                statusItem.setForeground(QColor("#f87171"))
            else:
                status_text = "✔ Zerado" if finished else play_status.capitalize()
                statusItem = QTableWidgetItem(status_text)
                statusItem.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                statusItem.setForeground(QColor("#10b981" if finished else "#38bdf8" if play_status == "playing" else "#64748b"))

            self.table.setItem(row_idx, 0, titleItem)
            self.table.setItem(row_idx, 1, sourceItem)
            self.table.setItem(row_idx, 2, platItem)
            self.table.setItem(row_idx, 3, installedItem)
            self.table.setItem(row_idx, 4, timesItem)
            self.table.setItem(row_idx, 5, ratingItem)
            self.table.setItem(row_idx, 6, lastItem)
            self.table.setItem(row_idx, 7, statusItem)

    def onLoadMore(self):
        self._currentLimit += self._pageSize
        self.refreshTable()

    def onSearchChanged(self, text):
        self._searchTimer.start(200)

    def onFilterChanged(self, idx):
        self._resetAndRefresh()

    def _onPreviewCoverReady(self, seq: int, qimg):
        if seq != self._previewSeq or qimg is None:
            return
        pix = QPixmap.fromImage(qimg).scaled(
            54, 54, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.lblPreviewCover.setPixmap(pix)

    def onTableSelectionChanged(self):
        row = self.table.currentRow()
        if row >= 0:
            item = self.table.item(row, 0)
            if item:
                target = item.data(Qt.ItemDataRole.UserRole)
                is_installed = item.data(Qt.ItemDataRole.UserRole + 1)
                if is_installed is None:
                    info = findGameInfo(target)
                    is_installed = (info[6] == 1) if (info and len(info) >= 7) else 1
                self.btnPlaySelected.setText("▶ Jogar Selecionado" if is_installed else "📥 Instalar Selecionado")

                tags = item.data(Qt.ItemDataRole.UserRole + 4) or ""
                tag_suffix = f" • 🏷️ {tags}" if tags else ""
                self.lblPreviewTitle.setText(formatDisplayName(target))
                self.lblPreviewMeta.setText(
                    f"{detectPlatform(target)} • {'✔ Instalado' if is_installed else '⏳ Não instalado'}{tag_suffix}"
                )
                self._previewSeq += 1
                seq = self._previewSeq

                def _load_pv(rseq, entry):
                    try:
                        pil_img = findGameIcon(entry, coverSize=(80, 80))
                        if pil_img is None:
                            return
                        pil_img = pil_img.convert("RGBA")
                        raw = pil_img.tobytes("raw", "RGBA")
                        qimg = QImage(raw, pil_img.size[0], pil_img.size[1], QImage.Format.Format_RGBA8888).copy()
                        self.previewCoverReady.emit(rseq, qimg)
                    except Exception:
                        pass

                threading.Thread(target=_load_pv, args=(seq, target), daemon=True).start()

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
                    executeGame(target, getattr(self.dashboard, 'steamOwnedGames', []))
                else:
                    logger.info(f"Installing uninstalled game from Database Table: {target}")
                    success = installGame(target)
                    if success:
                        if hasattr(self.dashboard, 'startInstallMonitor'):
                            self.dashboard.startInstallMonitor(target)
                        QMessageBox.information(
                            self,
                            "Instalação Acionada",
                            f"A instalação/preparação do jogo foi acionada:<br><br><b>{formatDisplayName(target)}</b><br><br>"
                            f"O app irá monitorar e avisar automaticamente quando a instalação terminar."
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
        if self._is_deleted_mode():
            return
        self.onPlaySelected()

    def onRestoreSelected(self):
        names = self._get_selected_game_names()
        if not names:
            QMessageBox.information(self, "Restaurar", "Selecione um ou mais jogos na tabela.")
            return
        cnt = restoreGames(names)
        self.refreshTable()
        if hasattr(self.dashboard, 'refreshStats'):
            self.dashboard.refreshStats()
        QMessageBox.information(self, "Restaurado", f"{cnt} jogo(s) restaurado(s) para a biblioteca ativa.")

    def onHardDeleteSelected(self):
        names = self._get_selected_game_names()
        if not names:
            QMessageBox.information(self, "Excluir Fisicamente", "Selecione um ou mais jogos removidos logicamente.")
            return
        # Warn if any selected game has history
        history_count = 0
        for n in names:
            info = findGameInfo(n)
            if info and ((info[2] or 0) > 0 or (info[4] or 0) > 0 or (info[5] or 0) > 0):
                history_count += 1
        warn = (
            f"<br><br><b style='color:#f87171;'>⚠️ ATENÇÃO: {history_count} jogo(s) selecionado(s) possuem "
            f"histórico de execução, zeramento ou favorito!</b>"
            if history_count > 0 else ""
        )
        reply = QMessageBox.warning(
            self,
            "Confirmar Exclusão Física",
            f"Deseja excluir <b>permanentemente</b> {len(names)} jogo(s) do banco de dados?{warn}<br><br>"
            f"Essa ação não pode ser desfeita.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        cnt = hardDeleteGames(names)
        self.refreshTable()
        if hasattr(self.dashboard, 'refreshStats'):
            self.dashboard.refreshStats()
        QMessageBox.information(self, "Excluído", f"{cnt} jogo(s) removido(s) fisicamente do banco.")

    def onCleanDeletedNoHistory(self):
        reply = QMessageBox.question(
            self,
            "Limpar Removidos sem Histórico",
            "Deseja excluir fisicamente todos os jogos <b>removidos logicamente</b> que nunca foram "
            "jogados (0x), não estão zerados e não são favoritos?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        cnt = cleanDeletedWithoutHistory()
        self.refreshTable()
        if hasattr(self.dashboard, 'refreshStats'):
            self.dashboard.refreshStats()
        QMessageBox.information(self, "Limpeza Concluída", f"{cnt} registro(s) sem histórico excluído(s) fisicamente.")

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
        selected = self._get_selected_game_names() or [target]
        is_deleted = self._is_deleted_mode()

        menu = QMenu(self)
        if is_deleted:
            action_restore = menu.addAction(f"↩ Restaurar ({len(selected)})")
            action_hard_del = menu.addAction(f"🔥 Excluir fisicamente ({len(selected)})")
            menu.addSeparator()
            action_intel = menu.addAction("ℹ️ Ver Guia & Dicas (Intel)")
            chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
            if chosen == action_restore:
                self.onRestoreSelected()
            elif chosen == action_hard_del:
                self.onHardDeleteSelected()
            elif chosen == action_intel:
                GameIntelDialog(target, parent=self).exec()
            return

        action_play = menu.addAction("▶ Jogar Jogo" if is_installed else "📥 Instalar Jogo")
        action_folder = menu.addAction("📂 Abrir Pasta")
        action_intel = menu.addAction("ℹ️ Ver Guia & Análises (Intel)")
        menu.addSeparator()
        action_fav = menu.addAction("⭐ Desfavoritar" if favorite else "⭐ Favoritar")
        action_fin = menu.addAction("✔ Desmarcar Zerado" if finished else "✔ Marcar como Zerado")
        menu.addSeparator()
        action_soft_del = menu.addAction(f"🗑️ Remover logicamente ({len(selected)})")

        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if not chosen:
            return

        if chosen == action_play:
            self.onPlaySelected()
        elif chosen == action_folder:
            cfg = getattr(self.dashboard, 'config', None)
            pn_path = getattr(cfg, 'playnitePath', '') if cfg else ''
            ok, msg = openGameFolder(target, playnitePath=pn_path)
            if not ok:
                from aesgard.privacy import redact_sensitive_text
                QMessageBox.warning(self, "Abrir Pasta", redact_sensitive_text(msg, redact_paths=True))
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
        elif chosen == action_soft_del:
            cnt = softDeleteGames(selected, reason="manual")
            self.refreshTable()
            if hasattr(self.dashboard, 'refreshStats'):
                self.dashboard.refreshStats()
            QMessageBox.information(
                self,
                "Removido Logicamente",
                f"{cnt} jogo(s) movido(s) para <b>🗑️ Removidos</b>.<br>Todo o histórico foi preservado."
            )
