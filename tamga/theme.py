"""tamga'nın kendi görünümü: ailenin paletleri, stil sayfası, logo boyama."""
import os
import re

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter, QPixmap

from .config import prefs
from .palette import ACCENTS, PALETTES, VARIANTS, _LEGACY


def accent():
    v = str(prefs.get("accent", "gray") or "gray")
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v.lower()
    return ACCENTS.get(v, ACCENTS["gray"])


def current_variant():
    v = prefs.get("theme", "amoled")
    v = _LEGACY.get(v, v)
    return v if v in VARIANTS else "amoled"


def is_dark():
    return VARIANTS[current_variant()][2] == "dark"


def variant_palette(v):
    d = dict(PALETTES[VARIANTS[v][2]])
    d.update(VARIANTS[v][3])
    return d


def pal():
    return variant_palette(current_variant())


def color(role):
    if role == "accent":
        return accent()
    return pal().get(role, role)


def qcolor(c):
    """#hex ya da rgba(...) metnini QColor'a çevirir."""
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+))?\s*\)", c)
    if m:
        a = float(m.group(4)) if m.group(4) is not None else 1.0
        return QColor(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(round(a * 255)))
    return QColor(c)


def tinted(path, height, dpr=1.0, col=None):
    """Logoyu (saydam PNG) verilen renge boyar."""
    pm = QPixmap(path)
    if pm.isNull():
        return pm
    pm = pm.scaledToHeight(int(height * dpr), Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(pm.size())
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(out.rect(), qcolor(col or color("text")))
    p.end()
    out.setDevicePixelRatio(dpr)
    return out


def _light(hexcol):
    q = qcolor(hexcol)
    return 0.299 * q.red() + 0.587 * q.green() + 0.114 * q.blue() > 150


def _check_svg(col):
    """İşaret kutusundaki tik: Qt stil sayfası resmi yalnızca dosyadan okur, renge göre bir kez yazılır."""
    from .config import DATA_DIR
    path = os.path.join(DATA_DIR, "check_" + col.lstrip("#").lower() + ".svg")
    if not os.path.exists(path):
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" '
                        f'fill="none" stroke="{col}" stroke-width="2" stroke-linecap="round" '
                        'stroke-linejoin="round"/></svg>')
        except OSError:
            return ""
    return path.replace("\\", "/")


def stylesheet():
    """kamug'un Windows 11 (Fluent) görünümü: 4 px düğmeler, ince çizgili kartlar, çizgisiz tek parça zemin."""
    c, acc, dark = pal(), accent(), is_dark()
    tick = _check_svg("#111111" if _light(acc) else "#ffffff")
    stroke = "rgba(255,255,255,0.06)" if dark else "rgba(0,0,0,0.06)"
    ctrl = "rgba(255,255,255,0.055)" if dark else "rgba(255,255,255,0.72)"
    ctrl_hover = "rgba(255,255,255,0.095)" if dark else "rgba(0,0,0,0.035)"
    ctrl_border = "rgba(255,255,255,0.08)" if dark else "rgba(0,0,0,0.08)"
    return f"""
* {{ font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 13px; color: {c['text']}; outline: none; }}
QMainWindow, QDialog, #Root {{ background: {c['bg']}; }}
QToolTip {{ background: rgba(97,97,97,0.92); color: #ffffff; border: none; padding: 5px 8px; border-radius: 4px;
            font-size: 12px; }}
QScrollArea, #Scroll > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 6px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c['scroll']}; border-radius: 2px; min-height: 30px; margin: 1px; }}
QScrollBar::handle:vertical:hover {{ background: {c['text3']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
#Wordmark {{ font-size: 13px; font-weight: 600; }}
#Muted, #Status, #Notes {{ color: {c['text2']}; font-size: 12px; }}
#Section {{ font-size: 20px; font-weight: 600; }}
#Card {{ background: {c['card']}; border: 1px solid {stroke}; border-radius: 6px; }}
#AppName {{ font-size: 14px; font-weight: 600; }}
#RowName, #RowTitle {{ font-size: 13px; font-weight: 500; }}
#Divider {{ background: {c['divider']}; border: none; max-height: 1px; min-height: 1px; }}
#Status[state="new"] {{ color: {c['text']}; font-weight: 600; }}
#Status[state="err"] {{ color: {c['text3']}; }}
#Notes {{ padding-top: 6px; }}
QPushButton {{ background: {ctrl}; border: 1px solid {ctrl_border}; border-radius: 4px; padding: 0 12px;
              min-height: 30px; font-size: 12px; font-weight: 400; }}
QPushButton:hover {{ background: {ctrl_hover}; }}
QPushButton:pressed {{ background: {c['pressed']}; }}
QPushButton:focus {{ border-color: {c['text3']}; }}
QPushButton:disabled {{ color: {c['text3']}; }}
QPushButton#Primary {{ background: {c['button_bg']}; color: {c['button_fg']}; border-color: transparent;
                      padding: 0 14px; font-weight: 600; }}
QPushButton#Primary:hover {{ background: {'#d9d9d9' if dark else '#272727'}; }}
QPushButton#Primary:focus {{ border-color: {acc}; }}
QPushButton#Primary:disabled {{ background: {ctrl}; color: {c['text3']}; }}
QPushButton#Link {{ background: transparent; border-color: transparent; color: {c['text2']}; padding: 0 10px; }}
QPushButton#Link:hover {{ background: {c['hover']}; color: {c['text']}; }}
QPushButton#Link:focus {{ border-color: {c['text3']}; }}
QPushButton#Chip {{ min-height: 26px; padding: 0 11px; font-weight: 500; }}
QPushButton#Chip:checked {{ background: {c['selected']}; border-color: {c['text3']}; }}
QToolButton#IconBtn {{ background: transparent; border: 1px solid transparent; border-radius: 4px; }}
QToolButton#IconBtn:hover {{ background: {c['hover']}; }}
QToolButton#IconBtn:pressed {{ background: {c['pressed']}; }}
QToolButton#IconBtn:focus {{ border-color: {c['text3']}; }}
QToolButton#WinBtn, QToolButton#WinClose {{ background: transparent; border: none; border-radius: 0; }}
QToolButton#WinBtn:hover {{ background: {c['hover']}; }}
QToolButton#WinClose:hover {{ background: #e81123; }}
QLineEdit {{ background: {ctrl}; border: 1px solid {ctrl_border}; border-bottom: 1px solid {c['text3']};
            border-radius: 4px; padding: 5px 9px; }}
QLineEdit:focus {{ background: {c['input_bg']}; border-bottom: 2px solid {acc}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {c['text3']}; }}
QCheckBox::indicator:checked {{ background: {acc}; border-color: {acc}; image: url("{tick}"); }}
#Badge {{ background: {c['selected']}; color: {c['text']}; border-radius: 4px; padding: 1px 7px; font-size: 11px;
          font-weight: 600; }}
QMenu {{ background: {c['card']}; border: 1px solid {stroke}; border-radius: 8px; padding: 4px 0; }}
QMenu#GlassMenu {{ background: transparent; border: none; padding: 5px 1px; }}
QMenu::item {{ padding: 7px 26px 7px 12px; margin: 0 4px; border-radius: 4px; font-size: 12px; }}
QMenu::item:selected {{ background: {c['selected']}; }}
QMenu::separator {{ height: 1px; background: {c['divider']}; margin: 4px 0; }}
QProgressBar {{ background: {c['surface_hover']}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {acc}; border-radius: 2px; }}
"""
