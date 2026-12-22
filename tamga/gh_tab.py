"""tamga uygulamaları sekmesinde "GitHub'dan eklenenler": kullanıcının eklediği depolar, son sürüm, indir ve kur."""
import os
import threading
import time

from PyQt6.QtCore import QObject, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
                             QProgressBar, QPushButton, QVBoxLayout)

from . import ghapps as G
from . import github
from . import history as H
from . import winget as W
from .config import DOWNLOAD_DIR, prefs
from .glass import Menu
from .i18n import t


class GhCard(QFrame):
    def __init__(self, item, sec):
        super().__init__()
        from .window import fmt_size
        self.item, self.sec = item, sec
        repo = item["repo"]
        rel = sec.rel.get(repo) or {}
        inst, newer = G.state(item, rel, sec.arp)
        job = sec.jobs.get(repo)
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 11, 14, 11)
        lay.setSpacing(14)
        ic = QLabel()
        ic.setFixedSize(40, 40)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setPixmap(sec.win.pkg_icon({"icon": (inst or {}).get("icon", ""), "name": item.get("name") or repo}))
        lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
        mid = QVBoxLayout()
        mid.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(10)
        name = QLabel(item.get("name") or repo.split("/")[-1])
        name.setObjectName("AppName")
        top.addWidget(name)
        src = QLabel(repo)
        src.setObjectName("Muted")
        top.addWidget(src)
        top.addStretch(1)
        mid.addLayout(top)
        parts, state = [], ""
        rv = rel.get("version", "")
        if inst:
            parts.append(t("installed_v", v=inst["version"]))
            if newer and rv:
                parts.append(t("new_v", v=rv))
                state = "new"
            elif rv:
                parts.append(t("up_to_date"))
        else:
            parts.append(t("gh_not_found"))
            if rv:
                parts.append(t("latest_v", v=rv))
        if rv and fmt_size(rel.get("size")) and (newer or not inst):
            parts.append(fmt_size(rel.get("size")))
        err = rel.get("error")
        if err:
            parts.append(t({"none": "no_release", "rate": "rate_error"}.get(err, "net_error")))
            state = state or "err"
        elif rv and not G.asset_ok(rel.get("asset_name")):
            parts.append(t("gh_no_installer"))
        if repo in sec.failed:
            parts.append(t(sec.failed[repo]))
            state = "err"
        st = QLabel("  ·  ".join(parts))
        st.setObjectName("Status")
        st.setWordWrap(True)
        st.setProperty("state", state)
        mid.addWidget(st)
        self.status = st
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        self.bar.setVisible(bool(job))
        if job:
            if job.get("p", -1) >= 0 and job["phase"] == "download":
                self.bar.setValue(job["p"])
            else:
                self.bar.setRange(0, 0)
        mid.addWidget(self.bar)
        lay.addLayout(mid, 1)

        more = QPushButton(t("gh_more"))
        more.setObjectName("Link")
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.setEnabled(not job)
        more.clicked.connect(lambda: self._menu(more))
        lay.addWidget(more)
        act = QPushButton()
        act.setObjectName("Primary")
        act.setCursor(Qt.CursorShape.PointingHandCursor)
        can = bool(rel.get("asset_url")) and G.asset_ok(rel.get("asset_name")) and newer
        if job:
            act.setEnabled(False)
            p = job.get("p", -1)
            act.setText(t("downloading", p=(f"%{p // 10}" if p >= 0 else "")) if job["phase"] == "download"
                        else t("gh_installing"))
        else:
            act.setText(t("update") if inst else t("install"))
        act.setVisible(can or bool(job))
        act.clicked.connect(lambda: sec.install(repo))
        lay.addWidget(act)
        self.btn = act

    def _menu(self, btn):
        repo = self.item["repo"]
        rel = self.sec.rel.get(repo) or {}
        m = Menu(self)
        m.addAction(t("releases_page"), lambda: QDesktopServices.openUrl(
            QUrl(rel.get("page") or f"https://github.com/{repo}/releases")))
        m.addAction(t("gh_remove"), lambda: self.sec.remove(repo))
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))


class GhSection(QObject):
    got = pyqtSignal(str, dict)
    done_check = pyqtSignal(dict)
    progress = pyqtSignal(str, int, int)
    downloaded = pyqtSignal(str, str)
    failed_dl = pyqtSignal(str)

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.rel = dict(prefs.get("gh_releases") or {})
        self.arp = {}
        self.jobs = {}              # depo -> {phase, p}
        self.failed = {}            # depo -> i18n anahtarı
        self.procs = {}             # depo -> (tutamaç, dosya, eski sürüm)
        self.checking = False
        self.got.connect(self._on_got)
        self.done_check.connect(self._on_done)
        self.progress.connect(self._on_progress)
        self.downloaded.connect(self._on_downloaded)
        self.failed_dl.connect(self._on_failed)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)

    # -- arayüz
    def build(self, lay):
        hrow = QHBoxLayout()
        hrow.setSpacing(8)
        hrow.addWidget(self.win._section(t("gh_title")))
        hrow.addStretch(1)
        b = QPushButton(t("gh_add"))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(self.ask_add)
        hrow.addWidget(b, 0, Qt.AlignmentFlag.AlignBottom)
        lay.addLayout(hrow)
        self.box = QVBoxLayout()
        self.box.setSpacing(6)
        lay.addLayout(self.box)
        self.hint = QLabel(t("gh_hint"))
        self.hint.setObjectName("Muted")
        self.hint.setWordWrap(True)
        self.hint.setContentsMargins(4, 0, 4, 0)
        lay.addWidget(self.hint)
        self.fill()

    def fill(self):
        try:
            while self.box.count():
                w = self.box.takeAt(0).widget()
                if w:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()
        except RuntimeError:
            return
        self.cards = {}
        for it in G.items():
            c = GhCard(it, self)
            self.cards[it["repo"]] = c
            self.box.addWidget(c)
        self.hint.setVisible(not G.items())

    def pending(self):
        """Güncellemesi olanlar: [(depo, ad, yeni sürüm)] (bildirimler için)."""
        out = []
        for it in G.items():
            rel = self.rel.get(it["repo"]) or {}
            inst, newer = G.state(it, rel, self.arp)
            if inst and newer and rel.get("version"):
                out.append((it["repo"], it.get("name") or it["repo"], rel["version"]))
        return out

    # -- ekle / çıkar
    def ask_add(self):
        text, ok = QInputDialog.getText(self.win, t("gh_add"), t("gh_add_prompt"), QLineEdit.EchoMode.Normal, "")
        if not ok:
            return
        repo = G.parse_repo(text)
        if not repo:
            QMessageBox.information(self.win, "tamga", t("gh_bad_repo"))
            return
        self.add(repo)

    def add(self, repo):
        if not G.add(repo):
            return
        self.fill()
        self.check([repo])

    def remove(self, repo):
        G.remove(repo)
        self.rel.pop(repo, None)
        self._save()
        self.fill()

    # -- denetim
    def check(self, only=None):
        if self.checking and not only:
            return
        repos = only or [x["repo"] for x in G.items()]
        if not repos:
            return
        self.checking = True

        def work():
            for r in repos:
                self.got.emit(r, G.latest(r))
            self.done_check.emit({"arp": W.arp()})
        threading.Thread(target=work, daemon=True).start()

    def _on_got(self, repo, info):
        if info.get("error") in ("net", "rate") and (self.rel.get(repo) or {}).get("version"):
            info = dict(self.rel[repo], error=info["error"])
        self.rel[repo] = info

    def _on_done(self, d):
        self.checking = False
        self.arp = d.get("arp") or {}
        self._save()
        self.fill()
        self.win._notify_updates()

    def _save(self):
        prefs.set("gh_releases", {k: {x: y for x, y in v.items() if x != "error" or y == "none"}
                                  for k, v in self.rel.items()})

    # -- kur
    def install(self, repo):
        rel = self.rel.get(repo) or {}
        url = rel.get("asset_url")
        if not url or repo in self.jobs or not G.asset_ok(rel.get("asset_name")):
            return
        it = next((x for x in G.items() if x["repo"] == repo), {"repo": repo})
        inst, _ = G.state(it, rel, self.arp)
        dest = os.path.join(DOWNLOAD_DIR, "github", G.safe_name(rel.get("asset_name")))
        self.jobs[repo] = {"phase": "download", "p": -1, "old": (inst or {}).get("version", ""),
                           "new": rel.get("version", "")}
        self.failed.pop(repo, None)
        self.fill()

        def work():
            last = [0.0]

            def prog(got, total):
                now = time.monotonic()
                if now - last[0] > 0.15 or got == total:
                    last[0] = now
                    self.progress.emit(repo, got, total)
            try:
                github.download(url, dest, prog)
                self.downloaded.emit(repo, dest)
            except Exception:
                self.failed_dl.emit(repo)
        threading.Thread(target=work, daemon=True).start()

    def _on_progress(self, repo, got, total):
        job = self.jobs.get(repo)
        if job:
            job["p"] = int(got * 1000 / total) if total else -1
            card = self.cards.get(repo)
            try:
                if card and job["p"] >= 0:
                    card.bar.setRange(0, 1000)
                    card.bar.setValue(job["p"])
            except RuntimeError:
                pass

    def _on_downloaded(self, repo, path):
        f, params = G.installer_command(path)
        h, err = W.run_elevated(f, params, verb="open", show=1)
        job = self.jobs.get(repo) or {}
        if not h:
            self.jobs.pop(repo, None)
            self.failed[repo] = "wg_err_denied" if err == W.DENIED else "inst_failed"
            self.fill()
            return
        self.procs[repo] = (h, path, job)
        job["phase"] = "install"
        self.timer.start(1000)
        self.fill()

    def _poll(self):
        for repo, (h, path, job) in list(self.procs.items()):
            if W.proc_running(h):
                continue
            import ctypes
            code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            W.proc_close(h)
            del self.procs[repo]
            self.jobs.pop(repo, None)
            try:
                os.remove(path)
            except OSError:
                pass
            ok = code.value in (0, 3010, 1641)      # 3010 / 1641: yeniden başlatınca tamamlanır
            name = next((x.get("name") for x in G.items() if x["repo"] == repo), repo)
            H.add("github", name, job.get("old", ""), job.get("new", ""), ok,
                  "" if ok else W.code_hex(W._signed(code.value)))
            if not ok:
                self.failed[repo] = "inst_failed"
            self.check([repo])                      # kurulu sürümü yeniden oku
        if not self.procs:
            self.timer.stop()
        self.fill()

    def _on_failed(self, repo):
        self.jobs.pop(repo, None)
        self.failed[repo] = "dl_failed"
        self.fill()
