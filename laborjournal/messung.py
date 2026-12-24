"""Seite „Messung“ im Hauptfenster: Spektren mit Auswertung, PDF und Bilder, ohne das Laborjournal zu verlassen.

Die Spektrenansichten sind Bausteine aus dem Peakwerk-Quelltext; ein installiertes Peakwerk wird nicht gebraucht."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets
from peakwerk import session, ui
from peakwerk.app import MainWindow

BILDER = {".png", ".jpg", ".jpeg", ".bmp", ".gif"}


class Auswertung(MainWindow):
    """Alle Messmethoden als eingebettetes Feld, ohne eigene Seitenleiste und Kopfzeile."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(QtCore.Qt.WindowType.Widget)
        self.side.hide()
        self.findChild(QtWidgets.QWidget, "header").hide()

    def _connect_views(self) -> None:
        super()._connect_views()
        for v in self.views:  # die Ansichten suchen hierüber ihr Programmfenster; eingebettet wäre das das Journal
            v.window = lambda: self

    def eventFilter(self, obj, e) -> bool:
        return self.isVisible() and super().eventFilter(obj, e)  # gilt programmweit, soll auf anderen Seiten ruhen


class Messung(QtWidgets.QWidget):
    zurueck = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.inhalt: QtWidgets.QWidget | None = None
        self.datei: Path | None = None  # gespeicherte Auswertung, nur bei Spektren
        self.titel = QtWidgets.QLabel(objectName="paneTitle")
        self.fehler = QtWidgets.QLabel(objectName="notice", wordWrap=True, visible=False)
        self.bild = ui.button("Bild speichern …", lambda: self.inhalt.export_image())
        leiste = QtWidgets.QHBoxLayout()
        leiste.setContentsMargins(12, 8, 12, 8)
        leiste.setSpacing(12)
        leiste.addWidget(ui.button("← Zurück zur Reaktion", self.zurueck.emit, primary=True))
        leiste.addWidget(self.titel, 1)
        leiste.addWidget(self.bild)
        self.lay = QtWidgets.QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        self.lay.addLayout(leiste)
        self.lay.addWidget(self.fehler)
        self.uhr = QtCore.QTimer(self, interval=5000)
        self.uhr.timeout.connect(self.speichere)

    def oeffne(self, pfad: Path, titel: str) -> bool:
        """``False``, wenn die Zuordnung einer Tabelle abgebrochen wurde."""
        self.schliesse()
        self.titel.setText(titel)
        endung = pfad.suffix.lower()
        self.bild.setVisible(endung not in BILDER | {".pdf"})
        if endung == ".pdf":
            self._setze(self._pdf(pfad))
        elif endung in BILDER:
            self._setze(self._bild(pfad))
        else:
            return self._spektrum(pfad.resolve())
        return True

    def _setze(self, w: QtWidgets.QWidget) -> None:
        self.inhalt = w
        self.lay.addWidget(w, 1)
        w.show()

    def _pdf(self, pfad: Path) -> QtWidgets.QWidget:
        from PySide6 import QtPdf, QtPdfWidgets

        w = QtPdfWidgets.QPdfView()
        doc = QtPdf.QPdfDocument(w)
        doc.load(str(pfad))
        w.setDocument(doc)
        w.setPageMode(w.PageMode.MultiPage)
        w.setZoomMode(w.ZoomMode.FitToWidth)
        return w

    def _bild(self, pfad: Path) -> QtWidgets.QWidget:
        w = QtWidgets.QScrollArea(alignment=QtCore.Qt.AlignmentFlag.AlignCenter)
        bild = QtWidgets.QLabel()
        bild.setPixmap(QtGui.QPixmap(str(pfad)))
        w.setWidget(bild)
        return w

    def _spektrum(self, pfad: Path) -> bool:
        experiment = pfad.parents[1]  # …/LJ-001/Daten/<Messung>
        datei = experiment / "Auswertung" / f"{pfad.name}.aprog"
        w = Auswertung()
        self._setze(w)
        if datei.exists():
            try:
                fehler = self._lade(w, datei, experiment)
            except Exception as e:  # noqa: BLE001 – beschädigte Auswertung darf die Messung nicht verdecken
                fehler = [str(e)]
            if fehler:
                os.replace(datei, datei.with_suffix(".alt"))
                self._melde("Die gespeicherte Auswertung ließ sich nicht ganz laden, die Messung ist neu geöffnet: "
                            + "; ".join(fehler))
                w.deleteLater()
                w = Auswertung()
                self._setze(w)
        if not datei.exists() and w.open_path(pfad) is False:
            self.schliesse()
            return False
        self.datei = w.session_path = datei
        w.statusBar().clearMessage()  # Hinweis auf Knöpfe, die es hier nicht gibt
        w._saved = w._state()  # erst eine Änderung wird gespeichert
        self.uhr.start()
        return True

    @staticmethod
    def _lade(w: Auswertung, datei: Path, experiment: Path) -> list[str]:
        """Auswertung laden. Ist das Journal umgezogen (Backup, anderer Rechner), zeigen ihre Pfade sonst ins Leere."""
        text = datei.read_text(encoding="utf-8")
        alt = str(Path(json.loads(text)["base"]).parent)
        kern = lambda p: json.dumps(p, ensure_ascii=False)[1:-1]  # noqa: E731 – Schreibweise wie in der Datei
        if alt != str(experiment):
            datei.write_text(text.replace(kern(alt), kern(str(experiment))), encoding="utf-8")
        return session.load(w, datei)

    def _melde(self, text: str) -> None:
        self.fehler.setText(text)
        self.fehler.setVisible(bool(text))

    def speichere(self) -> bool:
        """Peaks, Integrale, Zuordnungen … neben den Messdaten ablegen; die Rohdaten bleiben unverändert."""
        if self.datei is None or not self.inhalt.changed():
            return True
        try:
            self.datei.parent.mkdir(exist_ok=True)
            session.save(self.inhalt, self.datei)
        except (OSError, ValueError, TypeError) as e:
            self._melde(f"Die Auswertung ist noch nicht gespeichert: {e}")
            return False
        self.inhalt._saved = self.inhalt._state()
        self._melde("")
        return True

    def schliesse(self) -> None:
        self.uhr.stop()
        self._melde("")
        self.datei = None
        if self.inhalt is not None:
            self.inhalt.hide()
            self.inhalt.setParent(None)
            self.inhalt.deleteLater()
            self.inhalt = None
