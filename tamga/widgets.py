"""Ortak parçalar, kamug'un Windows 11 düzeni: başlık çubuğu, simge düğmesi, anahtar, ayar satırı."""
from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from . import icons, theme
from .config import asset, prefs
from .i18n import t


class IconButton(QToolButton):
    def __init__(self, name, tip="", obj="IconBtn", size=QSize(36, 32), px=18):
        super().__init__()
        plain = obj == "IconBtn"
        self.setObjectName(obj)
        self.setFixedSize(size)
        self.setCursor(Qt.CursorShape.PointingHandCursor if plain else Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus if plain else Qt.FocusPolicy.NoFocus)
        self.name, self.px = name, px
        self.set_icon(name)
        self.set_tip(tip)

    def set_icon(self, name):
        self.name = name
        self.setIcon(icons.icon(name, theme.color("text"), self.px))
        self.setIconSize(QSize(self.px, self.px))

    def set_tip(self, tip):
        self.setToolTip(tip)
        self.setAccessibleName(tip)


class SpinButton(IconButton):
    """Denetim sürerken simgesi dönen düğme."""

    def __init__(self, name):
        super().__init__(name)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._step)

    def set_busy(self, on):
        self.setEnabled(not on)
        self.set_tip(t("checking") if on else t("check"))
        if on and not self._timer.isActive():
            self._timer.start()
        elif not on:
            self._timer.stop()
            self._angle = 0
        self.update()

    def _step(self):
        if self.isVisible():
            self._angle = (self._angle + 9) % 360
            self.update()

    def paintEvent(self, e):
        if not self._timer.isActive():
            return super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(QRectF(self.rect()).center())
        p.rotate(self._angle)
        p.drawPixmap(QPointF(-self.px / 2, -self.px / 2),
                     icons.pixmap(self.name, theme.color("text2"), self.px, self.devicePixelRatioF()))
        p.end()


class Switch(QCheckBox):
    """kamug'un açma / kapama anahtarı. Metni çizilmez (satırın başlığı gösterir), erişilebilirlik için durur."""

    def __init__(self, text="", checked=False):
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(36, 20)
        self.setChecked(checked)
        self._pos, self._keyboard = 1.0 if checked else 0.0, False
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.valueChanged.connect(self._move)
        self.toggled.connect(self._slide)

    def _move(self, v):
        self._pos = v
        self.update()

    def _slide(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def focusInEvent(self, e):
        self._keyboard = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(e)

    def paintEvent(self, _e):
        dark, k = theme.is_dark(), self._pos
        gray = prefs.get("accent", "gray") == "gray"
        on = QColor(("#e8e8e8" if dark else "#3a3a3a") if gray else theme.accent())
        off = QColor("#3d3d3d" if dark else "#cfcfcf")
        if k > 0.5:
            knob = QColor("#1a1a1a" if on.lightness() > 185 else "#ffffff")
        else:
            knob = QColor("#9e9e9e" if dark else "#ffffff")
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.hasFocus() and self._keyboard:
            p.setPen(QPen(theme.qcolor(theme.color("text")), 1))
        else:
            p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(*(int(a + (b - a) * k) for a, b in zip(off.getRgb()[:3], on.getRgb()[:3]))))
        p.drawRoundedRect(QRectF(2, 3, 32, 14), 7, 7)
        p.setPen(Qt.PenStyle.NoPen)
        c = QPointF(9 + k * 18, 10)
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawEllipse(c + QPointF(0, 0.8), 8.5, 8.5)
        p.setBrush(knob)
        p.drawEllipse(c, 8.5, 8.5)
        p.end()


def label_col(label, desc=""):
    col = QVBoxLayout()
    col.setSpacing(2)
    for text, obj in ((label, "RowTitle"), (desc, "Muted")):
        if text:
            lb = QLabel(text)
            lb.setObjectName(obj)
            lb.setWordWrap(True)
            col.addWidget(lb)
    return col


def setting_row(label, control, desc=""):
    """Tercihler'deki gibi ayar kartı: solda ad ve açıklama, sağda denetim (widget ya da düzen)."""
    w = QFrame()
    w.setObjectName("Card")
    lay = QHBoxLayout(w)
    lay.setContentsMargins(16, 11, 16, 11)
    lay.setSpacing(16)
    lay.addLayout(label_col(label, desc), 1)
    if isinstance(control, QWidget):
        lay.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
    else:
        lay.addLayout(control)
    return w


class TitleBar(QWidget):
    """48 px başlık çubuğu: logo, ad, araçlar; sağda pencere düğmeleri. Sürükleme / Snap: frame.nativeEvent."""
    HEIGHT = 48

    def __init__(self, win):
        super().__init__()
        self.setFixedHeight(self.HEIGHT)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(26, 0, 0, 0)
        lay.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(theme.tinted(asset("logo.png"), 22, win.devicePixelRatioF()))
        lay.addWidget(logo)
        name = QLabel("tamga")
        name.setObjectName("Wordmark")
        lay.addWidget(name)
        self.left, self.right = QHBoxLayout(), QHBoxLayout()
        self.left.setSpacing(8)
        lay.addLayout(self.left)
        lay.addStretch(1)
        lay.addLayout(self.right)
        box = QHBoxLayout()
        box.setSpacing(0)
        size = QSize(46, self.HEIGHT)
        self.btn_min = IconButton("win_min", t("win_min"), "WinBtn", size, 16)
        self.btn_max = IconButton("win_max", t("win_max"), "WinBtn", size, 16)
        self.btn_close = IconButton("close", t("win_close"), "WinClose", size, 16)
        self.btn_min.clicked.connect(lambda: win.showMinimized())
        self.btn_max.clicked.connect(lambda: win.showNormal() if win.isMaximized() else win.showMaximized())
        self.btn_close.clicked.connect(lambda: win.close())
        for b in (self.btn_min, self.btn_max, self.btn_close):
            box.addWidget(b)
        lay.addLayout(box)
        self.set_maximized(win.isMaximized())

    def set_maximized(self, on):
        self.btn_max.set_icon("win_restore" if on else "win_max")
        self.btn_max.set_tip(t("win_restore" if on else "win_max"))

    def is_drag_area(self, pos):
        w = self.childAt(pos)
        return w is None or isinstance(w, QLabel)
