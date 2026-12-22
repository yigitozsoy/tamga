"""Çerçevesiz pencere (kamug ile aynı): görünür çerçeve gizli; boyutlandırma, Snap ve animasyonlar Windows'ta kalır."""
import ctypes
from ctypes import wintypes

from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtGui import QCursor, QGuiApplication
from PyQt6.QtWidgets import QMainWindow

GWL_STYLE = -16
STYLES = 0x40000 | 0xC00000 | 0x10000 | 0x20000 | 0x80000   # THICKFRAME, CAPTION, MAXIMIZEBOX, MINIMIZEBOX, SYSMENU
WM_NCCALCSIZE, WM_NCHITTEST = 0x0083, 0x0084


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


# kendi kopyası: argtypes ayarı uygulamanın başka yerlerindeki windll.user32'yi etkilemesin
user32 = ctypes.WinDLL("user32")
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
dwmapi = ctypes.WinDLL("dwmapi")
dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def dwm(widget, attr, value):
    """Windows 10'da olmayan öznitelikler hata kodu döner, etkisizdir."""
    if QGuiApplication.platformName() == "windows":
        v = ctypes.c_int(value)
        dwmapi.DwmSetWindowAttribute(int(widget.winId()), attr, ctypes.byref(v), 4)


class FramelessWindow(QMainWindow):
    titlebar = None

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
                            | Qt.WindowType.WindowMinMaxButtonsHint)

    def _native_frame(self):
        if QGuiApplication.platformName() != "windows":
            return
        hwnd = int(self.winId())
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        want = ctypes.c_long(style | STYLES).value
        if want != style:
            user32.SetWindowLongW(hwnd, GWL_STYLE, want)
            # NOSIZE | NOMOVE | NOZORDER | NOACTIVATE | FRAMECHANGED
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
        dwm(self, 33, 2)                # Windows 11: yuvarlak köşe

    def showEvent(self, e):
        super().showEvent(e)
        self._native_frame()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.WindowStateChange:
            if self.titlebar is not None:
                self.titlebar.set_maximized(self.isMaximized())
            QTimer.singleShot(0, self._native_frame)
        super().changeEvent(e)

    def nativeEvent(self, kind, message):
        if bytes(kind) != b"windows_generic_MSG":
            return False, 0
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_NCCALCSIZE and msg.wParam:
            if user32.IsZoomed(msg.hWnd):       # büyütülmüş pencere ekran dışına taşmasın
                mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
                if user32.GetMonitorInfoW(user32.MonitorFromWindow(msg.hWnd, 2), ctypes.byref(mi)):
                    r = wintypes.RECT.from_address(msg.lParam)
                    r.left, r.top, r.right, r.bottom = (mi.rcWork.left, mi.rcWork.top, mi.rcWork.right,
                                                        mi.rcWork.bottom)
            return True, 0
        if msg.message == WM_NCHITTEST:
            pos = QCursor.pos()
            if not self.isMaximized():
                g, m = self.frameGeometry(), 6
                x = -1 if pos.x() <= g.left() + m else 1 if pos.x() >= g.right() - m else 0
                y = -1 if pos.y() <= g.top() + m else 1 if pos.y() >= g.bottom() - m else 0
                code = {(-1, -1): 13, (1, -1): 14, (-1, 1): 16, (1, 1): 17,
                        (-1, 0): 10, (1, 0): 11, (0, -1): 12, (0, 1): 15}.get((x, y))
                if code:
                    return True, code
            tb = self.titlebar
            if tb is not None:
                p = tb.mapFromGlobal(pos)
                if tb.rect().contains(p) and tb.is_drag_area(p):
                    return True, 2              # HTCAPTION
        return False, 0
