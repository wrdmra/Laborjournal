"""Neue Version von GitHub holen. Gesendet wird nichts außer der Abfrage selbst; gestartet wird nur ein Installer aus dem
eigenen Repository, dessen Prüfsumme stimmt."""

from __future__ import annotations

import hashlib
import json
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .sprache import t

API = "https://api.github.com/repos/wrdmra/Laborjournal/releases/latest"
HERKUNFT = "https://github.com/wrdmra/Laborjournal/releases/download/"
DATEI = "laborjournal-setup.exe"


@dataclass
class Update:
    version: str
    url: str
    sha256: str


def _zahlen(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.removeprefix("v").split("."))


def suche(fetch, jetzt: str) -> Update | None:
    """Neueres Release oder ``None``. ``LookupError``: nichts veröffentlicht oder Repository privat."""
    try:
        d = json.loads(fetch(API))
        if _zahlen(d["tag_name"]) <= _zahlen(jetzt):
            return None
        a = next(a for a in d["assets"] if a["name"] == DATEI)
        art, _, summe = (a.get("digest") or "").partition(":")
        if not a["browser_download_url"].startswith(HERKUNFT) or art != "sha256" or len(summe) != 64:
            raise ValueError
        return Update(d["tag_name"].removeprefix("v"), a["browser_download_url"], summe)
    except (ValueError, KeyError, TypeError, StopIteration) as e:
        raise ConnectionError(t("Die Antwort von GitHub ist nicht lesbar.")) from e


def lade(u: Update, oeffne=urllib.request.urlopen) -> Path:
    ziel = Path(tempfile.gettempdir()) / "laborjournal-update" / DATEI  # fester Ort: das nächste Update ersetzt die Datei
    ziel.parent.mkdir(exist_ok=True)
    summe = hashlib.sha256()
    with oeffne(urllib.request.Request(u.url, headers={"User-Agent": "Laborjournal"}), timeout=30) as r, ziel.open("wb") as f:
        while stueck := r.read(1 << 20):
            summe.update(stueck)
            f.write(stueck)
    if summe.hexdigest() != u.sha256:
        ziel.unlink()
        raise ConnectionError(t("Die geladene Datei ist unvollständig oder verändert."))
    return ziel
