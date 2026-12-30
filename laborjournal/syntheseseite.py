"""Seite „Syntheseweg“: die Stufen untereinander mit Schema und Ausbeute."""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets
from peakwerk import ui

from . import kern, syntheseweg
from .sprache import t

Qt = QtCore.Qt
BILD = QtCore.QSize(720, 120)


class Stufe(QtWidgets.QFrame):
    """Ein Klick irgendwo auf die Stufe öffnet die Reaktion."""
    geklickt = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(t("Klick öffnet die Reaktion"))

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.geklickt.emit()


class Seite(QtWidgets.QWidget):
    """Nur zum Lesen; welcher Ansatz zählt, gilt für diese Ansicht."""
    zurueck = QtCore.Signal()
    oeffnen = QtCore.Signal(str)

    def __init__(self, schemabild, auswahl: type) -> None:
        super().__init__()
        self.schemabild, self.auswahl = schemabild, auswahl  # aus dem Hauptfenster
        self.netz: syntheseweg.Netz | None = None
        self.wahl: list[tuple[str, kern.Experiment]] = []
        self.ziel = auswahl()
        self.ziel.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.ziel.currentIndexChanged.connect(self._baue)
        self.ziel_text = QtWidgets.QLabel(t("Zielprodukt"))
        self.gesamt = QtWidgets.QLabel(objectName="abschnitt", wordWrap=True)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addLayout(ui.row(ui.button(t("Zurück zur Übersicht"), self.zurueck.emit), self.ziel_text, self.ziel, stretch_last=False))
        lay.addWidget(self.gesamt)
        self.rolle = QtWidgets.QScrollArea(widgetResizable=True)
        self.rolle.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        lay.addWidget(self.rolle, 1)

    def zeige(self, netz: syntheseweg.Netz, ziele: list[str]) -> None:
        self.netz = netz
        self.ziel.blockSignals(True)
        self.ziel.clear()
        for k in ziele:
            n = len(netz.weg(k))
            self.ziel.addItem(t("{name} ({n} Stufe)" if n == 1 else "{name} ({n} Stufen)", name=netz.namen[k], n=n), k)
        self.ziel.blockSignals(False)
        for w in (self.ziel, self.ziel_text):
            w.setVisible(len(ziele) > 1)
        self._baue()

    def _baue(self) -> None:
        stufen = self.netz.stufen(self.ziel.currentData())
        self.wahl = [(k, syntheseweg.vorschlag(ansaetze, k)) for k, ansaetze in stufen]
        blatt = QtWidgets.QWidget(objectName="blatt")
        lay = QtWidgets.QVBoxLayout(blatt)
        for i, (k, ansaetze) in enumerate(stufen):
            lay.addWidget(self._karte(i, k, ansaetze))
        if len(stufen) == 1:
            lay.addWidget(ui.muted(t("Keine Vorstufe gefunden. Verbunden wird, wenn das Produkt einer Reaktion im selben Projekt mit "
                                     "gleicher Struktur als Edukt einer anderen eingetragen ist.")))
        lay.addStretch(1)
        self.rolle.setWidget(blatt)
        self.gesamt.setText(syntheseweg.gesamt(self.wahl))

    def _karte(self, i: int, k: str, ansaetze: list[kern.Experiment]) -> Stufe:
        karte = Stufe()
        lay = QtWidgets.QVBoxLayout(karte)
        titel = QtWidgets.QLabel(t("Stufe {i}: {name}", i=i + 1, name=self.netz.namen[k]), objectName="paneTitle", wordWrap=True,
                                 textFormat=QtCore.Qt.TextFormat.PlainText)
        bild = QtWidgets.QLabel()
        angaben = QtWidgets.QLabel()
        wahl = self.auswahl()
        for e in ansaetze:
            y = syntheseweg.ausbeute(e, k)
            wahl.addItem(f"{e.id} · {kern.anzeigename(e)[:40]} · "
                         + (t("ohne Ausbeute") if y is None else kern.prozent(y))
                         + (" · " + t("fehlgeschlagen") if e.status == kern.STATUS[3] else ""))
        wahl.setVisible(len(ansaetze) > 1)
        wahl.setCursor(Qt.CursorShape.ArrowCursor)

        def nimm(n: int) -> None:
            e = ansaetze[n]
            self.wahl[i] = (k, e)
            bild.setPixmap(self.schemabild(e, BILD))
            y = syntheseweg.ausbeute(e, k)
            ausbeute = t("Ausbeute fehlt") if y is None else t("Ausbeute {werte}", werte=kern.prozent(y))
            angaben.setText(" · ".join((e.id, t(e.status), ausbeute)))
            self.gesamt.setText(syntheseweg.gesamt(self.wahl))

        wahl.setCurrentIndex(ansaetze.index(self.wahl[i][1]))
        wahl.currentIndexChanged.connect(nimm)
        nimm(wahl.currentIndex())
        oeffnen = lambda: self.oeffnen.emit(self.wahl[i][1].id)  # noqa: E731
        karte.geklickt.connect(oeffnen)
        lay.addWidget(titel)
        lay.addWidget(bild)
        lay.addLayout(ui.row(angaben, *([QtWidgets.QLabel(t("Ansatz")), wahl] if len(ansaetze) > 1 else []),
                             ui.button(t("Reaktion öffnen"), oeffnen), stretch_last=False))
        verbunden = self.netz.weg(self.ziel.currentData())
        if zweige := [self.netz.namen[v] for v in self.netz.vorstufen(k) if v not in verbunden]:
            lay.addWidget(ui.muted(t("Auch selbst hergestellt, hier nicht mitgerechnet (zweiter Zweig): {liste}", liste=", ".join(zweige))))
        return karte
