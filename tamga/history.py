"""Güncelleme geçmişi: ne zaman neyin güncellendiği, neyin güncellenemediği (%LOCALAPPDATA%\\tamga\\history.json).

Bir şey bozulduğunda "dün ne değişti?" sorusunun cevabı. En yeni başta, en fazla 500 kayıt."""
import json
import os
import threading
import time

from .config import DATA_DIR

PATH = os.path.join(DATA_DIR, "history.json")
LIMIT = 500
_lock = threading.Lock()


def load():
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
        return [e for e in d if isinstance(e, dict)] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def add(source, name, old="", new="", ok=True, note=""):
    """source: family | github | winget | windows | driver | self."""
    e = {"t": time.time(), "source": source, "name": name, "old": old or "", "new": new or "", "ok": bool(ok),
         "note": note or ""}
    with _lock:
        items = [e] + load()
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(PATH + ".tmp", "w", encoding="utf-8") as f:
                json.dump(items[:LIMIT], f, ensure_ascii=False, indent=0)
            os.replace(PATH + ".tmp", PATH)
        except OSError:
            pass
    return e


def clear():
    with _lock:
        try:
            os.remove(PATH)
        except OSError:
            pass
