"""Handyfotos: neue Bilder aus einem Ordner (z. B. OneDrive, in den das Handy hochlädt) in die Reaktion übernehmen.

Der Ordner wird nur gelesen. Was schon im Journal liegt, wird an Größe und Änderungszeit erkannt, die beim Kopieren bleiben."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets
from peakwerk import ui

from . import bericht, sprache
from .sprache import t

HEIC = {".heic", ".heif"}  # Standard beim iPhone; Qt kann sie nicht lesen
NEU = 24 * 3600  # Sekunden: so lange gilt ein Foto als neu
HOECHSTENS = 60  # so viele zeigt die Auswahl


@dataclass
class Foto:
    pfad: Path
    zeit: float
    im_journal: bool = False


@dataclass
class Fund:
    fotos: list[Foto] = field(default_factory=list)  # neueste zuerst
    neu: int = 0
    heic: int = 0  # neue Fotos, die sich nicht zeigen lassen


def _dateien(ordner: Path, ausser: Path | None = None):
    """Alle Dateien mit Größe und Zeit, auch in Unterordnern (Jahr/Monat). Unlesbare Unterordner werden übergangen."""
    stapel = [str(ordner)]
    while stapel:
        try:
            with os.scandir(stapel.pop()) as eintraege:
                for x in eintraege:
                    if x.is_dir(follow_symlinks=False):
                        if ausser is None or Path(x.path) != ausser:
                            stapel.append(x.path)
                    elif x.is_file():
                        yield x.path, x.stat()
        except OSError:
            continue


def suche(ordner: Path, journal: Path) -> Fund:
    """Läuft im Hintergrund. ``OSError``, wenn der Ordner selbst nicht erreichbar ist."""
    os.scandir(ordner).close()
    da = {(s.st_size, int(s.st_mtime)) for d in (journal / "Experimente").glob("*/Daten") for _, s in _dateien(d)}
    f, grenze = Fund(), time.time() - NEU
    for pfad, s in _dateien(ordner, journal):
        endung = os.path.splitext(pfad)[1].lower()
        if endung in bericht.BILDER:
            foto = Foto(Path(pfad), s.st_mtime, (s.st_size, int(s.st_mtime)) in da)
            f.fotos.append(foto)
            f.neu += s.st_mtime > grenze and not foto.im_journal
        elif endung in HEIC:
            f.heic += s.st_mtime > grenze
    f.fotos.sort(key=lambda x: x.zeit, reverse=True)
    return f


def zeittext(zeit: float) -> str:
    """„24.12.2026 20:39“, im Englischen „24 Dec 2026, 20:39“."""
    d = datetime.fromtimestamp(zeit)
    if sprache.deutsch():
        return f"{d:%d.%m.%Y %H:%M}"
    return f"{d.day} {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[d.month - 1]} {d:%Y, %H:%M}"


class FotoDialog(QtWidgets.QDialog):
    KLEIN = QtCore.QSize(170, 128)

    def __init__(self, parent, fund: Fund, ordner: Path) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Handyfotos übernehmen"))
        self.fotos = fund.fotos[:HOECHSTENS]
        self.zu = self.anderer_ordner = False
        self.finished.connect(lambda _: setattr(self, "zu", True))  # de
        self.liste = QtWidgets.QListWidget(objectName="bilder", viewMode=QtWidgets.QListView.ViewMode.IconMode, iconSize=self.KLEIN,
                                           gridSize=self.KLEIN + QtCore.QSize(20, 52), movement=QtWidgets.QListView.Movement.Static,
                                           resizeMode=QtWidgets.QListView.ResizeMode.Adjust,
                                           selectionMode=QtWidgets.QAbstractItemView.SelectionMode.MultiSelection)
        leer = QtGui.QPixmap(self.KLEIN)
        leer.fill(QtGui.QColor("#ebe9e4"))
        for f in self.fotos:
            text = zeittext(f.zeit) + (t("\nschon im Journal") if f.im_journal else "")
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(leer), text, self.liste)
            item.setToolTip(f.pfad.name)
        self.liste.itemSelectionChanged.connect(self._gewaehlt)
        self.knopf = ui.button("", self.accept, primary=True)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(ui.muted(t("Ordner: {ordner}\nAnklicken, was zu dieser Reaktion gehört. Die Fotos werden kopiert, die Originale bleiben.", ordner=ordner)))
        if not self.fotos:
            lay.addWidget(QtWidgets.QLabel(t("In diesem Ordner sind noch keine Fotos."), objectName="dropTitle"))
        if fund.heic:
            anzahl = (t("{n} neues Foto liegt im iPhone-Format HEIC vor, das sich hier nicht anzeigen lässt.", n=fund.heic) if fund.heic == 1
                      else t("{n} neue Fotos liegen im iPhone-Format HEIC vor, das sich hier nicht anzeigen lässt.", n=fund.heic))
            rat = t("Am iPhone unter Einstellungen → Kamera → Formate „Maximale Kompatibilität“ wählen, dann kommen neue Fotos als JPG.")
            lay.addWidget(QtWidgets.QLabel(f"{anzahl} {rat}", objectName="notice", wordWrap=True))
        lay.addWidget(self.liste, 1)
        if len(fund.fotos) > HOECHSTENS:
            lay.addWidget(ui.muted(t("Gezeigt sind die neuesten {n} von {alle} Fotos.", n=HOECHSTENS, alle=len(fund.fotos))))
        unten = QtWidgets.QHBoxLayout()
        unten.addWidget(ui.button(t("Anderer Ordner …"), self._anderer))
        unten.addStretch(1)
        unten.addWidget(self.knopf)
        unten.addWidget(ui.button(t("Abbrechen"), self.reject))
        lay.addLayout(unten)
        self.resize(830, 600)
        self._gewaehlt()
        self._lade(0)

    def _lade(self, i: int) -> None:
        """Ein Bild nach dem anderen im Hintergrund: aus der Cloud müssen sie eventuell erst geladen werden."""
        if self.zu or i >= len(self.fotos):
            return
        pfad = self.fotos[i].pfad

        def fertig(bild) -> None:
            if not self.zu:
                if isinstance(bild, QtGui.QImage) and not bild.isNull():
                    pixmap = QtGui.QPixmap.fromImage(bild)
                    pixmap.setDevicePixelRatio(2)
                    self.liste.item(i).setIcon(QtGui.QIcon(pixmap))
                self._lade(i + 1)

        ui.background(self, lambda: bericht.lade_bild(pfad, 2 * self.KLEIN.width(), 2 * self.KLEIN.height()), fertig)

    def _gewaehlt(self) -> None:
        n = len(self.liste.selectedItems())
        self.knopf.setText(t("Übernehmen") if not n else t("1 Foto übernehmen") if n == 1 else t("{n} Fotos übernehmen", n=n))
        self.knopf.setEnabled(n > 0)

    def _anderer(self) -> None:
        self.anderer_ordner = True
        self.reject()

    def pfade(self) -> list[Path]:
        """In der Reihenfolge der Aufnahme."""
        return [f.pfad for i, f in reversed(list(enumerate(self.fotos))) if self.liste.item(i).isSelected()]
