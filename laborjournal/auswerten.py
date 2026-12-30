"""Unter der Analytik: Umsatz aus dem NMR und „Passt zum Produkt?“."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtWidgets
from peakwerk import ui

from . import passt, umsatz
from .kern import Experiment
from .sprache import t


class UmsatzDialog(QtWidgets.QDialog):
    """Signale wählen, H-Zahlen angeben; das Ergebnis steht sofort darunter."""

    def __init__(self, parent, e: Experiment, spektren: list[umsatz.Spektrum]) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Umsatz aus NMR"))
        self.setMinimumWidth(560)
        self.spektren = spektren
        self.theo = umsatz.theoretisch(e)
        self.wert = None
        self.spektrum = QtWidgets.QComboBox()
        self.spektrum.addItems([s.name for s in spektren])
        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        form.addRow(t("Spektrum"), self.spektrum)

        def signal(form, titel: str):
            wahl, h = QtWidgets.QComboBox(), QtWidgets.QLineEdit(placeholderText="H")
            h.setFixedWidth(50)
            h.setAccessibleName(t("Anzahl H: {titel}", titel=titel))
            wahl.currentIndexChanged.connect(lambda i, h=h: self._vorschlag(i, h))
            h.textChanged.connect(self._rechne)
            zeile = ui.row(wahl, h, "H", stretch_last=True)
            zeile.setStretch(0, 1)
            zeile.setStretch(2, 0)
            form.addRow(titel, zeile)
            return wahl, h

        self.edukt, self.edukt_h = signal(form, t("Signal des Edukts"))
        self.produkt, self.produkt_h = signal(form, t("Signal des Produkts"))
        lay.addLayout(form)
        hinweis = ui.muted(t("H: wie viele H-Atome im Molekül dieses Signal erzeugen. Der Vorschlag stammt aus dem Integral und "
                             "kann in einem Gemisch falsch sein – bitte an der Struktur nachzählen."))
        lay.addWidget(hinweis)
        self.mit_standard = QtWidgets.QCheckBox(t("Mit internem Standard (ergibt zusätzlich die NMR-Ausbeute)"))
        lay.addWidget(self.mit_standard)
        self.teil = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(self.teil)
        form.setContentsMargins(0, 0, 0, 0)
        self.standard, self.standard_h = signal(form, t("Signal des Standards"))
        self.mmol = QtWidgets.QLineEdit(placeholderText=t("z. B. 0,5"))
        self.mmol.textChanged.connect(self._rechne)
        form.addRow(t("Menge des Standards in mmol"), self.mmol)
        self.welches = QtWidgets.QComboBox()
        self.welches.addItems([name for name, _ in self.theo])
        self.welches.currentIndexChanged.connect(self._rechne)
        form.addRow(t("Ausbeute für"), self.welches)
        form.setRowVisible(self.welches, len(self.theo) > 1)
        self.teil.hide()
        lay.addWidget(self.teil)
        self.anzeige = QtWidgets.QLabel(wordWrap=True)
        self.anzeige.setMinimumHeight(40)
        lay.addWidget(self.anzeige)
        knoepfe = QtWidgets.QDialogButtonBox()
        self.ok = knoepfe.addButton(t("Speichern"), QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        knoepfe.addButton(t("Abbrechen"), QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.mit_standard.toggled.connect(lambda an: (self.teil.setVisible(an), self._rechne(), self.adjustSize()))
        self.spektrum.currentIndexChanged.connect(self._fuelle)
        self._fuelle()

    def _fuelle(self) -> None:
        signale = self.spektren[self.spektrum.currentIndex()].signale
        for wahl in (self.edukt, self.produkt, self.standard):
            wahl.clear()
            wahl.addItems([t("{name}   Integral {integral}", name=s.name, integral=umsatz.zahl(s.integral)) for s in signale])
            wahl.setCurrentIndex(-1)  # welches Signal wozu gehört, weiß nur der Mensch
        self._rechne()

    def _vorschlag(self, i: int, h: QtWidgets.QLineEdit) -> None:
        signale = self.spektren[self.spektrum.currentIndex()].signale
        h.setText(umsatz.vorschlag_h(signale[i].integral) if 0 <= i < len(signale) else "")
        self._rechne()

    def _rechne(self) -> None:
        if not hasattr(self, "ok"):  # noch im Aufbau
            return
        self.wert, meldung = None, ""
        mit = self.mit_standard.isChecked()
        wahl = [self.edukt, self.produkt] + ([self.standard] if mit else [])
        if any(w.currentIndex() < 0 for w in wahl):
            meldung = t("Bitte die Signale wählen.")
        else:
            name, theo = self.theo[self.welches.currentIndex()] if self.theo else ("", None)
            try:
                self.wert = umsatz.berechne(
                    self.spektren[self.spektrum.currentIndex()], self.edukt.currentIndex(), self.edukt_h.text(),
                    self.produkt.currentIndex(), self.produkt_h.text(), self.standard.currentIndex() if mit else None,
                    self.standard_h.text(), self.mmol.text(), name, theo)
                meldung = umsatz.ergebnis(self.wert)
            except ValueError as err:
                meldung = str(err)
        self.anzeige.setText(meldung)
        self.ok.setEnabled(self.wert is not None)


class Auswerten(QtWidgets.QWidget):
    """Erscheint nur, wenn es etwas auszuwerten oder ein gespeichertes Ergebnis gibt."""
    geaendert = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.e: Experiment | None = None
        self.spektren: list[umsatz.Spektrum] = []
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.umsatz_knopf = ui.button(t("Umsatz aus NMR …"), self._umsatz,
                                      t("Umsatz aus zwei Integralen eines ausgewerteten ¹H-Spektrums, auf Wunsch mit internem Standard"))
        self.ergebnis = QtWidgets.QLabel(wordWrap=True)
        self.weg = ui.button(t("Ergebnis entfernen"), self._entferne)
        self.pruef_knopf = ui.button(t("Passt zum Produkt?"), self._pruefe,
                                     t("Gespeicherte Auswertungen (NMR, IR, HRMS) mit der Struktur des Produkts vergleichen"))
        self.befund = QtWidgets.QLabel(wordWrap=True, textFormat=QtCore.Qt.TextFormat.PlainText)
        self.befund.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.dateien: list[Path] = []
        lay.addLayout(ui.row(self.umsatz_knopf, self.pruef_knopf, self.weg, stretch_last=False))
        lay.addWidget(self.ergebnis)
        lay.addWidget(self.befund)

    def zeige(self, e: Experiment, dateien: list[Path]) -> None:
        self.e, self.dateien = e, dateien
        self.spektren = umsatz.spektren(dateien, e.analysen)
        self._verwirf_befund()
        self._aktualisiere()

    def stoffe_geaendert(self) -> None:
        if passt.produkt(self.e.rows) != self.produkt:
            self._verwirf_befund()
            self._aktualisiere()

    def _verwirf_befund(self) -> None:
        """Ein Befund gilt nur für die Spektren und das Produkt, mit denen er gerechnet wurde."""
        self.produkt = passt.produkt(self.e.rows)
        self.befund.clear()
        self.befund.hide()

    def _aktualisiere(self) -> None:
        u = self.e.nmr_umsatz
        self.umsatz_knopf.setVisible(bool(self.spektren))
        self.weg.setVisible(u is not None)
        self.ergebnis.setVisible(u is not None)
        self.ergebnis.setText(umsatz.ergebnis(u) if u else "")
        self.ergebnis.setToolTip(umsatz.text(u) if u else "")
        pruefbar = passt.produkt(self.e.rows) is not None and any(
            p.parents[1].joinpath("Auswertung").glob("*.aprog") for p in self.dateien[:1])
        self.pruef_knopf.setVisible(pruefbar)
        self.setVisible(bool(self.spektren) or u is not None or pruefbar)

    def _pruefe(self) -> None:
        if passt.produkt(self.e.rows) is None:  # seit dem Anzeigen entfernt
            return self._aktualisiere()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.befund.setText(passt.bericht(self.e.rows, self.dateien, self.e.analysen))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.befund.show()

    def _umsatz(self) -> None:
        d = UmsatzDialog(self.window(), self.e, self.spektren)
        if d.exec():
            self.e.nmr_umsatz = d.wert
            self._aktualisiere()
            self.geaendert.emit()
        d.deleteLater()

    def _entferne(self) -> None:
        self.e.nmr_umsatz = None
        self._aktualisiere()
        self.geaendert.emit()
