"""Liquid glass (erk/glass.py ile aynı yöntem): yalnızca açılır menüler cam; sekmeler ve kartlar düz Mica.

Altındaki görüntü alınır → bulanıklaştırılır → kenarda mercek gibi kırılır → tema tonuyla örtülür → ışıklı kenar.
Menü ekrandan okur (pencerenin dışına taşabilir); görüntü bellekte kalır, hiçbir yere yazılmaz."""
from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PyQt6.QtGui import (QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRegion)
from PyQt6.QtWidgets import QMenu

from . import theme

RIM = 10            # kırılmanın görüldüğü kenar kalınlığı (px)
BEND = 7            # en dış halkada görüntünün dışa kayması (px; oran olsa geniş çubukta yazılar çizgi çizgi uzardı)


def _canvas(size, dpr):
    img = QImage(QSize(max(1, round(size.width() * dpr)), max(1, round(size.height() * dpr))),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(theme.qcolor(theme.color("bg")))
    return img


def capture(rect, source):
    """rect: ekran koordinatı. Windows'ta ekrandan, offscreen testte source'un penceresinden."""
    scr = QGuiApplication.screenAt(rect.center()) or source.screen()
    img = _canvas(rect.size(), scr.devicePixelRatio())
    p = QPainter(img)
    if QGuiApplication.platformName() == "windows":
        g = scr.geometry()
        pm = scr.grabWindow(0, rect.x() - g.x(), rect.y() - g.y(), rect.width(), rect.height())
        if not pm.isNull():
            p.drawPixmap(QRect(QPoint(0, 0), rect.size()), pm)
    else:
        win = source.window()
        r = QRect(win.mapToGlobal(QPoint(0, 0)), win.size()).intersected(rect)
        if not r.isEmpty():
            win.render(p, r.topLeft() - rect.topLeft(), QRegion(QRect(win.mapFromGlobal(r.topLeft()), r.size())))
    p.end()
    return img


def blurred(img, steps=4):
    keep, mode = Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    dpr, sizes, x = img.devicePixelRatio(), [], QImage(img)
    x.setDevicePixelRatio(1)
    for _ in range(steps):
        if min(x.width(), x.height()) < 4:
            break
        sizes.append(x.size())
        x = x.scaled(max(1, x.width() // 2), max(1, x.height() // 2), keep, mode)
    for s in reversed(sizes):
        x = x.scaled(s, keep, mode)
    x.setDevicePixelRatio(dpr)
    return x


def tint(back):
    """Ters zeminde (koyu temada beyaz pencere üstü) yazı okunsun diye daha mat."""
    lum = back.scaled(1, 1, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation).pixelColor(0, 0).lightnessF()
    dark = theme.is_dark()
    c = QColor(theme.qcolor(theme.color("card")))
    c.setAlphaF(min(0.90, 0.60 + 0.30 * (lum if dark else 1 - lum)))
    return c


def shape(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path


def rim(p, rect, radius):
    """Işık üst soldan gelir: üst kenar parlak, ortası sönük, alt sağda ikinci bir yansıma."""
    r, dark = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), theme.is_dark()
    p.setBrush(Qt.BrushStyle.NoBrush)
    if not dark:            # açık temada beyaz kenar tek başına kaybolur
        p.setPen(QPen(QColor(0, 0, 0, 34), 1))
        p.drawRoundedRect(r, radius, radius)
        r, radius = r.adjusted(1, 1, -1, -1), max(0, radius - 1)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    for at, a in ((0.0, 110 if dark else 255), (0.35, 34 if dark else 150), (0.65, 22 if dark else 110),
                  (1.0, 74 if dark else 230)):
        g.setColorAt(at, QColor(255, 255, 255, a))
    p.setPen(QPen(g, 1))
    p.drawRoundedRect(r, radius, radius)


def render(back, radius):
    """Alttaki görüntüden hazır cam görüntüsü; bir kez hesaplanır, paintEvent'te çizilir."""
    dpr = back.devicePixelRatio()
    w, h = back.width() / dpr, back.height() / dpr
    out = QImage(back.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.setDevicePixelRatio(dpr)
    out.fill(Qt.GlobalColor.transparent)
    full, path = QRectF(0, 0, w, h), shape(QRectF(0, 0, w, h), radius)
    soft, sharp = blurred(back), blurred(back, 3)
    p = QPainter(out)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    n = min(RIM, int(min(w, h) / 4))
    for i in range(n):              # kırılma: dıştan içe halkalar, en dıştaki en çok bükülür
        k = 1 - i / n
        d = BEND * k * k
        p.setClipPath(shape(full.adjusted(i, i, -i, -i), max(0, radius - i)))
        p.drawImage(full.adjusted(-d, -d, d, d), sharp)
    p.setClipPath(shape(full.adjusted(n, n, -n, -n), max(0, radius - n)))
    p.drawImage(full, soft)
    p.setClipping(False)
    p.fillPath(path, tint(soft))
    g = QLinearGradient(QPointF(0, 0), QPointF(0, min(56.0, h)))
    g.setColorAt(0, QColor(255, 255, 255, 20 if theme.is_dark() else 90))
    g.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillPath(path, g)
    rim(p, full, radius)
    p.end()
    return out


class Menu(QMenu):
    """Cam zeminli menü."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("GlassMenu")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._glass = None

    def showEvent(self, e):         # konum belli, menü henüz ekranda değil: altı temiz okunur
        self._glass = render(capture(self.geometry(), self.parentWidget()), 8)
        super().showEvent(e)

    def paintEvent(self, e):
        if self._glass is not None:
            p = QPainter(self)
            p.drawImage(0, 0, self._glass)
            p.end()
        super().paintEvent(e)
