# -*- coding: utf-8 -*-
"""
Caninos Brancos (White Fang) & Arctic Modern Design System.
Unified, high-contrast, elegant UX design system for Canino Gaming:
- Yukon Night palette (#070b12, #0c131f, #121c2c)
- Electric Cyan / Ice Blue accents (#38bdf8, #0ea5e9, #0284c7)
- Klondike Gold (#f59e0b, #fbbf24) and Boreal Emerald (#10b981, #059669)
- Frosted glass cards, modern segmented controls, refined typography, and balanced spacing.
"""

STYLESHEET = """
QMainWindow {
    background-color: #070b12;
}

QWidget {
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Arial, sans-serif;
    color: #e2ecf5;
}

/* ========================================================================= */
/* Header & KPI Stats Ribbon                                                 */
/* ========================================================================= */
QFrame#BrandFrame {
    background: transparent;
    border: none;
}

QFrame#StatRibbon {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(16, 26, 40, 230), stop:0.5 rgba(12, 20, 32, 235), stop:1 rgba(16, 26, 40, 230));
    border: 1px solid #1c324b;
    border-radius: 12px;
    padding: 4px 12px;
}

QFrame#KpiPill {
    background: rgba(10, 17, 27, 180);
    border: 1px solid #1a2c40;
    border-radius: 8px;
    padding: 4px 10px;
}
QFrame#KpiPill:hover {
    border-color: #38bdf8;
    background: rgba(14, 25, 40, 220);
}

QLabel#KpiValue {
    font-size: 15px;
    font-weight: 800;
    color: #38bdf8;
}

QLabel#KpiLabel {
    font-size: 10px;
    font-weight: 600;
    color: #8fa6bd;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}

QLabel#RibbonDivider {
    color: #1e334a;
    font-size: 14px;
    font-weight: 300;
    margin: 0 2px;
}

/* ========================================================================= */
/* Segmented Navigation Bar                                                  */
/* ========================================================================= */
QFrame#NavContainer {
    background: rgba(10, 16, 26, 220);
    border: 1px solid #17273a;
    border-radius: 12px;
    padding: 4px 6px;
}

QPushButton.NavBtn {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    color: #94a9be;
    font-size: 12px;
    font-weight: 700;
    padding: 7px 14px;
    outline: none;
}
QPushButton.NavBtn:hover {
    background-color: rgba(22, 36, 54, 180);
    color: #f0f6fc;
    border-color: #243c58;
}
QPushButton.NavBtn:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:0.6 #0369a1, stop:1 #0f766e);
    color: #ffffff;
    border: 1px solid #38bdf8;
}

/* Filter Chips (Quick Live Themes) */
QPushButton.FilterChip {
    background-color: rgba(13, 21, 33, 200);
    border: 1px solid #1c2e42;
    border-radius: 14px;
    color: #a4b8cc;
    font-size: 11px;
    font-weight: 600;
    padding: 4px 12px;
}
QPushButton.FilterChip:hover {
    background-color: #16263b;
    border-color: #38bdf8;
    color: #ffffff;
}
QPushButton.FilterChip:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0369a1, stop:1 #0284c7);
    border-color: #38bdf8;
    color: #ffffff;
    font-weight: bold;
}

/* ========================================================================= */
/* Hero Card (Presa Sorteada) Component                                      */
/* ========================================================================= */
QFrame#HeroCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(16, 26, 40, 235), stop:0.6 rgba(11, 18, 29, 240), stop:1 rgba(8, 13, 22, 245));
    border: 1px solid #1e334a;
    border-radius: 14px;
    padding: 14px;
}

QFrame#CoverFrame {
    background-color: #080d14;
    border: 1px solid #1f354e;
    border-radius: 12px;
    padding: 4px;
}
QFrame#CoverFrame:hover {
    border-color: #38bdf8;
}

QLabel#GameTitle {
    font-size: 16px;
    font-weight: 800;
    color: #ffffff;
    line-height: 1.25;
}

QLabel#GameMetaStats {
    font-size: 11px;
    color: #8da4b8;
}

/* Badges */
QLabel#PlatformBadge {
    background-color: #172638;
    color: #94a9be;
    border: 1px solid #233b54;
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 0.5px;
}

QLabel#InstallBadge {
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 0.5px;
}

QLabel#HltbBadge {
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 0.5px;
}

/* ========================================================================= */
/* Buttons Hierarchy                                                         */
/* ========================================================================= */
QPushButton#BtnPlay {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:0.5 #0ea5e9, stop:1 #0284c7);
    color: #ffffff;
    font-size: 13px;
    font-weight: 800;
    border: none;
    border-radius: 8px;
    padding: 10px 18px;
    letter-spacing: 0.5px;
}
QPushButton#BtnPlay:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:0.5 #38bdf8, stop:1 #0284c7);
}
QPushButton#BtnPlay:pressed {
    background: #047857;
}

QPushButton#BtnReroll {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1e3a8a, stop:0.5 #2563eb, stop:1 #0284c7);
    color: #ffffff;
    font-size: 12px;
    font-weight: 700;
    border: none;
    border-radius: 8px;
    padding: 9px 14px;
}
QPushButton#BtnReroll:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563eb, stop:1 #38bdf8);
}
QPushButton#BtnReroll:pressed {
    background: #1d4ed8;
}

QPushButton#BtnSecondary {
    background-color: #101a26;
    border: 1px solid #1c2e42;
    color: #c4d7e8;
    font-size: 11px;
    font-weight: 600;
    border-radius: 6px;
    padding: 5px 10px;
}
QPushButton#BtnSecondary:hover {
    background-color: #17283c;
    border-color: #38bdf8;
    color: #ffffff;
}
QPushButton#BtnSecondary:pressed {
    background-color: #0d1622;
}

QPushButton#BtnConfig {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0369a1, stop:0.5 #0284c7, stop:1 #0f766e);
    border: 1px solid #38bdf8;
    color: #ffffff;
    font-size: 11px;
    font-weight: bold;
    border-radius: 6px;
    padding: 5px 12px;
}
QPushButton#BtnConfig:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #38bdf8);
}

QPushButton#BtnGoty {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #b45309, stop:0.5 #d97706, stop:1 #f59e0b);
    color: #0e0903;
    font-size: 13px;
    font-weight: 800;
    border: none;
    border-radius: 8px;
    padding: 10px 18px;
}
QPushButton#BtnGoty:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #d97706, stop:1 #fbbf24);
}

/* Action Hub Group Buttons */
QPushButton.ActionHubBtn {
    background-color: #0d1623;
    border: 1px solid #1a2a3e;
    color: #c8daea;
    font-size: 11px;
    font-weight: 600;
    border-radius: 6px;
    padding: 5px 8px;
}
QPushButton.ActionHubBtn:hover {
    background-color: #152438;
    border-color: #38bdf8;
    color: #ffffff;
}
QPushButton.ActionHubBtn:checked {
    background-color: #1a3350;
    border-color: #38bdf8;
    color: #38bdf8;
    font-weight: bold;
}

/* ========================================================================= */
/* Inputs, Combos & Splitters                                                */
/* ========================================================================= */
QLineEdit {
    background-color: #091018;
    border: 1px solid #1a2a3e;
    border-radius: 8px;
    padding: 6px 12px;
    color: #ffffff;
    font-size: 12px;
}
QLineEdit:focus {
    border-color: #38bdf8;
    background-color: #0b1420;
}

QComboBox {
    background-color: #091018;
    border: 1px solid #1a2a3e;
    border-radius: 6px;
    padding: 5px 10px;
    color: #c8daea;
    font-size: 11px;
    font-weight: 600;
}
QComboBox:hover {
    border-color: #38bdf8;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #0e1724;
    border: 1px solid #1f344c;
    border-radius: 6px;
    selection-background-color: #0284c7;
    color: #ffffff;
    padding: 4px;
}

QSplitter::handle {
    background-color: #121c29;
    width: 6px;
    margin: 4px 1px;
    border-radius: 3px;
}
QSplitter::handle:hover {
    background-color: #38bdf8;
}

/* ========================================================================= */
/* Table Widget (Library Explorer)                                           */
/* ========================================================================= */
QTableWidget {
    background-color: #091018;
    border: 1px solid #162537;
    border-radius: 10px;
    gridline-color: #101925;
    font-size: 12px;
    selection-background-color: #0c4a6e;
    selection-color: #ffffff;
    outline: none;
}
QTableWidget::item {
    padding: 6px 8px;
    border-bottom: 1px solid #0e1622;
}
QTableWidget::item:selected {
    background-color: #0c4a6e;
    color: #ffffff;
}
QHeaderView::section {
    background-color: #0d1724;
    color: #8fa6bd;
    padding: 8px 10px;
    border: none;
    border-bottom: 2px solid #0284c7;
    font-weight: 700;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}

/* ========================================================================= */
/* Scrollbars                                                                */
/* ========================================================================= */
QScrollBar:vertical {
    background: #080d14;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #1b2d40;
    min-height: 24px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #38bdf8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: #080d14;
    height: 8px;
    margin: 0px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal {
    background: #1b2d40;
    min-width: 24px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal:hover {
    background: #38bdf8;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* ========================================================================= */
/* Menus, Tooltips & Dialogs                                                 */
/* ========================================================================= */
QMenu {
    background-color: #0c1420;
    color: #e2ecf5;
    border: 1px solid #1c3247;
    border-radius: 8px;
    padding: 6px;
}
QMenu::item {
    padding: 7px 22px 7px 12px;
    border-radius: 4px;
    font-size: 12px;
}
QMenu::item:selected {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #0369a1);
    color: #ffffff;
}
QMenu::separator {
    height: 1px;
    background: #1c3247;
    margin: 4px 8px;
}

QToolTip {
    background-color: #0c1420;
    color: #f0f6fc;
    border: 1px solid #233b54;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 11px;
}

QDialog, QMessageBox, QProgressDialog {
    background-color: #0a121d;
    color: #e2ecf5;
}
QMessageBox QLabel, QProgressDialog QLabel {
    color: #e2ecf5;
    font-size: 12px;
}
QMessageBox QPushButton, QProgressDialog QPushButton {
    background-color: #131e2c;
    border: 1px solid #22374d;
    color: #ffffff;
    font-size: 12px;
    font-weight: bold;
    border-radius: 6px;
    padding: 6px 16px;
    min-width: 75px;
}
QMessageBox QPushButton:hover, QProgressDialog QPushButton:hover {
    background-color: #1c2d40;
    border-color: #38bdf8;
}
"""
