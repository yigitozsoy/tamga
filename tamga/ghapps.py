"""GitHub'dan eklenen uygulamalar: kullanıcı bir depo ekler, tamga son sürümü izler, indirir, kurar.

Kurulu sürüm Windows'un kurulu programlar kaydından (adı depo / kurulum dosyası adıyla eşleşen) okunur.
Kurulum sessiz değil: .msi Windows Installer'ın küçük ilerleme penceresiyle, .exe kendi sihirbazıyla açılır
(her kurulum programının sessiz parametresi farklı; sihirbaz en güvenlisi)."""
import os
import re

from . import apps as A
from . import github
from .config import prefs

KEY = "gh_apps"


def parse_repo(text):
    """"sahibi/adı", "github.com/sahibi/adı" ya da tam adres -> "sahibi/adı" (geçersizse "")."""
    s = (text or "").strip()
    m = re.search(r"github\.com[/:]([\w.-]+)/([\w.-]+)", s, re.I)
    if m:
        owner, name = m.group(1), m.group(2)
    else:
        m = re.fullmatch(r"([\w.-]+)/([\w.-]+)/?", s)
        if not m:
            return ""
        owner, name = m.group(1), m.group(2)
    name = re.sub(r"\.git$", "", name)
    if owner.lower() in ("orgs", "users", "settings") or not name:
        return ""
    return f"{owner}/{name}"


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def candidates(repo, asset_name=""):
    """Kurulu programlar kaydında aranacak adlar: depo adı, kurulum dosyasının sürümden önceki kısmı."""
    out = []
    name = repo.split("/")[-1]
    for c in (name, re.sub(r"[-_.](app|desktop|win|windows|gui)$", "", name, flags=re.I),
              re.split(r"[-_ ]v?\d", asset_name or "")[0]):
        c = _norm(c)
        if len(c) >= 3 and c not in out:
            out.append(c)
    return out


def match_installed(repo, asset_name, arp):
    """arp (winget.arp() biçimi) içinde uygulamanın kaydı: ad tam eşleşir ya da biri ötekiyle başlar."""
    cands = candidates(repo, asset_name)
    best, score = None, 0
    for e in arp.values():
        n = _norm(e.get("name"))
        if not n:
            continue
        for c in cands:
            s = 3 if n == c else 2 if (len(c) >= 4 and n.startswith(c)) else 1 if (len(n) >= 4 and c.startswith(n)) else 0
            if s > score:
                best, score = e, s
    return best


def items():
    return [x for x in (prefs.get(KEY) or []) if isinstance(x, dict) and x.get("repo")]


def add(repo, name=""):
    cur = items()
    if any(x["repo"].lower() == repo.lower() for x in cur):
        return False
    prefs.set(KEY, cur + [{"repo": repo, "name": name or repo.split("/")[-1]}])
    return True


def remove(repo):
    prefs.set(KEY, [x for x in items() if x["repo"].lower() != repo.lower()])


def latest(repo):
    return github.latest(repo, msi=True)


def state(item, rel, arp):
    """Kart için: {installed: Installed-benzeri sözlük ya da None, newer: bool}."""
    e = match_installed(item["repo"], (rel or {}).get("asset_name", ""), arp)
    inst = {"version": A.short(e.get("version") or "") or "?", "icon": e.get("icon", ""), "name": e.get("name", ""),
            "machine": e.get("machine", False)} if e else None
    rv = (rel or {}).get("version", "")
    newer = bool(rv) and (not inst or inst["version"] == "?" or A.is_newer(rv, inst["version"]))
    return inst, newer


def installer_command(path):
    """-> (dosya, parametreler) ShellExecuteEx "open" için."""
    if path.lower().endswith(".msi"):
        return "msiexec.exe", f'/i "{path}" /passive /norestart'
    return path, ""


def asset_ok(name):
    return bool(name) and name.lower().endswith((".exe", ".msi"))


def safe_name(name):
    return os.path.basename(name or "") or "setup.exe"
