# -*- coding: utf-8 -*-
"""
Stream & Live Productivity Features for Canino Gaming:
- Night Challenge / Bounty modifier picker (pushes directly to OBS overlay)
- Live Poll launcher from wheel candidates
- Marathon / Live Playlist queue
- Quick Hunt Diary (rating, status, notes -> saved in Games.db + copy-ready summary)
- Pre-Live Readiness Checklist (OBS, LIVE SAFE, Overlay server, Gamepad, Audio, LaunchBox)
- Force-reload cover cache helper for a single game
- eXoDOS manual PDF finder helper
"""
import logging
import os
import random
import urllib.request
from typing import List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QTextEdit, QVBoxLayout,
)

from aesgard.privacy import is_obs_running, redact_sensitive_text
from aesgard.ui import detectPlatform, formatDisplayName
from aesgard.web_overlay import update_overlay_challenge, update_overlay_poll

logger = logging.getLogger(__name__)

_DIALOG_CSS = """
QDialog { background-color: #070d16; color: #e2ecf5; font-family: 'Segoe UI', Arial, sans-serif; }
QLabel { color: #cbd5e1; }
QListWidget, QTextEdit, QLineEdit, QComboBox {
    background-color: #0b1420;
    border: 1px solid #1c324b;
    border-radius: 6px;
    color: #f0f6fc;
    padding: 6px;
}
QPushButton {
    background-color: #132235;
    border: 1px solid #1e3a5f;
    border-radius: 6px;
    color: #e2ecf5;
    padding: 8px 14px;
    font-weight: bold;
}
QPushButton:hover { background-color: #1e3a5f; border-color: #38bdf8; }
"""

NIGHT_CHALLENGES = [
    ("💀", "Vida Única", "Tente avançar o máximo possível sem morrer nenhuma vez!"),
    ("⏱️", "Corrida de 15 Minutos", "15 minutos no cronômetro para chegar o mais longe possível."),
    ("🎮", "No Controle!", "Jogue usando exclusivamente o controle (gamepad mapeado)."),
    ("🔇", "Modo Furtivo", "Termine a primeira fase ou missão sem disparar alarmes / evitar combate."),
    ("🏆", "Primeiro Chefe", "O objetivo da noite é derrotar o primeiro chefe do jogo."),
    ("👀", "Às Cegas", "Sem consultar guia, wiki ou detonado durante a caçada."),
    ("🥶", "Desafio do Ártico", "Proibido usar save states ou recarregar o progresso."),
    ("🐺", "Escolha da Alcateia", "O chat decide cada escolha importante ou rota do jogo."),
    ("💎", "Caça ao Tesouro", "Tente coletar todos os segredos ou itens da primeira área."),
    ("⚡", "Velocidade Máxima", "Termine o tutorial / fase inicial no menor tempo possível."),
]


def launch_poll_from_candidates(candidates: List[str], question: str = "Qual presa vamos caçar agora?") -> List[dict]:
    """Selects up to 3 distinct games from wheel candidates and updates the OBS poll overlay."""
    pool = [c for c in (candidates or []) if c]
    if not pool:
        return []
    sample = random.sample(pool, min(3, len(pool)))
    options = [
        {"title": formatDisplayName(g), "platform": detectPlatform(g), "votes": 0}
        for g in sample
    ]
    update_overlay_poll(options_list=options, question=question)
    logger.info(f"[LIVE] Poll launched with {len(options)} options: {[o['title'] for o in options]}")
    return options


def reload_game_cover(gameEntry: str, config=None) -> bool:
    """Deletes the cached cover file for a single game and re-resolves it immediately."""
    if not gameEntry:
        return False
    try:
        from aesgard.covers import getCachePath, resolveGameCover
        from aesgard.gameutil import extractWin32GameIcon
        cache_dir = getattr(config, "coversCacheDir", "covers_cache")
        cache_file = getCachePath(gameEntry, cache_dir)
        if os.path.exists(cache_file):
            os.remove(cache_file)
            logger.info(f"[COVER] Cleared cache for '{formatDisplayName(gameEntry)}'.")
        w = getattr(config, "uiCoverWidth", 160)
        h = getattr(config, "uiCoverHeight", 160)
        img = resolveGameCover(gameEntry, config=config, targetSize=(w, h), win32_extractor=extractWin32GameIcon)
        return img is not None
    except Exception as exc:
        logger.warning(f"[COVER] Failed reloading cover for '{formatDisplayName(gameEntry)}': {exc}")
        return False


def find_exodos_manual(gameEntry: str, config=None) -> Optional[str]:
    """Looks up an eXoDOS/LaunchBox PDF manual in <LaunchBoxRoot>/Manuals/MS-DOS/."""
    if not gameEntry:
        return None
    try:
        from aesgard.launchbox import findLaunchBoxRoot, getLaunchBoxGameMeta
        root = findLaunchBoxRoot(config)
        if not root:
            return None
        manuals_dir = os.path.join(root, "Manuals", "MS-DOS")
        if not os.path.isdir(manuals_dir):
            return None
        meta = getLaunchBoxGameMeta(gameEntry, config)
        title = (meta.get("title") if meta else "") or formatDisplayName(gameEntry)
        folder = os.path.basename(gameEntry.replace("exodos:", "").rstrip("/\\"))
        keys = [k.lower().replace(":", "_").strip() for k in (title, folder) if k]
        for dirpath, _, filenames in os.walk(manuals_dir):
            for fn in filenames:
                if not fn.lower().endswith((".pdf", ".txt", ".chm")):
                    continue
                stem = os.path.splitext(fn)[0].lower().strip()
                if any(stem == k or stem.startswith(k) for k in keys):
                    return os.path.join(dirpath, fn)
    except Exception as exc:
        logger.debug(f"[MANUAL] Search failed: {exc}")
    return None


class NightChallengeDialog(QDialog):
    """Mini roulette dialog to roll a fun stream modifier and push it to the OBS overlay."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🎯 Desafio da Noite (Bounty) — Canino Gaming")
        self.resize(480, 290)
        self.setStyleSheet(_DIALOG_CSS)
        self._current = None

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QLabel("<b>Sorteie uma restrição / desafio para a caçada da noite</b>")
        header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(header)

        card = QFrame()
        card.setStyleSheet("background-color: #0c1624; border: 1px solid #38bdf8; border-radius: 10px; padding: 14px;")
        cl = QVBoxLayout(card)
        self.lblIcon = QLabel("🐺")
        self.lblIcon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblIcon.setStyleSheet("font-size: 40px; border: none; background: transparent;")
        self.lblTitle = QLabel("Clique em Sortear Desafio")
        self.lblTitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblTitle.setStyleSheet("font-size: 18px; font-weight: bold; color: #f0f9ff; border: none; background: transparent;")
        self.lblDesc = QLabel("O desafio será enviado diretamente para o overlay do OBS.")
        self.lblDesc.setWordWrap(True)
        self.lblDesc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblDesc.setStyleSheet("font-size: 12px; color: #94a3b8; border: none; background: transparent;")
        cl.addWidget(self.lblIcon)
        cl.addWidget(self.lblTitle)
        cl.addWidget(self.lblDesc)
        layout.addWidget(card)

        btns = QHBoxLayout()
        btnRoll = QPushButton("🎲 Sortear Desafio")
        btnRoll.clicked.connect(self.roll)
        btnClear = QPushButton("🧹 Limpar Overlay")
        btnClear.clicked.connect(self.clear_overlay)
        btnClose = QPushButton("Fechar")
        btnClose.clicked.connect(self.accept)
        btns.addWidget(btnRoll)
        btns.addWidget(btnClear)
        btns.addWidget(btnClose)
        layout.addLayout(btns)

    def roll(self):
        icon, title, desc = random.choice(NIGHT_CHALLENGES)
        self._current = (icon, title, desc)
        self.lblIcon.setText(icon)
        self.lblTitle.setText(title)
        self.lblDesc.setText(desc)
        update_overlay_challenge(title=title, desc=desc, icon=icon)
        logger.info(f"[LIVE] Night challenge rolled: {title}")

    def clear_overlay(self):
        update_overlay_challenge(title="", desc="", icon="")
        self.lblIcon.setText("🐺")
        self.lblTitle.setText("Overlay limpo")
        self.lblDesc.setText("Nenhum desafio ativo no momento.")


class MarathonQueueDialog(QDialog):
    """Simple live playlist/marathon queue manager (up to 8 games)."""
    def __init__(self, dashboard, queue: List[str], parent=None):
        super().__init__(parent)
        self.dashboard = dashboard
        self.queue = queue
        self.setWindowTitle("📋 Maratona / Playlist da Live — Canino Gaming")
        self.resize(520, 380)
        self.setStyleSheet(_DIALOG_CSS)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Fila de jogos para a live (até 8 presas):</b>"))

        self.listWidget = QListWidget()
        layout.addWidget(self.listWidget, 1)

        row = QHBoxLayout()
        btnAddCurrent = QPushButton("➕ Adicionar Jogo Atual")
        btnAddCurrent.clicked.connect(self._add_current)
        btnRemove = QPushButton("🗑 Remover")
        btnRemove.clicked.connect(self._remove_selected)
        btnPlayNext = QPushButton("▶ Jogar Próximo")
        btnPlayNext.clicked.connect(self._play_next)
        row.addWidget(btnAddCurrent)
        row.addWidget(btnRemove)
        row.addWidget(btnPlayNext)
        layout.addLayout(row)

        self._refresh()

    def _refresh(self):
        self.listWidget.clear()
        for idx, g in enumerate(self.queue, 1):
            item = QListWidgetItem(f"{idx}. {formatDisplayName(g)}  [{detectPlatform(g)}]")
            self.listWidget.addItem(item)

    def _add_current(self):
        target = getattr(self.dashboard, "lastDrawnGame", None) or getattr(self.dashboard, "currentChoice", None)
        if not target:
            return
        if len(self.queue) >= 8:
            QMessageBox.information(self, "Maratona", "A fila já atingiu o limite de 8 jogos.")
            return
        if target not in self.queue:
            self.queue.append(target)
            self._refresh()

    def _remove_selected(self):
        row = self.listWidget.currentRow()
        if 0 <= row < len(self.queue):
            self.queue.pop(row)
            self._refresh()

    def _play_next(self):
        if not self.queue:
            return
        nxt = self.queue.pop(0)
        self._refresh()
        self.accept()
        if hasattr(self.dashboard, "startGameplaySession"):
            self.dashboard.startGameplaySession(nxt)
        from aesgard.gameutil import executeGame
        executeGame(nxt, getattr(self.dashboard, "steamOwnedGames", []))


class HuntDiaryDialog(QDialog):
    """Quick post-hunt diary dialog saving rating, play status, and notes to Games.db."""
    def __init__(self, gameEntry: str, parent=None):
        super().__init__(parent)
        self.gameEntry = gameEntry
        self.displayName = formatDisplayName(gameEntry)
        self.setWindowTitle(f"📝 Diário da Caçada — {self.displayName}")
        self.resize(500, 360)
        self.setStyleSheet(_DIALOG_CSS)

        from aesgard.database import getGameUserMeta
        meta = getGameUserMeta(gameEntry)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"<b>{self.displayName}</b>  <span style='color:#7dd3fc;'>[{detectPlatform(gameEntry)}]</span>"))

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Nota:"))
        self.cmbRating = QComboBox()
        self.cmbRating.addItems(["Sem nota", "⭐ (1/5)", "⭐⭐ (2/5)", "⭐⭐⭐ (3/5)", "⭐⭐⭐⭐ (4/5)", "⭐⭐⭐⭐⭐ (5/5)"])
        self.cmbRating.setCurrentIndex(max(0, min(5, int(meta.get("user_rating", 0)))))
        row1.addWidget(self.cmbRating, 1)

        row1.addWidget(QLabel("Status:"))
        self.cmbStatus = QComboBox()
        self._statuses = [("backlog", "Em aberto"), ("playing", "Jogando"), ("finished", "Zerado"), ("paused", "Pausado"), ("dropped", "Dropado")]
        for _, label in self._statuses:
            self.cmbStatus.addItem(label)
        cur_status = (meta.get("play_status") or "backlog").lower()
        for idx, (code, _) in enumerate(self._statuses):
            if code == cur_status:
                self.cmbStatus.setCurrentIndex(idx)
                break
        row1.addWidget(self.cmbStatus, 1)
        layout.addLayout(row1)

        layout.addWidget(QLabel("Tags / Comentário curto (ex.: boss incrível, ótima trilha):"))
        self.txtNotes = QTextEdit()
        self.txtNotes.setPlainText(meta.get("tags", ""))
        layout.addWidget(self.txtNotes, 1)

        btns = QHBoxLayout()
        btnSave = QPushButton("💾 Salvar no Banco")
        btnSave.clicked.connect(self._save)
        btnCopy = QPushButton("📋 Copiar Resumo")
        btnCopy.clicked.connect(self._copy_summary)
        btnClose = QPushButton("Fechar")
        btnClose.clicked.connect(self.accept)
        btns.addWidget(btnSave)
        btns.addWidget(btnCopy)
        btns.addWidget(btnClose)
        layout.addLayout(btns)

    def _save(self):
        from aesgard.database import setGameUserMeta
        rating = self.cmbRating.currentIndex()
        status_code = self._statuses[self.cmbStatus.currentIndex()][0]
        notes = self.txtNotes.toPlainText().strip()
        ok = setGameUserMeta(self.gameEntry, user_rating=rating, play_status=status_code, tags=notes)
        if ok:
            logger.info(f"[DIARY] Saved diary for '{self.displayName}' (rating={rating}, status={status_code}).")
            QMessageBox.information(self, "Diário", "Registro da caçada salvo com sucesso!")
        else:
            QMessageBox.warning(self, "Diário", "Não foi possível salvar no banco de dados.")

    def _copy_summary(self):
        rating = self.cmbRating.currentIndex()
        status_label = self.cmbStatus.currentText()
        notes = self.txtNotes.toPlainText().strip()
        stars = "⭐" * rating if rating > 0 else "Sem nota"
        summary = f"🐺 {self.displayName} | Status: {status_label} | Nota: {stars}"
        if notes:
            summary += f"\n💬 {notes}"
        QApplication.clipboard().setText(redact_sensitive_text(summary, redact_paths=True))
        QMessageBox.information(self, "Diário", "Resumo copiado (sanitizado) para a área de transferência!")


class PreLiveCheckDialog(QDialog):
    """Instant 1-second readiness checklist before going live."""
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("✅ Check Pré-Live — Canino Gaming")
        self.resize(500, 340)
        self.setStyleSheet(_DIALOG_CSS)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Diagnóstico rápido de transmissão (privacidade segura):</b>"))

        checks = self._run_checks(config)
        for ok, title, detail in checks:
            badge = "🟢" if ok else "🟡"
            lbl = QLabel(f"{badge} <b>{title}</b><br><span style='color:#94a3b8; font-size:11px;'>{detail}</span>")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("background-color:#0b1420; border:1px solid #1c324b; border-radius:6px; padding:8px;")
            layout.addWidget(lbl)

        btnClose = QPushButton("Fechar")
        btnClose.clicked.connect(self.accept)
        layout.addWidget(btnClose, alignment=Qt.AlignmentFlag.AlignRight)

    @staticmethod
    def _run_checks(config):
        results = []

        # 1. OBS / Streamlabs & LIVE SAFE
        obs = is_obs_running()
        results.append((
            obs,
            "OBS / Streamlabs & LIVE SAFE",
            "Detectado — proteções de live ativas." if obs else "Não detectado no momento (travas serão ativadas automaticamente ao abrir o OBS)."
        ))

        # 2. Overlay HTTP server
        overlay_ok = False
        try:
            with urllib.request.urlopen("http://127.0.0.1:8089/overlay", timeout=1.5) as resp:
                overlay_ok = (resp.status == 200)
        except Exception:
            overlay_ok = False
        results.append((
            overlay_ok,
            "Servidor Overlay OBS (localhost:8089)",
            "Respondendo normalmente." if overlay_ok else "Indisponível ou porta bloqueada."
        ))

        # 3. Audio mute state
        try:
            from aesgard.sound import get_sound_manager
            muted = get_sound_manager().is_muted()
            results.append((not muted, "Áudio / Efeitos Sonoros", "Ativo." if not muted else "Silenciado (mudo)."))
        except Exception:
            results.append((False, "Áudio / Efeitos Sonoros", "Não foi possível verificar."))

        # 4. Gamepad connection
        try:
            from aesgard.gamepad_mapper import get_gamepad_mapper
            m = get_gamepad_mapper()
            running = bool(getattr(m, "is_running", lambda: False)())
            results.append((True, "Mapeador de Controle (Gamepad)", "Ativo agora." if running else "Pronto (ative no botão 🎮 ou automático para eXoDOS/DOSBox)."))
        except Exception:
            results.append((False, "Mapeador de Controle (Gamepad)", "Indisponível."))

        # 5. LaunchBox / eXoDOS covers
        try:
            from aesgard.launchbox import findLaunchBoxRoot
            lb_root = findLaunchBoxRoot(config)
            results.append((
                bool(lb_root),
                "Integração de Capas LaunchBox / eXoDOS",
                "Conectada e pronta." if lb_root else "Raiz LaunchBox não detectada."
            ))
        except Exception:
            results.append((False, "Integração de Capas LaunchBox / eXoDOS", "Erro ao verificar."))

        return results
