"""Geçmiş penceresi: tamga'nın kurduğu / kuramadığı güncellemeler, en yeni üstte."""
import time

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout,
                             QWidget)

from . import history as H
from . import theme
from .frame import dwm
from .i18n import t


def _when(ts):
    lt = time.localtime(ts)
    today = time.localtime()
    if lt.tm_year == today.tm_year and lt.tm_yday == today.tm_yday:
        return t("today") + time.strftime(" %H:%M", lt)
    return time.strftime("%d.%m.%Y %H:%M", lt)


class HistoryDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle(t("history"))
        self.resize(640, 560)
        self.setObjectName("Root")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        top = QHBoxLayout()
        title = QLabel(t("history"))
        title.setObjectName("Section")
        top.addWidget(title)
        top.addStretch(1)
        self.btn_clear = QPushButton(t("history_clear"))
        self.btn_clear.setObjectName("Link")
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.clicked.connect(self._clear)
        top.addWidget(self.btn_clear)
        lay.addLayout(top)
        scroll = QScrollArea()
        scroll.setObjectName("Scroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        scroll.setWidget(body)
        self.lst = QVBoxLayout(body)
        self.lst.setContentsMargins(0, 0, 0, 0)
        self.lst.setSpacing(0)
        lay.addWidget(scroll, 1)
        self.fill()
        dwm(self, 20, 1 if theme.is_dark() else 0)

    def fill(self):
        while self.lst.count():
            w = self.lst.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        items = H.load()
        self.btn_clear.setVisible(bool(items))
        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(0, 4, 0, 4)
        cl.setSpacing(0)
        if not items:
            e = QLabel(t("history_empty"))
            e.setObjectName("Muted")
            e.setContentsMargins(18, 14, 18, 14)
            cl.addWidget(e)
        for i, it in enumerate(items):
            if i:
                d = QFrame()
                d.setObjectName("Divider")
                cl.addWidget(d)
            row = QWidget()
            rl = QVBoxLayout(row)
            rl.setContentsMargins(16, 9, 16, 9)
            rl.setSpacing(1)
            name = QLabel(it.get("name") or "?")
            name.setObjectName("RowName")
            name.setWordWrap(True)
            rl.addWidget(name)
            parts = [_when(float(it.get("t") or 0)), t("hist_src_" + str(it.get("source") or "winget"))]
            if it.get("old") and it.get("new"):
                parts.append(f"{it['old']}  →  {it['new']}")
            elif it.get("new") or it.get("old"):
                parts.append(it.get("new") or it.get("old"))
            parts.append(t("hist_ok") if it.get("ok") else t("hist_fail"))
            if it.get("note"):
                parts.append(it["note"])
            st = QLabel("  ·  ".join(parts))
            st.setObjectName("Status")
            st.setWordWrap(True)
            st.setProperty("state", "" if it.get("ok") else "err")
            rl.addWidget(st)
            cl.addWidget(row)
        self.lst.addWidget(card)
        self.lst.addStretch(1)

    def _clear(self):
        H.clear()
        self.fill()
