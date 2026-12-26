# -*- coding: utf-8 -*-
"""
Dedicated Stream / Live Tools page for Canino Gaming.
Replaces the cramped collapsible drawer in Presa Sorteada with a clean,
well-organized grid of cards grouped by workflow, fully i18n-enabled (pt-BR / en-US).
"""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from aesgard.i18n import t


class LiveToolsView(QWidget):
    """Dedicated top-level sidebar view for all livestreaming tools & utilities."""

    def __init__(self, dashboard, parent=None):
        super().__init__(parent)
        self.dashboard = dashboard
        self._cards = []      # list of (title_lbl, desc_lbl, btn, title_key, desc_key)
        self._group_labels = []
        self._build_ui()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(18)
        scroll.setWidget(body)

        self.lblTitle = QLabel(t("live.title"))
        self.lblTitle.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        self.lblTitle.setStyleSheet("color: #38bdf8; letter-spacing: 1px;")
        layout.addWidget(self.lblTitle)

        self.lblSubtitle = QLabel(t("live.subtitle"))
        self.lblSubtitle.setWordWrap(True)
        self.lblSubtitle.setStyleSheet("color: #94a3b8; font-size: 13px;")
        layout.addWidget(self.lblSubtitle)

        groups = [
            ("live.group_engage", [
                ("live.bounty", "live.bounty_desc", lambda: self.dashboard._openNightChallenge()),
                ("live.wheel_poll", "live.wheel_poll_desc", lambda: self.dashboard._launchWheelPoll()),
                ("live.marathon", "live.marathon_desc", lambda: self.dashboard._openMarathonQueue()),
                ("live.bingo", "live.bingo_desc", self._open_bingo),
                ("live.social_card", "live.social_card_desc", self._open_social_card),
                ("live.mystery", "live.mystery_desc", self._toggle_mystery),
            ]),
            ("live.group_prep", [
                ("live.starting_soon", "live.starting_soon_desc", lambda: self.dashboard.toggleStartingSoon()),
                ("live.curtain", "live.curtain_desc", lambda: self.dashboard.togglePrivacyCurtain()),
                ("live.pre_live_check", "live.pre_live_check_desc", lambda: self.dashboard._openPreLiveCheck()),
                ("live.backup", "live.backup_desc", self._backup_saves),
            ]),
            ("live.group_game", [
                ("live.record", "live.record_desc", self._record_live),
                ("live.diary", "live.diary_desc", lambda: self.dashboard._openHuntDiary()),
                ("live.reload_cover", "live.reload_cover_desc", lambda: self.dashboard._reloadCurrentCover()),
                ("live.manual", "live.manual_desc", lambda: self.dashboard._openCurrentManual()),
            ]),
        ]

        for grp_key, items in groups:
            glbl = QLabel(t(grp_key))
            glbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            glbl.setStyleSheet("color: #7dd3fc; letter-spacing: 0.9px; margin-top: 6px;")
            layout.addWidget(glbl)
            self._group_labels.append((glbl, grp_key))

            grid = QGridLayout()
            grid.setSpacing(12)
            for idx, (tk, dk, handler) in enumerate(items):
                card = QFrame()
                card.setObjectName("LiveToolCard")
                card.setStyleSheet(
                    "QFrame#LiveToolCard { background-color: #0b1420; border: 1px solid #1e334a; border-radius: 10px; padding: 10px; }"
                )
                cl = QVBoxLayout(card)
                cl.setSpacing(6)

                btn = QPushButton(t(tk))
                btn.setObjectName("BtnSecondary")
                btn.setMinimumHeight(38)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(handler)

                desc = QLabel(t(dk))
                desc.setWordWrap(True)
                desc.setStyleSheet("color: #94a3b8; font-size: 11px; border: none; background: transparent;")

                cl.addWidget(btn)
                cl.addWidget(desc)
                cl.addStretch()
                grid.addWidget(card, idx // 3, idx % 3)
                self._cards.append((btn, desc, tk, dk))

            layout.addLayout(grid)

        layout.addStretch()

    def _open_bingo(self):
        hc = getattr(self.dashboard, "hero_card", None)
        if hc and hasattr(hc, "onOpenLiveBingo"):
            hc.onOpenLiveBingo()

    def _open_social_card(self):
        hc = getattr(self.dashboard, "hero_card", None)
        if hc and hasattr(hc, "onGenerateSocialCard"):
            hc.onGenerateSocialCard()

    def _toggle_mystery(self):
        hc = getattr(self.dashboard, "hero_card", None)
        if hc and hasattr(hc, "onToggleMysteryMode"):
            hc.onToggleMysteryMode()

    def _backup_saves(self):
        hc = getattr(self.dashboard, "hero_card", None)
        if hc and hasattr(hc, "onBackupCurrentSave"):
            hc.onBackupCurrentSave()

    def _record_live(self):
        hc = getattr(self.dashboard, "hero_card", None)
        if hc and hasattr(hc, "onRecordCurrentHeroLive"):
            hc.onRecordCurrentHeroLive()

    def retranslateUi(self):
        self.lblTitle.setText(t("live.title"))
        self.lblSubtitle.setText(t("live.subtitle"))
        for glbl, gk in self._group_labels:
            glbl.setText(t(gk))
        for btn, desc, tk, dk in self._cards:
            btn.setText(t(tk))
            desc.setText(t(dk))
