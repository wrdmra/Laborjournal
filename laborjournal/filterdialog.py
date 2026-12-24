"""Dialog zur Suche nach Eigenschaften (Logik: ``filter.py``), mit laufender Trefferzahl."""

from __future__ import annotations

from collections.abc import Callable

from PySide6 import QtCore, QtWidgets

from . import filter as suchfilter
from . import kern
from .filter import Kriterien


class FilterDialog(QtWidgets.QDialog):
    def __init__(self, parent, k: Kriterien, zaehle: Callable[[Kriterien], int], dazu: str = "") -> None:
        """``zaehle`` liefert die Zahl der Treffer; ``dazu`` nennt, was außerdem schon filtert."""
        super().__init__(parent)
        self.setWindowTitle("Mehr Filter")
        self.zaehle = zaehle
        self.kriterien = k
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("Zeigt Reaktionen, die alles Ausgefüllte erfüllen. Leere Felder zählen nicht.", wordWrap=True))
        gitter = QtWidgets.QGridLayout()
        lay.addLayout(gitter)
        self.felder: dict[str, QtWidgets.QLineEdit] = {}
        self.rollen: dict[str, QtWidgets.QComboBox] = {}

        def feld(name: str, text: str, muster: str) -> QtWidgets.QLineEdit:
            w = self.felder[name] = QtWidgets.QLineEdit(text, placeholderText=muster, clearButtonEnabled=True)
            w.textChanged.connect(self._geaendert)
            return w

        def bereich(titel: str, name: str, von: str, bis: str, muster: tuple[str, str]) -> None:
            z = gitter.rowCount()
            gitter.addWidget(QtWidgets.QLabel(titel), z, 0)
            gitter.addWidget(feld(f"{name}_von", von, muster[0]), z, 1)
            gitter.addWidget(feld(f"{name}_bis", bis, muster[1]), z, 2)

        def stoff(titel: str, name: str, wert: str, muster: str, rolle: str) -> None:
            z = gitter.rowCount()
            gitter.addWidget(QtWidgets.QLabel(titel), z, 0)
            gitter.addWidget(feld(name, wert, muster), z, 1)
            w = self.rollen[name] = QtWidgets.QComboBox()
            w.addItem("Rolle egal", "")
            for r in kern.GRUPPEN:
                w.addItem(f"als {r}", r)
            w.setCurrentIndex(w.findData(rolle))
            w.currentIndexChanged.connect(self._geaendert)
            gitter.addWidget(w, z, 2)

        t = suchfilter.zahltext
        bereich("Ausbeute in %", "ausbeute", t(k.ausbeute_von), t(k.ausbeute_bis), ("von, z. B. 70", "bis"))
        bereich("NMR-Umsatz in %", "umsatz", t(k.umsatz_von), t(k.umsatz_bis), ("von", "bis"))
        stoff("Enthält Stoff", "stoff", k.stoff, "Name, Formel, z. B. DCM", k.stoff_rolle)
        stoff("Enthält Element", "element", k.element, "z. B. Pd", k.element_rolle)
        bereich("Temperatur in °C", "temp", t(k.temp_von), t(k.temp_bis), ("von, z. B. -78", "bis"))
        bereich("Angelegt", "datum", *(f"{d:%d.%m.%Y}" if d else "" for d in (k.datum_von, k.datum_bis)),
                ("von TT.MM.JJJJ", "bis TT.MM.JJJJ"))
        gitter.setColumnMinimumWidth(1, 210)
        gitter.setColumnMinimumWidth(2, 170)

        self.treffer = QtWidgets.QLabel(wordWrap=True)
        lay.addWidget(self.treffer)
        if dazu:
            lay.addWidget(QtWidgets.QLabel(f"Außerdem filtert schon: {dazu}", objectName="muted", wordWrap=True))
        knoepfe = QtWidgets.QDialogButtonBox()
        self.anzeigen = knoepfe.addButton("Anzeigen", knoepfe.ButtonRole.AcceptRole)
        knoepfe.addButton("Abbrechen", knoepfe.ButtonRole.RejectRole)
        knoepfe.addButton("Felder leeren", knoepfe.ButtonRole.ResetRole).clicked.connect(self.leere)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.anzeigen.setDefault(True)  # erst im Dialog, sonst geht es wieder verloren
        # erst nach einer kurzen Tipppause zählen, damit auch große Journale beim Tippen nicht stocken
        self.uhr = QtCore.QTimer(self, singleShot=True, interval=200)
        self.uhr.timeout.connect(self.pruefe)
        self.pruefe()

    def _geaendert(self) -> None:
        # nach einer Korrektur muss Enter sofort gehen; ``accept`` prüft ohnehin noch einmal
        self.anzeigen.setEnabled(True)
        self.uhr.start()

    def lies(self) -> Kriterien:
        """``ValueError`` mit verständlichem Text, wenn ein Feld nicht lesbar ist."""
        text = {name: w.text() for name, w in self.felder.items()}
        k = Kriterien(stoff=text["stoff"].strip(), element=suchfilter.lies_element(text["element"]),
                      stoff_rolle=self.rollen["stoff"].currentData(), element_rolle=self.rollen["element"].currentData())
        for name, lies, titel in (("ausbeute", suchfilter.lies_zahl, "Ausbeute"), ("umsatz", suchfilter.lies_zahl, "NMR-Umsatz"),
                                  ("temp", suchfilter.lies_zahl, "Temperatur"), ("datum", suchfilter.lies_datum, "Angelegt")):
            von, bis = lies(text[f"{name}_von"]), lies(text[f"{name}_bis"])
            if von is not None and bis is not None and von > bis:
                raise ValueError(f"{titel}: „von“ liegt über „bis“.")
            setattr(k, f"{name}_von", von)
            setattr(k, f"{name}_bis", bis)
        return k

    def pruefe(self) -> bool:
        self.uhr.stop()
        try:
            self.kriterien = self.lies()
        except ValueError as err:
            self.treffer.setText(str(err))
            self.anzeigen.setEnabled(False)
            return False
        n = self.zaehle(self.kriterien)
        self.treffer.setText("<b>1 Reaktion</b>" if n == 1 else f"<b>{n} Reaktionen</b>")
        self.anzeigen.setEnabled(True)
        return True

    def leere(self) -> None:
        for w in self.felder.values():
            w.clear()
        for w in self.rollen.values():
            w.setCurrentIndex(0)
        self.pruefe()

    def accept(self) -> None:
        if self.pruefe():  # Enter gleich nach dem Tippen: nie mit alten Angaben
            super().accept()
