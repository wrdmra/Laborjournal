"""Seite „Vergleich“: ausgewählte Ansätze nebeneinander, Unterschiede farbig."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets
from peakwerk import ui

from . import kern, suche
from .kern import Experiment
from .sprache import t

Qt = QtCore.Qt
BILD = QtCore.QSize(280, 110)
UNTERSCHIED = "#ffeeb8"


class Vergleich(QtWidgets.QWidget):
    """Nur zum Lesen; ein Klick auf eine Spaltenüberschrift öffnet die Reaktion."""
    zurueck = QtCore.Signal()
    oeffnen = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.tabelle = QtWidgets.QTableWidget(wordWrap=True)
        self.tabelle.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.tabelle.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        kopf = self.tabelle.horizontalHeader()
        kopf.sectionClicked.connect(lambda i: self.oeffnen.emit(self.ids[i]))
        kopf.setCursor(Qt.CursorShape.PointingHandCursor)
        kopf.setToolTip(t("Klick öffnet die Reaktion"))
        lay = QtWidgets.QVBoxLayout(self)
        lay.addLayout(ui.row(ui.button(t("Zurück zur Übersicht"), self.zurueck.emit),
                             QtWidgets.QLabel(t("Gelb und „≠“: unterschiedlich. Ein Klick auf eine Überschrift öffnet die Reaktion."),
                                              objectName="muted"), stretch_last=True))
        lay.addWidget(self.tabelle, 1)

    def zeige(self, experimente: list[Experiment], bilder: list[QtGui.QPixmap]) -> None:
        tabelle = self.tabelle
        zeilen = suche.vergleich(experimente)
        self.ids = [e.id for e in experimente]
        tabelle.clear()
        tabelle.setColumnCount(len(experimente))
        tabelle.setRowCount(len(zeilen) + 1)
        tabelle.setHorizontalHeaderLabels([f"{kern.anzeigename(e)}\n{e.id}" for e in experimente])
        tabelle.setVerticalHeaderLabels([t("Schema"), *(("≠ " if anders else "") + titel for titel, _, anders in zeilen)])
        for c, bild in enumerate(bilder):
            tabelle.setColumnWidth(c, BILD.width() + 12)
            feld = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            feld.setPixmap(bild)
            tabelle.setCellWidget(0, c, feld)
        for r, (_, werte, anders) in enumerate(zeilen, 1):
            for c, wert in enumerate(werte):
                item = QtWidgets.QTableWidgetItem(wert)
                item.setToolTip(wert)
                if anders:
                    item.setBackground(QtGui.QColor(UNTERSCHIED))
                tabelle.setItem(r, c, item)
        tabelle.resizeRowsToContents()
        tabelle.setRowHeight(0, BILD.height() + 8)
        tabelle.scrollToTop()
