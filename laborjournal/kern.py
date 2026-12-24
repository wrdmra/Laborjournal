"""Datenmodell und Ablage des Journals (ohne Oberfläche). Gerechnet wird mit ``peakwerk.ansatz``.

Ablage: ``<Journal>/molekuele.json``, ``<Journal>/Experimente/LJ-001/reaktion.json`` und daneben ``Daten/`` mit den
Messdateien. Gelöschtes wandert nach ``<Journal>/Papierkorb``."""

from __future__ import annotations

import json
import os
import re
import shutil
import zipfile
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path

from peakwerk import ansatz
from peakwerk.ansatz import EDUKT, KATALYSATOR, LOESUNGSMITTEL, PRODUKT, REAGENZ
from peakwerk.fileio import write_text

GRUPPEN = {EDUKT: "Edukte", REAGENZ: "Reagenzien", KATALYSATOR: "Katalysatoren", LOESUNGSMITTEL: "Lösungsmittel",
           PRODUKT: "Produkte"}
STATUS = ("Geplant", "Läuft", "Abgeschlossen", "Fehlgeschlagen")
BACKUPS = 14  # so viele Sicherungen bleiben im Backup-Ordner


# ------------------------------------------------------------------ Stoffe
@dataclass
class Stoff(ansatz.Row):
    """Zeile der Reaktion und Eintrag der Molekülliste. ``conc``/``solvent``: Lösung, z. B. 2,5 M in Hexan."""
    cas: str = ""
    solvent: str = ""
    ref: bool = False  # Bezug (1,00 Äq.)


def loesung(s: Stoff) -> str:
    if s.conc is None:
        return ""
    return f"{s.conc:g} M".replace(".", ",") + (f" in {s.solvent}" if s.solvent else "")


_EINHEITEN = {
    "masse": {"": ("mg", 1), "mg": ("mg", 1), "g": ("g", 1), "kg": ("g", 1000), "µg": ("mg", 0.001)},
    "volumen": {"": ("ml", 1), "ml": ("ml", 1), "µl": ("ul", 1), "l": ("ml", 1000)},
    "n": {"": ("n", 1), "mmol": ("n", 1), "mol": ("n", 1000), "µmol": ("n", 0.001)},
    "eq": {"": ("eq", 1), "äq": ("eq", 1), "äq.": ("eq", 1), "eq": ("eq", 1), "mol-%": ("molpct", 1),
           "mol%": ("molpct", 1), "%": ("molpct", 1)},
}


def lies_menge(text: str, groesse: str) -> tuple[str, float | None]:
    """„1,2 g“ → ``("g", 1.2)``; ohne Einheit gelten mg, mL, mmol bzw. Äquivalente. Leer löscht die Vorgabe."""
    text = text.strip()
    if not text:
        return "", None
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?|[.,]\d+)\s*(\D*)", text)
    einheit = _EINHEITEN[groesse].get(m[2].lower().replace("μ", "µ").replace("u", "µ").strip()) if m else None
    if einheit is None or not (wert := float(m[1].replace(",", "."))):
        raise ValueError(f"Nicht lesbar: „{text}“ (Beispiel: {dict(masse='1,2 g', volumen='250 µL', n='5 mmol', eq='1,1')[groesse]})")
    return einheit[0], wert * einheit[1]


def rechne(rows: list[Stoff]) -> ansatz.Result:
    return ansatz.calculate(rows, next((i for i, r in enumerate(rows) if r.ref), None))


def setze_bezug(rows: list[Stoff], neu: Stoff | None) -> None:
    """Bezug wechseln, ohne eine Menge zu ändern: der neue Bezug bekommt seine Stoffmenge als Vorgabe, die
    Äquivalente der übrigen Zeilen werden umgerechnet."""
    res = rechne(rows)
    eq = None
    if neu is not None:
        out = next(o for r, o in zip(rows, res.rows) if r is neu)
        eq = out.eq
        if neu.given in ("eq", "molpct"):
            if neu.value and eq is None:  # noch keine Mengen eingetragen
                eq = neu.value * (0.01 if neu.given == "molpct" else 1)
            neu.given, neu.value = ("n", out.n) if out.n else ("", None)
    for r in rows:
        r.ref = r is neu
        if eq and r.given in ("eq", "molpct") and r.value is not None:
            r.value /= eq


def _ersatzbezug(rows: list[Stoff], weg: Stoff) -> None:
    if weg.ref:
        setze_bezug(rows, next((r for r in rows if r is not weg and r.role == EDUKT), None))


def entferne(rows: list[Stoff], s: Stoff) -> None:
    _ersatzbezug(rows, s)
    rows[:] = [r for r in rows if r is not s]


def setze_ein(rows: list[Stoff], s: Stoff, rolle: str, platz: int | None = None) -> None:
    """Neuen Stoff in eine Gruppe setzen oder einen vorhandenen dorthin verschieben (``platz`` innerhalb der Gruppe)."""
    if any(r is s for r in rows):
        if rolle in (LOESUNGSMITTEL, PRODUKT):
            _ersatzbezug(rows, s)
        if platz is not None and s.role == rolle:
            platz -= next(i for i, r in enumerate(r for r in rows if r.role == rolle) if r is s) < platz
        rows[:] = [r for r in rows if r is not s]
        if PRODUKT in (rolle, s.role) and rolle != s.role:
            s.given, s.value = "", None  # isolierte Ausbeute ist keine Einwaage und umgekehrt
    s.role = rolle
    gruppen = {g: [r for r in rows if r.role == g] for g in GRUPPEN}
    gruppen[rolle].insert(len(rows) if platz is None else platz, s)
    rows[:] = [r for g in gruppen.values() for r in g]
    if rolle == EDUKT and not any(r.ref for r in rows):
        setze_bezug(rows, s)


# ------------------------------------------------------------------ Experiment
def jetzt() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class Schritt:
    text: str = ""
    temperatur: str = ""
    start: str = ""
    ende: str = ""  # leer = läuft noch

    def dauer(self) -> str:
        ende = datetime.fromisoformat(self.ende) if self.ende else datetime.now().astimezone()
        s = max(0, int((ende - datetime.fromisoformat(self.start)).total_seconds()))
        return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def _bekannt(cls, d: dict) -> dict:
    return {f.name: d[f.name] for f in fields(cls) if f.name in d}


@dataclass
class Experiment:
    id: str
    name: str = ""
    angelegt: str = field(default_factory=jetzt)
    status: str = STATUS[0]
    temperatur: str = ""
    zeit: str = ""
    text: str = ""
    rows: list[Stoff] = field(default_factory=list)
    schritte: list[Schritt] = field(default_factory=list)
    analysen: dict[str, str] = field(default_factory=dict)  # Dateiname in Daten/ → Bezeichnung

    @classmethod
    def from_dict(cls, d: dict) -> "Experiment":
        e = cls(**_bekannt(cls, d))
        e.rows = [Stoff.from_dict(r) for r in e.rows]
        e.schritte = [Schritt(**_bekannt(Schritt, s)) for s in e.schritte]
        return e

    def schema(self) -> str:
        """Reaktionsschema als SVG; ``ValueError``, solange Edukt oder Produkt fehlt."""
        return ansatz.scheme_svg(self.rows, rechne(self.rows), "", self.temperatur, self.zeit)


# ------------------------------------------------------------------ Ablage
class Journal:
    def __init__(self, ordner: Path) -> None:
        self.ordner = Path(ordner)
        self.experimente: dict[str, Experiment] = {}
        self.fehler: list[str] = []  # nicht lesbare Dateien; sie werden nie überschrieben
        self._basis.mkdir(parents=True, exist_ok=True)
        # shortcut: alle Experimente liegen im Speicher, Index nachrüsten ab einigen tausend Reaktionen
        for f in sorted(self._basis.glob("*/reaktion.json")):
            try:
                e = Experiment.from_dict(json.loads(f.read_text(encoding="utf-8")))
                e.id = f.parent.name
                self.experimente[e.id] = e
            except (OSError, ValueError, TypeError, AttributeError) as err:
                self.fehler.append(f"{f}: {err}")
        self.molekuele: list[Stoff] = []
        self._molekuele_lesbar = True
        if self._molekueldatei.exists():
            try:
                self.molekuele = [Stoff.from_dict(d) for d in json.loads(self._molekueldatei.read_text(encoding="utf-8"))]
            except (OSError, ValueError, TypeError, AttributeError) as err:
                self._molekuele_lesbar = False
                self.fehler.append(f"{self._molekueldatei}: {err}")

    @property
    def _basis(self) -> Path:
        return self.ordner / "Experimente"

    @property
    def _molekueldatei(self) -> Path:
        return self.ordner / "molekuele.json"

    def neu(self, name: str = "") -> Experiment:
        nummern = [int(m[1]) for d in (self._basis, self.ordner / "Papierkorb") if d.is_dir()
                   for p in d.iterdir() if (m := re.match(r"LJ-(\d+)", p.name))]
        e = Experiment(f"LJ-{max(nummern, default=0) + 1:03d}", name)
        (self._basis / e.id).mkdir()
        self.speichere(e)
        self.experimente[e.id] = e
        return e

    def speichere(self, e: Experiment) -> None:
        write_text(self._basis / e.id / "reaktion.json", json.dumps(asdict(e), ensure_ascii=False, indent=1))

    def speichere_molekuele(self) -> None:
        if not self._molekuele_lesbar:
            raise OSError(f"{self._molekueldatei} ist beschädigt und wird nicht überschrieben.")
        write_text(self._molekueldatei, json.dumps([asdict(m) for m in self.molekuele], ensure_ascii=False, indent=1))

    def loesche(self, e: Experiment) -> None:
        (self.ordner / "Papierkorb").mkdir(exist_ok=True)
        shutil.move(self._basis / e.id, self.ordner / "Papierkorb" / e.id)
        del self.experimente[e.id]

    # -------------------------------------------------------------- Messdaten
    def daten(self, e: Experiment) -> Path:
        return self._basis / e.id / "Daten"

    def dateien(self, e: Experiment) -> list[Path]:
        d = self.daten(e)
        return sorted(d.iterdir(), key=lambda p: p.name.lower()) if d.is_dir() else []

    def haenge_an(self, e: Experiment, quelle: Path) -> Path:
        """Datei oder Ordner (z. B. Bruker-Experiment) in das Experiment kopieren; das Original bleibt unberührt."""
        quelle = Path(quelle).resolve()
        if self.ordner.resolve().is_relative_to(quelle):
            raise ValueError("Dieser Ordner enthält das Laborjournal selbst.")
        ziel_dir = self.daten(e)
        ziel_dir.mkdir(exist_ok=True)
        # Bruker nennt seine Ordner nur „1“, „10“ …: Probenname davor
        name = f"{quelle.parent.name}_{quelle.name}" if quelle.is_dir() and quelle.name.isdigit() else quelle.name
        ziel, n = ziel_dir / name, 2
        while ziel.exists():
            ziel = ziel_dir / (f"{name} ({n})" if quelle.is_dir() else f"{Path(name).stem} ({n}){Path(name).suffix}")
            n += 1
        (shutil.copytree if quelle.is_dir() else shutil.copy2)(quelle, ziel)
        return ziel

    def entferne_datei(self, e: Experiment, datei: Path) -> None:
        korb = self.ordner / "Papierkorb" / f"{e.id}-Daten-{datetime.now():%Y%m%d-%H%M%S-%f}"
        korb.mkdir(parents=True)
        shutil.move(datei, korb / datei.name)
        e.analysen.pop(datei.name, None)


# ------------------------------------------------------------------ Backup
_BACKUP = re.compile(r"Laborjournal_\d{8}-\d{6}\.zip")


def sicherungen(ziel: Path) -> list[Path]:
    """Vorhandene Backups, neueste zuerst."""
    return sorted((p for p in Path(ziel).iterdir() if _BACKUP.fullmatch(p.name)), reverse=True)


def sichere(ordner: Path, ziel: Path) -> Path:
    """Ganzes Journal als ZIP nach ``ziel`` (z. B. OneDrive-Ordner); ältere als die letzten ``BACKUPS`` entfallen."""
    ordner, ziel = Path(ordner).resolve(), Path(ziel).resolve()
    if ziel.is_relative_to(ordner):
        raise ValueError("Der Backup-Ordner darf nicht im Journal-Ordner liegen.")
    datei = ziel / f"Laborjournal_{datetime.now():%Y%m%d-%H%M%S}.zip"
    teil = ziel / "Laborjournal.zip.part"  # fester Name: Rest eines abgebrochenen Backups wird überschrieben
    with zipfile.ZipFile(teil, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        for p in sorted(ordner.rglob("*")):
            if p.name == "journal.lock":
                continue
            try:
                z.write(p, p.relative_to(ordner))
            except FileNotFoundError:
                if not p.name.startswith("tmp"):  # Zwischendatei des automatischen Speicherns, schon ersetzt
                    raise
    os.replace(teil, datei)
    for alt in sicherungen(ziel)[BACKUPS:]:
        alt.unlink(missing_ok=True)
    return datei


def stelle_her(datei: Path, ziel: Path) -> None:
    """Backup in einen leeren Ordner entpacken; bestehende Daten werden nie überschrieben."""
    ziel = Path(ziel)
    if ziel.exists() and any(ziel.iterdir()):
        raise ValueError("Bitte einen leeren Ordner wählen, damit nichts überschrieben wird.")
    with zipfile.ZipFile(datei) as z:
        if not any(n.startswith("Experimente/") for n in z.namelist()):
            raise ValueError("Diese ZIP-Datei ist kein Laborjournal-Backup.")
        z.extractall(ziel)
