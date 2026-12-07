"""Ekran kartları ve sürücüleri.

Kurulu kartlar ve sürücü sürümleri Windows'tan (Win32_VideoController). NVIDIA'da en yeni sürücü NVIDIA'nın kendi
sürücü sitesinin kullandığı arama servisinden bulunur (resmî bir arayüz değil: bozulursa yalnızca kurulu sürüm görünür).
AMD ve Intel herkese açık bir arama sunmuyor: kurulu sürüm ve üreticinin kendi güncelleme aracı."""
import json
import os
import re
import subprocess
import urllib.request
import xml.etree.ElementTree as ET

from . import __version__
from .winget import NO_WINDOW

UA = f"tamga/{__version__}"
NV_LOOKUP = "https://www.nvidia.com/Download/API/lookupValueSearch.aspx?TypeID=3"
NV_DRIVER = ("https://gfwsl.geforce.com/services_toolkit/services/com/nvidia/services/AjaxDriverService.php"
             "?func=DriverManualLookup&psid={psid}&pfid={pfid}&osID=57&languageCode=1033&isWHQL=1&dch=1&upCRD=0"
             "&sort1=0&numberOfResults=1")
PAGES = {
    "nvidia": "https://www.nvidia.com/drivers",
    "amd": "https://www.amd.com/support/download/drivers.html",
    "intel": "https://www.intel.com/content/www/us/en/support/detect.html",
}
# üreticinin kendi güncelleme aracı (kuruluysa "aç")
TOOLS = {
    "nvidia": [r"%ProgramFiles%\NVIDIA Corporation\NVIDIA App\CEF\NVIDIA App.exe",
               r"%ProgramFiles%\NVIDIA Corporation\NVIDIA GeForce Experience\NVIDIA GeForce Experience.exe"],
    "amd": [r"%ProgramFiles%\AMD\CNext\CNext\RadeonSoftware.exe"],
    "intel": [r"%ProgramFiles(x86)%\Intel\Driver and Support Assistant\DSATray.exe"],
}

_PS = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
@(Get-CimInstance Win32_VideoController | ForEach-Object {
  [pscustomobject]@{ name = [string]$_.Name; version = [string]$_.DriverVersion; pnp = [string]$_.PNPDeviceID
    date = $(if ($_.DriverDate) { $_.DriverDate.ToString('yyyy-MM-dd') } else { '' }) } }) | ConvertTo-Json -Compress
"""


def vendor(pnp, name=""):
    p = (pnp or "").upper()
    if "VEN_10DE" in p or "NVIDIA" in name.upper():
        return "nvidia"
    if "VEN_1002" in p or re.search(r"\bAMD\b|RADEON", name.upper()):
        return "amd"
    if "VEN_8086" in p or "INTEL" in name.upper():
        return "intel"
    return ""


def nvidia_version(win_ver):
    """Windows'un sürücü sürümünden NVIDIA'nınki: 32.0.16.2124 -> 621.24 (son iki parçanın son beş hanesi)."""
    parts = (win_ver or "").split(".")
    if len(parts) < 4:
        return ""
    digits = (parts[2] + parts[3].zfill(4))[-5:]
    return f"{int(digits[:3])}.{digits[3:]}" if len(digits) == 5 and digits.isdigit() else ""


def parse_adapters(text):
    try:
        d = json.loads((text or "").strip() or "[]")
    except ValueError:
        return []
    if isinstance(d, dict):
        d = [d]
    out = []
    for a in d if isinstance(d, list) else []:
        if not isinstance(a, dict) or not a.get("name"):
            continue
        if "basic display" in a["name"].lower() or "remote" in a["name"].lower():
            continue                        # Microsoft'un temel sürücüsü / uzak masaüstü
        v = vendor(a.get("pnp"), a["name"])
        out.append({"name": a["name"].strip(), "vendor": v, "date": a.get("date") or "",
                    "version": nvidia_version(a.get("version")) if v == "nvidia" else (a.get("version") or ""),
                    "win_version": a.get("version") or ""})
    return out


def adapters():
    import base64
    enc = base64.b64encode(_PS.encode("utf-16-le")).decode()
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
                           capture_output=True, timeout=60, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return parse_adapters(p.stdout.decode("utf-8", "replace"))


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def nv_product(name, xml_bytes):
    """NVIDIA ürün listesinde kartın (pfid, psid)'si: "NVIDIA " öneki atılıp ad eşleşir."""
    want = re.sub(r"^nvidia\s+", "", name.strip(), flags=re.I).lower()
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return None
    for v in root.iter():
        if v.tag.lower() != "lookupvalue":
            continue
        n = (v.findtext("Name") or "").strip().lower()
        if n == want:
            return v.findtext("Value"), v.get("ParentID")
    return None


def nv_parse_driver(data):
    try:
        d = json.loads(data)
        info = d["IDS"][0]["downloadInfo"]
    except (ValueError, KeyError, IndexError, TypeError):
        return {}
    from urllib.parse import unquote
    return {"version": str(info.get("Version") or ""), "date": str(info.get("ReleaseDateTime") or ""),
            "url": str(info.get("DownloadURL") or ""), "size": str(info.get("DownloadURLFileSize") or ""),
            "title": unquote(str(info.get("Name") or "")), "page": str(info.get("DetailsURL") or "")}


def nv_latest(name, cache=None):
    """-> {version, date, url, size, title} ya da {} (bulunamadı / ağ yok). cache: ad -> [pfid, psid]."""
    ids = (cache or {}).get(name)
    try:
        if not ids:
            ids = nv_product(name, _get(NV_LOOKUP))
            if not ids or not ids[0] or not ids[1]:
                return {}
            if cache is not None:
                cache[name] = list(ids)
        return nv_parse_driver(_get(NV_DRIVER.format(pfid=ids[0], psid=ids[1])))
    except Exception:
        return {}


def tool(v):
    for p in TOOLS.get(v, []):
        p = os.path.expandvars(p)
        if os.path.isfile(p):
            return p
    return ""


def newer(remote, local):
    def key(s):
        return tuple(int(x) for x in re.findall(r"\d+", s or ""))
    return bool(remote and local) and key(remote) > key(local)
