"""Arka planda çalışma: görev çubuğu simgesi, Windows açılınca başlama, güncelleme bildirimleri.

Pencere kapatılınca tamga simgeye çekilir ve denetimlere devam eder (tamga uygulamaları saatte bir, diğer
uygulamalar 3 saatte bir, Windows 6 saatte bir). Yeni bir güncelleme çıkınca bildirim gösterir; aynı güncelleme için
bir kez. Windows açılışında `--tray` ile pencere açılmadan başlar."""
import sys

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from .config import asset, prefs
from .i18n import t

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "tamga"
TRAY_ARG = "--tray"


# --- Windows açılınca başla -------------------------------------------------------

def can_autostart():
    """Yalnızca kurulu tamga.exe kendini başlangıca ekler (kaynaktan çalışırken python.exe eklenmesin)."""
    return bool(getattr(sys, "frozen", False))


def autostart_command():
    return f'"{sys.executable}" {TRAY_ARG}'


def autostart_enabled():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return bool(winreg.QueryValueEx(k, RUN_NAME)[0])
    except OSError:
        return False


def set_autostart(on):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except OSError:
                    pass
        return True
    except OSError:
        return False


def sync_autostart():
    """Kayıtlı komut eski bir konumu gösteriyorsa (tamga taşındı / yeniden kuruldu) düzelt."""
    if not can_autostart() or not prefs.get("autostart", True):
        return
    set_autostart(True)


# --- bildirim kaydı -----------------------------------------------------------

def fresh(keys):
    """Daha önce bildirilmemiş güncellemeler. Anahtar "kaynak:kimlik:sürüm": aynı sürüm bir kez bildirilir,
    yeni sürüm gelince yeniden. Artık bekleyen olmayan anahtarlar kayıttan düşer."""
    seen = set(prefs.get("notified") or [])
    keys = set(keys)
    new = keys - seen
    prefs.set("notified", sorted(keys))
    return new


class Tray(QObject):
    open_tab = pyqtSignal(int)      # bildirime tıklanınca: hangi sekme
    check = pyqtSignal()
    quit = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.icon = QSystemTrayIcon(QIcon(asset("logo.ico")), self)
        self.icon.setToolTip("tamga")
        self.menu = QMenu()
        self.menu.addAction(t("tray_open"), lambda: self.open_tab.emit(-1))
        self.menu.addAction(t("check"), self.check.emit)
        self.menu.addSeparator()
        self.menu.addAction(t("tray_quit"), self.quit.emit)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        self.icon.messageClicked.connect(lambda: self.open_tab.emit(self.last_tab))
        self.last_tab = -1

    def available(self):
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show(self):
        if self.available():
            self.icon.show()

    def hide(self):
        self.icon.hide()

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.open_tab.emit(-1)

    def set_count(self, n):
        self.icon.setToolTip("tamga" + (f"  ·  {t('tray_updates', n=n)}" if n else ""))

    def notify(self, title, text, tab=-1):
        self.last_tab = tab
        if self.icon.isVisible():
            self.icon.showMessage(title, text, QIcon(asset("logo.ico")), 8000)


def keep_running():
    """Pencere kapatılınca arka planda kalsın mı."""
    return bool(prefs.get("tray", True)) and QSystemTrayIcon.isSystemTrayAvailable()


def started_in_tray(argv=None):
    return TRAY_ARG in (argv if argv is not None else sys.argv)
