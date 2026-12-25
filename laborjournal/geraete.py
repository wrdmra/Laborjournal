"""Messgeräte: neue Messungen aus den Ordnern, in denen die Geräte ablegen (Netzlaufwerk, OneDrive), in die Reaktion übernehmen.

Die Ordner werden nur gelesen, der Inhalt der Dateien dabei nicht. Was schon im Journal liegt, wird wie bei den Fotos an Größe
und Änderungszeit erkannt, bei Messordnern (NMR) an denen der Rohdaten."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from PySide6 import QtCore, QtWidgets
from peakwerk import ordner as peak
from peakwerk import ui

from . import fotos, kern
from .sprache import merke, t

RUHE = 120  # Sekunden: so lange muss eine Messung unverändert sein
HOECHSTENS = 100  # so viele zeigt die Auswahl
DATEIEN = 200_000  # mehr werden je Ordner nicht durchgesehen
ROH = ("fid", "ser", "acqus", "procpar")  # daran hängt ein NMR-Messordner; neu Prozessiertes meldet ihn nicht erneut

ARTEN = {".jdf": "NMR", ".fid": "NMR", ".ft": "NMR", ".ft1": "NMR", ".ft2": "NMR", ".spa": "IR", ".dpt": "IR",
         ".xy": "PXRD", ".xrdml": "PXRD", ".brml": "PXRD", ".ras": "PXRD", ".rasx": "PXRD",
         ".mzml": "MS", ".mzxml": "MS", ".mgf": "MS", ".dsc": "EPR", ".par": "EPR", ".spc": "EPR", ".mpt": "CV", ".pdf": "PDF",
         ".cif": merke("Kristallstruktur"), ".res": merke("Kristallstruktur"), ".ins": merke("Kristallstruktur"),
         ".hkl": merke("Kristallstruktur"), ".fcf": merke("Kristallstruktur"),
         ".csv": merke("Tabelle"), ".txt": merke("Tabelle"), ".dat": merke("Tabelle"), ".asc": merke("Tabelle"),
         ".jdx": merke("Spektrum"), ".dx": merke("Spektrum"), ".jcamp": merke("Spektrum"),
         ".dta": "", ".raw": "", ".cdf": ""}  # Art nicht an der Endung erkennbar


@dataclass
class Messung:
    pfad: Path
    zeit: float
    art: str
    ort: str
    stempel: list[tuple[str, int, int]]  # (Datei, Größe, Änderungszeit)
    experimente: int = 0  # > 1: Probenordner als Ganzes
    im_journal: bool = False


@dataclass
class Fund:
    messungen: list[Messung] = field(default_factory=list)  # neueste zuerst
    neu: int = 0
    laeuft: int = 0  # werden gerade noch geschrieben
    fehlt: list[Path] = field(default_factory=list)  # nicht erreichbare Ordner
    zu_viele: bool = False


def _stempel(pfade) -> list[tuple[str, int, int]]:
    """Frisch gelesen: die Ordnerliste unter Windows hinkt bei gerade geschriebenen Dateien nach."""
    liste = []
    for p in pfade:
        try:
            s = os.stat(p)
        except OSError:
            continue
        liste.append((str(p), s.st_size, int(s.st_mtime)))
    return liste


def unveraendert(m: Messung) -> bool:
    """Vor dem Kopieren: seit der Suche nichts dazugekommen?"""
    return _stempel(p for p, _, _ in m.stempel) == m.stempel


def _partner(p: Path):
    """Zweite Hälfte eines EPR-Paars (.dsc/.dta, .spc/.par)."""
    if endung := kern.BEGLEITER.get(p.suffix.lower()):
        for q in (p.with_suffix(endung), p.with_suffix(endung.upper())):
            if q.is_file():
                return [q]
    return []


def _durchsuche(wurzel: Path, journal: Path, da: set, f: Fund) -> None:
    os.scandir(wurzel).close()  # OSError: Ordner nicht erreichbar
    ergebnis = peak.Result()
    proben: dict[Path, list[Path]] = {}  # Messung → ihre Experimentordner
    dateien = []
    for x in peak.walk(wurzel, ergebnis, max_depth=6, max_files=DATEIEN):
        if x.path.is_relative_to(journal):
            continue
        if x.is_dir:
            # Bruker-Experimente „1“, „10“ … nebeneinander sind eine Probe; shortcut: kommt später eines dazu, wird die ganze Probe
            # erneut angeboten
            probe = x.path.name.isdigit() and x.path != wurzel and x.path.parent != wurzel
            proben.setdefault(x.path.parent if probe else x.path, []).append(x.path)
            continue
        endung = x.path.suffix.lower()
        if x.size and (endung in ARTEN or endung[1:].isdigit()):  # .0, .1 …: OPUS
            dateien.append(x)
    jetzt = time.time()
    ort = lambda p: str(Path(wurzel.name) / p.parent.relative_to(wurzel)) if p != wurzel else str(wurzel.parent)  # noqa: E731

    def melde(m: Messung) -> None:
        # shortcut: allein nach der Änderungszeit; schreibt ein Gerät seltener als alle RUHE Sekunden, ist mehr Wartezeit nötig
        if m.zeit > jetzt - RUHE:
            f.laeuft += 1
            return
        m.im_journal = all((groesse, zeit) in da for _, groesse, zeit in m.stempel)
        f.messungen.append(m)
        f.neu += m.zeit > jetzt - fotos.NEU and not m.im_journal

    for x in dateien:
        endung = x.path.suffix.lower()
        stempel = [(str(x.path), x.size, x.mtime // 1_000_000_000)]
        if stempel[0][2] > jetzt - fotos.NEU or endung in kern.BEGLEITER:
            stempel = _stempel([x.path, *_partner(x.path)])
        if stempel:
            melde(Messung(x.path, max(z for _, _, z in stempel), ARTEN.get(endung, "IR"), ort(x.path), stempel))
    for pfad, experimente in proben.items():
        stempel, fertig, juengstes = [], 0, 0
        for e in experimente:
            s = _stempel(e / n for n in ROH)
            juengstes = max([juengstes, *(z for _, _, z in s)])
            if any(Path(p).name in ("fid", "ser") and groesse for p, groesse, _ in s):
                stempel += s
                fertig += 1
        if fertig:  # angelegte, nie gemessene Experimente zählen nicht
            melde(Messung(pfad, juengstes, "NMR", ort(pfad), stempel, fertig))
        elif juengstes > jetzt - RUHE:
            f.laeuft += 1
    f.zu_viele |= ergebnis.truncated


def suche(wurzeln: list[Path], journal: Path) -> Fund:
    """Läuft im Hintergrund."""
    da = {(s.st_size, int(s.st_mtime)) for d in (journal / "Experimente").glob("*/Daten") for _, s in fotos._dateien(d)}
    f = Fund()
    for wurzel in wurzeln:
        try:
            _durchsuche(wurzel, journal, da, f)
        except OSError:
            f.fehlt.append(wurzel)
    f.messungen = list({m.pfad: m for m in f.messungen}.values())  # Ordner, die ineinander liegen
    f.neu = sum(m.zeit > time.time() - fotos.NEU and not m.im_journal for m in f.messungen)
    f.messungen.sort(key=lambda m: m.zeit, reverse=True)
    return f


class Dialog(QtWidgets.QDialog):
    def __init__(self, parent, fund: Fund, wurzeln: list[Path]) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Messungen übernehmen"))
        self.messungen = fund.messungen[:HOECHSTENS]
        self.neuer_ordner, self.entfernen = False, None
        self.liste = QtWidgets.QTreeWidget(rootIsDecorated=False, uniformRowHeights=True,
                                           selectionMode=QtWidgets.QAbstractItemView.SelectionMode.MultiSelection)
        self.liste.setHeaderLabels([t("Name"), t("Zeit"), t("Ort"), t("Art")])
        for m in self.messungen:
            art = t(m.art) if m.art else ""
            if m.experimente > 1:
                art = t("{art}, {n} Experimente", art=art, n=m.experimente)
            name = t("{name} (schon im Journal)", name=m.pfad.name) if m.im_journal else m.pfad.name
            item = QtWidgets.QTreeWidgetItem(self.liste, [name, fotos.zeittext(m.zeit), m.ort, art])
            for i in range(4):
                item.setToolTip(i, str(m.pfad))
        for i, breite in enumerate((270, 140, 220)):
            self.liste.setColumnWidth(i, breite)
        self.liste.itemSelectionChanged.connect(self._gewaehlt)
        self.knopf = ui.button("", self.accept, primary=True)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(ui.muted(t("Anklicken, was zu dieser Reaktion gehört. Es wird kopiert, die Ordner der Geräte bleiben unverändert.")))
        hinweise = [t("Zurzeit nicht erreichbar: {ordner}", ordner=p) for p in fund.fehlt]
        if fund.laeuft:
            hinweise.append(t("Noch nicht dabei, weil gerade erst geschrieben: {n}. In ein paar Minuten noch einmal nachsehen.", n=fund.laeuft))
        if fund.zu_viele:
            hinweise.append(t("Sehr viele Dateien: Es wurde nicht alles durchgesehen. Bitte einen Unterordner wählen."))
        if hinweise:
            lay.addWidget(QtWidgets.QLabel("\n".join(hinweise), objectName="notice", wordWrap=True))
        if not self.messungen:
            lay.addWidget(QtWidgets.QLabel(t("Keine Messungen gefunden."), objectName="dropTitle"))
        lay.addWidget(self.liste, 1)
        if len(fund.messungen) > HOECHSTENS:
            lay.addWidget(ui.muted(t("Gezeigt sind die neuesten {n} von {alle} Messungen.", n=HOECHSTENS, alle=len(fund.messungen))))
        menue = QtWidgets.QMenu(self)
        menue.addAction(t("Ordner hinzufügen …"), self._neu)
        menue.addSeparator()
        for p in wurzeln:
            menue.addAction(t("Nicht mehr überwachen: {ordner}", ordner=str(p).replace("&", "&&")), lambda p=p: self._weg(p))
        self.ordner = QtWidgets.QPushButton(t("Ordner"))
        self.ordner.setMenu(menue)
        unten = QtWidgets.QHBoxLayout()
        unten.addWidget(self.ordner)
        unten.addStretch(1)
        unten.addWidget(self.knopf)
        unten.addWidget(ui.button(t("Abbrechen"), self.reject))
        lay.addLayout(unten)
        self.resize(860, 560)
        self._gewaehlt()

    def _gewaehlt(self) -> None:
        n = len(self.liste.selectedItems())
        self.knopf.setText(t("Übernehmen") if not n else t("1 Messung übernehmen") if n == 1 else t("{n} Messungen übernehmen", n=n))
        self.knopf.setEnabled(n > 0)

    def _neu(self) -> None:
        self.neuer_ordner = True
        self.reject()

    def _weg(self, p: Path) -> None:
        self.entfernen = p
        self.reject()

    def gewaehlte(self) -> list[Messung]:
        """In der Reihenfolge der Messung."""
        return [m for i, m in reversed(list(enumerate(self.messungen))) if self.liste.topLevelItem(i).isSelected()]
