# -*- coding: utf-8 -*-
"""
Lightweight, zero-build internationalization (i18n) and Dark/Pastel-Light theme engine
for Canino Gaming.
Loads UTF-8 JSON translation catalogs from locales/<lang>.json (pt_BR, en_US)
with safe fallback to pt-BR and {placeholder} string formatting.
"""
import json
import logging
import os
import re
from typing import Dict, Tuple

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES: Tuple[Tuple[str, str], ...] = (
    ("pt-BR", "🇧🇷 Português (Brasil)"),
    ("en-US", "🇺🇸 English (US)"),
)

_LOCALES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "locales"
)

_CURRENT_LANG = "pt-BR"
_CATALOGS: Dict[str, Dict[str, str]] = {}


def _normalize_lang(lang: str) -> str:
    raw = (lang or "pt-BR").strip().lower().replace("_", "-")
    if raw.startswith("en"):
        return "en-US"
    return "pt-BR"


def _load_catalog(lang: str) -> Dict[str, str]:
    code = _normalize_lang(lang)
    if code in _CATALOGS:
        return _CATALOGS[code]
    filename = code.replace("-", "_") + ".json"
    path = os.path.join(_LOCALES_DIR, filename)
    data: Dict[str, str] = {}
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = {str(k): str(v) for k, v in loaded.items()}
        except Exception as exc:
            logger.warning(f"[I18N] Failed loading catalog '{path}': {exc}")
    _CATALOGS[code] = data
    return data


def set_language(lang: str):
    """Sets active UI language ('pt-BR' or 'en-US')."""
    global _CURRENT_LANG
    _CURRENT_LANG = _normalize_lang(lang)
    _load_catalog(_CURRENT_LANG)
    logger.info(f"[I18N] Active language set to '{_CURRENT_LANG}'.")


def get_language() -> str:
    return _CURRENT_LANG


def t(key: str, default: str = None, **kwargs) -> str:
    """Translates a key using the active catalog, falling back to pt-BR or `default`/key."""
    cat = _load_catalog(_CURRENT_LANG)
    text = cat.get(key)
    if text is None and _CURRENT_LANG != "pt-BR":
        text = _load_catalog("pt-BR").get(key)
    if text is None:
        text = default if default is not None else key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def get_light_theme_stylesheet() -> str:
    """Harmonized Pastel Arctic Light QSS theme covering all Qt widget classes."""
    return """
    QMainWindow, QDialog, QWidget, QWidget#MainContent, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {
        background-color: #e9f0f8;
        color: #1e293b;
    }
    QFrame#Sidebar, QFrame#HeaderBar, QFrame#NavBar, QFrame#TopBar {
        background-color: #dce7f3;
        color: #1e293b;
        border: 1px solid #c2d4e7;
    }
    QFrame#HeroCard, QFrame#WheelPanel, QFrame#CoverFrame, QFrame#LiveToolCard, QFrame#SectionCard {
        background-color: #f4f8fc;
        color: #1e293b;
        border: 1px solid #c8d8e8;
        border-radius: 10px;
    }
    QGroupBox {
        background-color: #f2f7fc;
        border: 1px solid #c2d4e7;
        border-radius: 8px;
        color: #0369a1;
    }
    QGroupBox::title {
        background-color: #dcebfa;
        color: #0369a1;
        border: 1px solid #bae6fd;
    }
    QTabWidget::pane {
        background-color: #f4f8fc;
        border: 1px solid #c2d4e7;
    }
    QTabBar::tab {
        background-color: #dde8f5;
        color: #334155;
        border: 1px solid #c2d4e7;
    }
    QTabBar::tab:selected {
        background-color: #f4f8fc;
        color: #0284c7;
        border-color: #7dd3fc;
    }
    QLabel {
        color: #1e293b;
        background: transparent;
    }
    QCheckBox {
        color: #1e293b;
        background: transparent;
    }
    QPushButton, QPushButton[class="NavBtn"], QPushButton[class="ActionHubBtn"], QPushButton#BtnSecondary {
        background-color: #dce8f5;
        color: #1e293b;
        border: 1px solid #bdd0e4;
        border-radius: 6px;
        padding: 4px 10px;
    }
    QPushButton:hover, QPushButton[class="NavBtn"]:hover, QPushButton[class="ActionHubBtn"]:hover, QPushButton#BtnSecondary:hover {
        background-color: #c7e2fb;
        color: #0c4a6e;
        border-color: #7dd3fc;
    }
    QPushButton[class="NavBtn"]:checked {
        background-color: #bfdbfe;
        color: #1e3a8a;
        border: 1px solid #60a5fa;
    }
    QPushButton#BtnConfig {
        background-color: #c7dffe;
        color: #1d4ed8;
        border: 1px solid #93c5fd;
    }
    QPushButton#BtnReroll, QPushButton#BtnPlay {
        background-color: #a7f3d0;
        color: #064e3b;
        border: 1px solid #6ee7b7;
    }
    QPushButton#BtnReroll:hover, QPushButton#BtnPlay:hover {
        background-color: #6ee7b7;
        color: #022c22;
    }
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget {
        background-color: #f8fbff;
        color: #1e293b;
        border: 1px solid #c2d4e7;
        border-radius: 6px;
    }
    QHeaderView::section {
        background-color: #dbe7f4;
        color: #1e293b;
        border: 1px solid #c2d4e7;
    }
    QMenu {
        background-color: #f4f8fc;
        color: #1e293b;
        border: 1px solid #c2d4e7;
    }
    QMenu::item:selected {
        background-color: #dbeafe;
        color: #1e3a8a;
    }
    QToolTip {
        background-color: #f4f8fc;
        color: #0f172a;
        border: 1px solid #93c5fd;
    }
    QScrollBar:vertical {
        background: #e2ecf6;
        width: 10px;
    }
    QScrollBar::handle:vertical {
        background: #adc3da;
        border-radius: 5px;
    }
    """


# Map of dark inline hex colors -> soft pastel light equivalents
_DARK_TO_PASTEL_MAP = {
    "#04080f": "#eef3f9",
    "#050a12": "#e8eff7",
    "#060c16": "#e4ecf5",
    "#070d14": "#e9f0f8",
    "#070d16": "#e9f0f8",
    "#08101c": "#e0eaf4",
    "#08121f": "#e0eaf4",
    "#09111b": "#edf3fa",
    "#091322": "#e4edf7",
    "#0a1220": "#e1ebf5",
    "#0a1424": "#e1ebf5",
    "#0b1420": "#f2f6fb",
    "#0c1420": "#f2f6fb",
    "#0c1622": "#eef4fa",
    "#0c1624": "#eef4fa",
    "#0d1522": "#e4edf7",
    "#0d1724": "#e4edf7",
    "#0e1726": "#e3ecf6",
    "#0e1c2c": "#dce8f4",
    "#0f172a": "#e2ebf5",
    "#111c2d": "#e1ebf5",
    "#121e31": "#dde8f4",
    "#132235": "#dce8f4",
    "#142033": "#dbe7f3",
    "#142234": "#dbe7f3",
    "#162235": "#d8e5f2",
    "#18263b": "#d6e3f1",
    "#1c2f44": "#c4d4e6",
    "#1c3247": "#c4d4e6",
    "#1e293b": "#d5e2f0",
    "#1e2f44": "#c2d4e7",
    "#1e334a": "#c0d2e5",
    "#1e3a5f": "#93c5fd",
    "#263548": "#c0d2e5",
    "#334155": "#94adc8",
    "#e2ecf5": "#1e293b",
    "#e2e8f0": "#1e293b",
    "#f0f6fc": "#0f172a",
    "#f0f9ff": "#0f172a",
    "#cbd5e1": "#334155",
    "#94a3b8": "#475569",
    "#8da4b8": "#475569",
    "#7dd3fc": "#0369a1",
    "#38bdf8": "#0284c7",
}

_HEX_RE = re.compile(r"#[0-9a-fA-F]{6}")
_DARK_RGBA_RE = re.compile(r"rgba\(\s*(?:[0-2]?[0-9]|3[0-5])\s*,\s*(?:[0-2]?[0-9]|3[0-9]|4[0-5])\s*,\s*(?:[0-3]?[0-9]|4[0-9]|5[0-9]|60)\s*,", re.IGNORECASE)


def _pastel_transform_rgb(r: int, g: int, b: int) -> Tuple[int, int, int]:
    """
    Mathematically transforms any dark/neutral hex color into a harmonious
    Pastel Arctic Light color, preserving saturated brand accents (green/amber/red/blue).
    """
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sat = max(r, g, b) - min(r, g, b)

    # Any dark background/border (neutral or dark navy/slate, regardless of exact hex)
    if lum < 92 and sat < 72:
        t_val = lum / 92.0
        nr = int(224 + t_val * 24)  # #e0 -> #f8
        ng = int(234 + t_val * 17)  # #ea -> #fb
        nb = int(245 + t_val * 10)  # #f5 -> #ff
        return (min(255, nr), min(255, ng), min(255, nb))

    # Very light neutral text (#cbd5e1, #e2e8f0, #f0f6fc, #ffffff) -> crisp dark slate
    if lum > 175 and sat < 65:
        t_val = (lum - 175.0) / 80.0
        nr = int(71 - t_val * 46)   # #47 -> #19
        ng = int(85 - t_val * 48)   # #55 -> #25
        nb = int(105 - t_val * 51)  # #69 -> #36
        return (max(15, nr), max(23, ng), max(42, nb))

    # Bright sky-cyan text (#7dd3fc / #bae6fd) -> deeper legible Arctic blue
    if b > 210 and g > 180 and r < 200 and sat >= 55:
        return (3, 105, 161)

    return (r, g, b)


def transform_qss_to_pastel_light(qss: str) -> str:
    """
    Preserves 100% of layout/padding/radius/font rules from an existing dark QSS
    while transforming ALL dark background/border/neutral-text colors (hex and rgba)
    to harmonious Pastel Arctic Light tones using perceived luminance math.
    """
    if not qss:
        return ""

    def _hex_sub(m):
        hx = m.group(0)
        key = hx.lower()
        if key in _DARK_TO_PASTEL_MAP:
            return _DARK_TO_PASTEL_MAP[key]
        r, g, b = int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)
        nr, ng, nb = _pastel_transform_rgb(r, g, b)
        return f"#{nr:02x}{ng:02x}{nb:02x}"

    def _rgba_sub(m):
        r, g, b, a = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        nr, ng, nb = _pastel_transform_rgb(r, g, b)
        return f"rgba({nr}, {ng}, {nb}, {a})"

    out = _HEX_RE.sub(_hex_sub, qss)
    out = re.sub(
        r"rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*([^)]+)\)",
        _rgba_sub,
        out,
        flags=re.IGNORECASE,
    )
    return out


def build_qt_palette(mode: str):
    """Builds a cohesive Qt QPalette for Dark or Pastel Light mode."""
    from PyQt6.QtGui import QColor, QPalette
    pal = QPalette()
    if (mode or "dark").strip().lower() == "light":
        pal.setColor(QPalette.ColorRole.Window, QColor("#e8f0f9"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#1e293b"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#f4f8fc"))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#e8f0f9"))
        pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#f4f8fc"))
        pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#0f172a"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#1e293b"))
        pal.setColor(QPalette.ColorRole.Button, QColor("#dce8f5"))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor("#1e293b"))
        pal.setColor(QPalette.ColorRole.BrightText, QColor("#0284c7"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#bfdbfe"))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#1e3a8a"))
    else:
        pal.setColor(QPalette.ColorRole.Window, QColor("#070d16"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#e2ecf5"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#0b1420"))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#0f172a"))
        pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#0f172a"))
        pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#f0f6fc"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#e2ecf5"))
        pal.setColor(QPalette.ColorRole.Button, QColor("#132235"))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor("#e2ecf5"))
        pal.setColor(QPalette.ColorRole.BrightText, QColor("#38bdf8"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#0284c7"))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    return pal


def apply_dialog_theme(dlg, config=None):
    """Applies active Dark / Pastel Light theme and UI language to any modal dialog."""
    if dlg is None:
        return
    mode = "dark"
    if config is not None:
        mode = (getattr(config, "themeMode", "dark") or "dark").strip().lower()
    elif dlg.parent() is not None and getattr(dlg.parent(), "config", None) is not None:
        mode = (getattr(dlg.parent().config, "themeMode", "dark") or "dark").strip().lower()
    try:
        dlg.setPalette(build_qt_palette(mode))
        if not hasattr(dlg, "_base_dlg_qss"):
            dlg._base_dlg_qss = dlg.styleSheet() or ""
        if mode == "light":
            dlg.setStyleSheet(transform_qss_to_pastel_light(dlg._base_dlg_qss))
            apply_pastel_theme_to_tree(dlg, "light")
        else:
            dlg.setStyleSheet(dlg._base_dlg_qss)
            apply_pastel_theme_to_tree(dlg, "dark")
    except Exception:
        pass
    try:
        translate_widget_tree(dlg, get_language())
    except Exception:
        pass


def apply_pastel_theme_to_tree(root, mode: str):
    """
    Walks child widgets under `root` and converts inline dark hex and rgba() stylesheets
    to harmonious Pastel Light equivalents (saving originals to restore Dark mode cleanly).
    """
    from PyQt6.QtWidgets import QWidget
    if root is None:
        return
    is_light = (mode or "dark").strip().lower() == "light"
    widgets = list(root.findChildren(QWidget))
    for w in widgets:
        if not hasattr(w, "styleSheet"):
            continue
        if is_light:
            if w.property("_dark_ss_saved") is None:
                ss = w.styleSheet() or ""
                if ss:
                    w.setProperty("_dark_ss_saved", ss)
                    new_ss = transform_qss_to_pastel_light(ss)
                    if new_ss != ss:
                        w.setStyleSheet(new_ss)
        else:
            saved = w.property("_dark_ss_saved")
            if saved is not None:
                w.setStyleSheet(str(saved))
                w.setProperty("_dark_ss_saved", None)


_PT_TO_EN_UI: Dict[str, str] = {
    # ConfigDialog title & tabs
    "⚙️ Configurações • Canino Gaming": "⚙️ Settings • Canino Gaming",
    "CENTRAL DE CONFIGURAÇÕES": "SETTINGS CENTER",
    "Personalize o tema de Caninos Brancos, áudio selvagem, streamer e integrações.": "Customize the White Fang theme, wilderness audio, streamer tools, and integrations.",
    "🐺 Tema e Fundo": "🐺 Theme & Background",
    "📺 Streamer e Live": "📺 Streamer & Live",
    "🎮 Fontes e Integrações": "🎮 Sources & Integrations",
    "🛠️ Manutenção do Banco": "🛠️ Database Maintenance",
    "🎮 Configurar Botões do Controle (DOSBox / eXoDOS)": "🎮 Configure Gamepad Buttons (DOSBox / eXoDOS)",
    # Group boxes
    "🖼️ Plano de Fundo e Edições de Caninos Brancos": "🖼️ Background & White Fang Editions",
    "🔊 Efeitos Sonoros Selvagens e Áudio": "🔊 Wilderness Sound Effects & Audio",
    "✨ Efeitos de Revelação na Presa Sorteada (combináveis)": "✨ Reveal Effects on Selected Prey (combinable)",
    "🖥️ Janela e Exibição": "🖥️ Window & Display",
    "📺 Canais do YouTube": "📺 YouTube Channels",
    "🎲 Roleta do Sorteador e Sorteios ao Vivo": "🎲 Prize Wheel & Live Draws",
    "📡 Overlay HTML5 para OBS Studio": "📡 HTML5 Overlay for OBS Studio",
    "⚡ Integração Playnite (Steam, GOG, Epic, Emuladores)": "⚡ Playnite Integration (Steam, GOG, Epic, Emulators)",
    "💨 Integração Steam": "💨 Steam Integration",
    "📜 eXoDOS e Clássicos MS-DOS": "📜 eXoDOS & MS-DOS Classics",
    "🔗 Atalhos & Desktop": "🔗 Shortcuts & Desktop",
    "🎮 Controle (Joystick → Teclado para DOSBox / eXoDOS)": "🎮 Gamepad (Joystick → Keyboard for DOSBox / eXoDOS)",
    "🎲 Parâmetros de Sorteio e Capas": "🎲 Draw & Cover Parameters",
    "🛠️ Operações de Banco de Dados": "🛠️ Database Operations",
    # Checkboxes
    "🐺 Ativar Sons Temáticos de Caninos Brancos (Uivos de Lobo, Nevasca, Passadas na Neve)": "🐺 Enable White Fang Theme Sounds (Wolf Howls, Blizzard, Snow Footsteps)",
    "✨ Shimmer Sweep + Moldura Aurora Boreal (padrão)": "✨ Shimmer Sweep + Aurora Borealis Frame (default)",
    "❄️ Explosão de Flocos de Gelo e Ouro (padrão)": "❄️ Ice & Gold Snowflake Burst (default)",
    "🎯 Pop / Onda de Choque Luminosa (padrão)": "🎯 Pop / Glowing Shockwave Ring (default)",
    "🐾 Trilha de Pegadas de Lobo (opcional)": "🐾 Wolf Paw Trail (optional)",
    "Iniciar em tela cheia sem bordas (borderless fullscreen)": "Start in borderless fullscreen mode",
    "Ativar animação de Roleta ao sortear novos jogos": "Enable wheel suspense animation when rolling new games",
    "Iniciar Roda das Presas com '✔ Só instalados' marcado": "Start Wheel of Prey with '✔ Installed only' checked",
    "Ativar integração com biblioteca do Playnite": "Enable Playnite library integration",
    "Importar apenas jogos atualmente marcados como instalados no Playnite": "Import only games currently marked as installed in Playnite",
    "Ativar integração direta com Steam": "Enable direct Steam integration",
    "Carregar apenas jogos instalados do eXoDOS": "Load only installed eXoDOS games",
    "Usar capas do LaunchBox / eXoDOS (Images\\MS-DOS + LaunchBox.Metadata.db)": "Use LaunchBox / eXoDOS covers (Images\\MS-DOS + LaunchBox.Metadata.db)",
    "Incluir atalhos (.lnk / .url) da Área de Trabalho na varredura": "Include Desktop shortcuts (.lnk / .url) during scan",
    "Auto-ativar mapeador ao iniciar jogos eXoDOS / DOSBox": "Auto-enable mapper when launching eXoDOS / DOSBox games",
    "Buscar capas online automaticamente (Steam / IGDB) quando indisponíveis localmente": "Automatically fetch covers online (Steam / IGDB) when unavailable locally",
    "Sortear apenas jogos marcados como Favoritos": "Draw only games marked as Favorites",
    # Buttons
    "🔄 Restaurar Padrões": "🔄 Restore Defaults",
    "❌ Cancelar": "❌ Cancel",
    "Cancelar": "Cancel",
    "💾 Salvar Configurações": "💾 Save Settings",
    "💾 Salvar Perfil": "💾 Save Profile",
    "📁 Procurar...": "📁 Browse...",
    "📂 Procurar...": "📂 Browse...",
    "🔊 Testar Uivo": "🔊 Test Howl",
    "🌐 Abrir Overlay no Navegador": "🌐 Open Overlay in Browser",
    "⚡ Re-exportar Biblioteca do Playnite Agora": "⚡ Re-export Playnite Library Now",
    "⚙️ Configurar Botões": "⚙️ Configure Buttons",
    "🔄 Sincronizar Fontes": "🔄 Sync Sources",
    "🧹 Limpar Banco de Dados": "🧹 Clean Database",
    "🏗️ Reconstruir Banco (Preview)": "🏗️ Rebuild Database (Preview)",
    "💾 Fazer Backup de Saves e Banco": "💾 Backup Saves & Database",
    "🔗 Mesclar Atalhos Legados": "🔗 Merge Legacy Shortcuts",
    "⏪ Restaurar Backup": "⏪ Restore Backup",
    # Labels & hints
    "Edição Rápida:": "Quick Edition:",
    "Caminho da Imagem:": "Image Path:",
    "Opacidade do Fundo:": "Background Opacity:",
    "Dica: 18% a 25% oferece o equilíbrio perfeito entre visibilidade da arte e leitura das cartas.": "Tip: 18% to 25% balances artwork visibility and card readability.",
    "Volume dos Efeitos:": "Effects Volume:",
    "🐺 Nível de detalhe do Lobo 3D:": "🐺 3D Wolf detail level:",
    "🌐 Idioma / Language:": "🌐 Language / Idioma:",
    "🌗 Tema visual:": "🌗 Visual Theme:",
    "Capa na Presa Sorteada — Largura:": "Selected Prey Cover — Width:",
    "  Altura:": "  Height:",
    "Canal Principal (URL):": "Main Channel (URL):",
    "Canal de Lives (URL):": "Live Channel (URL):",
    "Duração da Roleta:": "Wheel Duration:",
    "(Ex: 2600 ms = 2.6 segundos)": "(e.g., 2600 ms = 2.6 seconds)",
    "🎵 Música da Roleta:": "🎵 Wheel Music:",
    "⚡ Velocidade da Toaster Sorteada:": "⚡ Winner Toaster Speed:",
    "(padrão: 10 px/frame)": "(default: 10 px/frame)",
    "🌌 Protetor de tela (After Dark):": "🌌 Screensaver (After Dark):",
    "🪁 Máx. Flying Toasters simultâneas:": "🪁 Max simultaneous Flying Toasters:",
    "O Canino Gaming roda um servidor local transparente em <b>http://localhost:8089/overlay</b> para capturar no OBS como Navegador.": "Canino Gaming runs a transparent local server at <b>http://localhost:8089/overlay</b> to capture in OBS as a Browser Source.",
    "Chroma Key Padrão:": "Default Chroma Key:",
    "Pasta do Playnite:": "Playnite Folder:",
    "Pasta do Steam:": "Steam Folder:",
    "Pasta do eXoDOS:": "eXoDOS Folder:",
    "Pasta de metadados:": "Metadata folder:",
    "Pasta raiz LaunchBox (opcional):": "LaunchBox root folder (optional):",
    "Deadzone do Analógico:": "Analog Stick Deadzone:",
    "Tamanho da Amostra Randômica (Sample Size):": "Random Sample Size:",
    "jogos por sorteio (variedade estocástica)": "games per draw (stochastic variety)",
    "Fatias da Roleta — Mínimo:": "Wheel Slices — Min:",
    "  Máximo:": "  Max:",
    "Itens por página (Biblioteca):": "Items per page (Library):",
    "  Distância Levenshtein:": "  Levenshtein Distance:",
    "Limiar Jaro-Winkler (match de EXE):": "Jaro-Winkler Threshold (EXE match):",
    "Trazer janela do jogo para frente (timeout):": "Bring game window to front (timeout):",
    "(0 = desativado)": "(0 = disabled)",
    "Re-escaneia Playnite, atalhos do desktop e pastas locais para cadastrar novos jogos.": "Rescans Playnite, desktop shortcuts, and local folders to register new games.",
    "Verifica jogos não mais instalados e os atualiza sem apagar histórico ou favoritos.": "Checks games no longer installed and updates them without deleting history or favorites.",
    "Cria um backup compactado de segurança com o banco de dados e arquivos locais.": "Creates a compressed backup archive of the database and local files.",
    "Une entradas antigas 'link::' sem .lnk/.url às atuais, preservando histórico e marcando a antiga como removida logicamente.": "Merges legacy 'link::' entries without .lnk/.url into current ones, preserving history and soft-deleting the old row.",
    "Restaura um backup anterior do Games.db salvo em saves_backup/ (cria cópia de segurança do banco atual antes).": "Restores a previous Games.db backup from saves_backup/ (creates a safety copy of the current DB first).",
    "Stick analógico esquerdo e D-Pad sempre mapeiam para as Setas (↑ ↓ ← →).": "Left analog stick and D-Pad always map to Arrow keys (↑ ↓ ← →).",
    # ComboBox items
    "1 — Baixo (Low-Poly clássico)": "1 — Low (Classic Low-Poly)",
    "2 — Médio (Detalhado • Padrão)": "2 — Medium (Detailed • Default)",
    "3 — Alto (Ultra • mais polígonos)": "3 — High (Ultra • more polygons)",
    "🌙 Escuro (Arctic Dark)": "🌙 Dark (Arctic Dark)",
    "☀️ Claro (Arctic Light)": "☀️ Pastel Light",
    "☀️ Claro Pastel (Pastel Light)": "☀️ Pastel Light",
    "🍞 Flying Toasters (padrão)": "🍞 Flying Toasters (default)",
    "✨ Starfield Warp (espaço 3D)": "✨ Starfield Warp (3D space)",
    "🐟 Aquário (Fish Tank & bolhas)": "🐟 Fish Tank (Aquarium & bubbles)",
    "📀 Bouncing Covers (DVD / quicando)": "📀 Bouncing Covers (DVD bounce)",
    "🌧️ Digital Rain (chuva suave)": "🌧️ Digital Rain (soft rain)",
    # Hero Card remaining section & chip labels
    "📦 AÇÕES DO JOGO": "📦 GAME ACTIONS",
    "🎲 SORTEIO RÁPIDO & FILTROS": "🎲 QUICK DRAW & FILTERS",
    "✨ Todos": "✨ All",
    "🕹️ Retrô": "🕹️ Retro",
    "💻 PC / Lojas": "💻 PC / Stores",
    "⭐ Favoritos": "⭐ Favorites",
    "🐺 Backlog": "🐺 Backlog",
    "🎮 Consoles": "🎮 Consoles",
}


def translate_widget_tree(root, lang: str = None):
    """
    Translates all matching widget texts (titles, tabs, group boxes, labels,
    buttons, checkboxes, combo items) inside `root` between pt-BR and en-US.
    Saves original pt-BR strings so switching back restores 100% faithfully.
    """
    from PyQt6.QtWidgets import (
        QCheckBox, QComboBox, QGroupBox, QLabel, QListWidget, QPushButton,
        QTableWidget, QTabWidget, QTreeWidget, QWidget,
    )
    if root is None:
        return
    target_lang = _normalize_lang(lang or _CURRENT_LANG)
    to_en = (target_lang == "en-US")

    _SKIP_OBJECT_NAMES = {"GameTitle", "GameStats"}

    def _is_db_content_widget(widget) -> bool:
        if widget.property("_no_i18n"):
            return True
        if widget.objectName() in _SKIP_OBJECT_NAMES:
            return True
        p = widget.parent()
        while p is not None and p is not root:
            if isinstance(p, (QTableWidget, QListWidget, QTreeWidget)):
                return True
            p = p.parent()
        return False

    def _apply_str(widget, prop_name: str, current: str, setter):
        if _is_db_content_widget(widget):
            return
        orig = widget.property(prop_name)
        if orig is None:
            orig = current
            widget.setProperty(prop_name, orig)
        new_val = _PT_TO_EN_UI.get(str(orig), str(orig)) if to_en else str(orig)
        if new_val != current:
            setter(new_val)

    # Window title
    wt = root.windowTitle() if hasattr(root, "windowTitle") else ""
    if wt:
        _apply_str(root, "_orig_pt_title", wt, root.setWindowTitle)

    for w in [root] + list(root.findChildren(QWidget)):
        if _is_db_content_widget(w):
            continue
        if isinstance(w, QTabWidget):
            for i in range(w.count()):
                pname = f"_orig_pt_tab_{i}"
                cur = w.tabText(i)
                orig = w.property(pname)
                if orig is None:
                    orig = cur
                    w.setProperty(pname, orig)
                new_val = _PT_TO_EN_UI.get(str(orig), str(orig)) if to_en else str(orig)
                if new_val != cur:
                    w.setTabText(i, new_val)
        elif isinstance(w, QGroupBox):
            _apply_str(w, "_orig_pt_text", w.title(), w.setTitle)
        elif isinstance(w, (QLabel, QPushButton, QCheckBox)):
            _apply_str(w, "_orig_pt_text", w.text(), w.setText)
        elif isinstance(w, QComboBox):
            idx = w.currentIndex()
            w.blockSignals(True)
            for i in range(w.count()):
                pname = f"_orig_pt_item_{i}"
                cur = w.itemText(i)
                orig = w.property(pname)
                if orig is None:
                    orig = cur
                    w.setProperty(pname, orig)
                new_val = _PT_TO_EN_UI.get(str(orig), str(orig)) if to_en else str(orig)
                if new_val != cur:
                    w.setItemText(i, new_val)
            if 0 <= idx < w.count():
                w.setCurrentIndex(idx)
            w.blockSignals(False)
