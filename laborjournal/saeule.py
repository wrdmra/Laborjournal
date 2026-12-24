"""Säule zu einer Aufreinigung: Startwerte aus Rohmasse und Rf-Werten vorschlagen, Fraktionen eintragen.

Faustregeln nach Still, Kahn, Mitra, J. Org. Chem. 1978, 43, 2923 (Flash-Chromatographie, Kieselgel 40–63 µm, 15 cm hoch)."""

from __future__ import annotations

import math
import re

from PySide6 import QtCore, QtWidgets
from peakwerk import ansatz, ui

from . import kern, reihe, sprache

# Ø / mm, höchstens mg Rohprodukt bei ΔRf ≥ 0,2 und bei ΔRf ≥ 0,1, Laufmittel / mL, Fraktion / mL
STILL = ((10, 100, 40, 100, 5), (20, 400, 160, 200, 10), (30, 900, 360, 400, 20), (40, 1600, 600, 600, 30), (50, 2500, 1000, 1000, 50))
FUELLHOEHE, SCHUETTDICHTE = 15, 0.5  # cm, g/mL


def flecken(rf: str) -> list[tuple[str, float]]:
    """„E 0,62; Co 0,62/0,30“ → ``[("E", 0.62), ("Co", 0.62), ("Co", 0.3)]``."""
    out, ende, name = [], 0, ""
    for m in re.finditer(r"(?<![\d.,])[01][.,]\d+", rf):
        name = re.sub(r"^\W+|[\s:=(/]+$", "", rf[ende:m.start()]) or name
        ende = m.end()
        if (wert := float(m[0].replace(",", "."))) <= 1:
            out.append((name, wert))
    return out


def nachbar(alle: list[tuple[str, float]], i: int) -> float | None:
    """Rf des Flecks, der dem gewählten am nächsten liegt. Fast gleiche Werte auf einer anderen Bahn sind derselbe Stoff."""
    bahn, rf = alle[i]
    andere = [w for j, (b, w) in enumerate(alle) if j != i and (b == bahn or abs(w - rf) > 0.03)]
    return min(andere, key=lambda w: abs(w - rf), default=None)


def mg(text: str) -> float | None:
    """Masse mit Einheit; leer = ``None``."""
    text = text.strip()
    if text and text[-1].isdigit():
        raise ValueError(f"Bitte mit Einheit eintragen, z. B. {text} g oder {text} mg.")
    einheit, wert = kern.lies_menge(text, "masse")
    return None if wert is None else wert * (1000 if einheit == "g" else 1)


def rf_wert(text: str) -> float | None:
    if not text.strip():
        return None
    try:
        if 0 <= (wert := float(text.replace(",", "."))) <= 1:
            return wert
    except ValueError:
        pass
    raise ValueError(f"„{text}“ ist kein Rf-Wert (0 bis 1, z. B. 0,35).")


def vorschlag(roh_mg: float, rf: float | None, nachbar_rf: float | None) -> tuple[dict[str, str], list[str]]:
    """Startwerte ``{"kieselgel", "durchmesser", "fraktion", "laufmittel"}`` und Hinweise."""
    hinweise = []
    delta = None if rf is None or nachbar_rf is None else round(abs(rf - nachbar_rf), 3)
    spalte = 1 if delta is not None and delta >= 0.2 else 2
    if delta is None:
        hinweise.append("Ohne beide Rf-Werte ist vorsichtig mit einer schwierigen Trennung gerechnet.")
    elif delta < 0.1:
        hinweise.append("Die Flecken liegen sehr dicht beieinander (ΔRf unter 0,1). Besser erst ein anderes Laufmittel suchen.")
    if rf is not None and rf > 0.45:
        hinweise.append("Das Produkt läuft weit. Ein unpolareres Laufmittel mit Rf um 0,35 trennt meist besser.")
    elif rf is not None and rf < 0.2:
        hinweise.append("Das Produkt läuft kaum. Ein polareres Laufmittel mit Rf um 0,35 spart Zeit und Lösungsmittel.")
    if zeile := next((z for z in STILL if roh_mg <= z[spalte]), None):
        d, _, _, laufmittel, fraktion = zeile
    else:
        gross = STILL[-1]
        d = math.ceil(gross[0] * math.sqrt(roh_mg / gross[spalte]) / 10) * 10
        laufmittel, fraktion = (round(x * (d / gross[0]) ** 2, -1) for x in gross[3:])
        hinweise.append("So große Mengen sind nur hochgerechnet; mehrere kleinere Säulen sind oft einfacher.")
    gel = math.pi / 4 * (d / 10) ** 2 * FUELLHOEHE * SCHUETTDICHTE
    gel = round(gel) if gel < 20 else 5 * round(gel / 5)
    return {"kieselgel": f"{gel} g", "durchmesser": f"{d} mm", "fraktion": f"{fraktion:g} mL", "laufmittel": f"{laufmittel:g} mL"}, hinweise


def bilanz(a: kern.Aufreinigung) -> str:
    """„Zusammen 1,05 g von 1,20 g Rohprodukt (88 %)“; leer ohne Massen."""
    summe = 0.0
    for *_, masse in a.fraktionen:
        try:
            summe += mg(masse) or 0
        except ValueError:
            return ""
    if not summe:
        return ""
    text = f"Zusammen {ansatz.mass_text(summe, sprache.deutsch())}"
    try:
        roh = mg(a.rohmasse)
    except ValueError:
        roh = None
    if roh:
        text += f" von {ansatz.mass_text(roh, sprache.deutsch())} Rohprodukt ({100 * summe / roh:.0f} %)"
    return text


class SaeuleDialog(QtWidgets.QDialog):
    """Ändert den Eintrag sofort; gespeichert wird wie überall von selbst."""

    geaendert = QtCore.Signal()

    def __init__(self, parent, a: kern.Aufreinigung, dc: list[kern.DC]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Säule")
        self.a = a
        self.dc = next((d for d in reversed(dc) if flecken(d.rf)), None)  # die letzte DC mit Rf-Werten
        self.flecken = flecken(self.dc.rf) if self.dc else []
        self.roh = QtWidgets.QLineEdit(a.rohmasse, placeholderText="z. B. 1,2 g")
        self.fleck = QtWidgets.QComboBox()
        self.fleck.addItems([f"{n} {w:.2f}".replace(".", ",").strip() for n, w in self.flecken])
        self.fleck.setCurrentIndex(-1)  # welcher Fleck das Produkt ist, weiß nur der Mensch
        self.fleck.setPlaceholderText("bitte wählen")
        self.rf = QtWidgets.QLineEdit(placeholderText="z. B. 0,35")
        self.rf2 = QtWidgets.QLineEdit(placeholderText="z. B. 0,60")
        self.fleck.currentIndexChanged.connect(self._fleck)
        for feld in (self.roh, self.rf, self.rf2):
            feld.textChanged.connect(self._rechne)
        form = QtWidgets.QFormLayout()
        form.addRow("Rohprodukt", self.roh)
        if self.flecken:
            form.addRow("Produktfleck auf der DC", self.fleck)
        form.addRow("Rf Produkt", self.rf)
        form.addRow("Rf nächster Fleck", self.rf2)
        self.anzeige = QtWidgets.QLabel(wordWrap=True)
        self.knopf = ui.button("Vorschlag übernehmen", self._uebernimm, "Trägt Kieselgel, Durchmesser und Fraktionsgröße ein, dazu das Laufmittel der DC, wenn noch keines dasteht")
        self.felder = {n: QtWidgets.QLineEdit(getattr(a, n)) for n in ("kieselgel", "durchmesser", "fraktion")}
        for name, feld in self.felder.items():
            feld.textChanged.connect(lambda text, name=name: self._setze(name, text))
        benutzt = QtWidgets.QHBoxLayout()
        for name, titel in (("kieselgel", "Kieselgel"), ("durchmesser", "Ø innen"), ("fraktion", "je Fraktion")):
            benutzt.addWidget(QtWidgets.QLabel(titel))
            benutzt.addWidget(self.felder[name])
        self.tabelle = QtWidgets.QTableWidget(0, 3)
        self.tabelle.setHorizontalHeaderLabels(["Fraktionen", "Inhalt", "Masse"])
        self.tabelle.verticalHeader().hide()
        self.tabelle.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tabelle.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.AllEditTriggers)
        self.tabelle.cellClicked.connect(lambda r, c: reihe.oeffne_zelle(self.tabelle, r, c))
        self.tabelle.setMinimumHeight(170)
        self.summe = QtWidgets.QLabel(wordWrap=True)
        fertig = ui.button("Fertig", self.accept, primary=True)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("Säule planen", objectName="abschnitt"))
        lay.addLayout(form)
        lay.addWidget(self.anzeige)
        lay.addLayout(ui.row(self.knopf))
        lay.addWidget(QtWidgets.QLabel("Verwendet", objectName="abschnitt"))
        lay.addLayout(benutzt)
        lay.addWidget(QtWidgets.QLabel("Fraktionen", objectName="abschnitt"))
        lay.addWidget(self.tabelle, 1)
        lay.addWidget(self.summe)
        unten = QtWidgets.QHBoxLayout()
        unten.addStretch(1)
        unten.addWidget(fertig)
        lay.addLayout(unten)
        for k in self.findChildren(QtWidgets.QPushButton):
            k.setAutoDefault(False)  # Eingabetaste in einem Feld soll das Fenster nicht schließen
        self._fuelle()
        self.tabelle.itemChanged.connect(self._fraktion)
        produkt = [i for i, (n, _) in enumerate(self.flecken) if "produkt" in n.lower() and "neben" not in n.lower()]
        if len(produkt) == 1:
            self.fleck.setCurrentIndex(produkt[0])
        self._rechne()
        self.resize(560, 720)

    def accept(self) -> None:
        self.setFocus()  # offene Zelle übernehmen
        super().accept()

    def _setze(self, name: str, text: str) -> None:
        setattr(self.a, name, text.strip())
        self.geaendert.emit()

    def _fleck(self, i: int) -> None:
        if i >= 0:
            n = nachbar(self.flecken, i)
            self.rf.setText(f"{self.flecken[i][1]:.2f}".replace(".", ","))
            self.rf2.setText("" if n is None else f"{n:.2f}".replace(".", ","))

    def _rechne(self) -> None:
        if self.a.rohmasse != self.roh.text().strip():
            self._setze("rohmasse", self.roh.text())
        self.wert = None
        try:
            roh = mg(self.roh.text())
            rf, rf2 = rf_wert(self.rf.text()), rf_wert(self.rf2.text())
            if roh is None:
                text = "Trage die Masse des Rohprodukts ein, dann erscheint hier ein Vorschlag."
            else:
                self.wert, hinweise = vorschlag(roh, rf, rf2)
                text = "\n".join([f"Vorschlag: {self.wert['kieselgel']} Kieselgel, Säule mit {self.wert['durchmesser']} Innendurchmesser, "
                                  f"Fraktionen zu {self.wert['fraktion']}, etwa {self.wert['laufmittel']} Laufmittel.", *hinweise,
                                  "Faustregel für Flash-Säulen (15 cm Kieselgel, 40–63 µm): ein Startwert, keine Garantie."])
        except ValueError as err:
            text = str(err)
        self.anzeige.setText(text)
        self.knopf.setEnabled(self.wert is not None)
        self.summe.setText(bilanz(self.a))

    def _uebernimm(self) -> None:
        for name, feld in self.felder.items():
            feld.setText(self.wert[name])
        if self.dc and not self.a.loesungsmittel:
            self._setze("loesungsmittel", self.dc.laufmittel)

    # -------------------------------------------------------------- Fraktionen
    def _fuelle(self) -> None:
        """Unter den Einträgen steht immer eine leere Zeile für den nächsten."""
        t = self.tabelle
        t.blockSignals(True)
        t.setRowCount(len(self.a.fraktionen) + 1)
        for r, werte in enumerate([*self.a.fraktionen, ["", "", ""]]):
            for c, text in enumerate(werte):
                item = QtWidgets.QTableWidgetItem(text)
                item.setToolTip(("z. B. 12–20", "z. B. Produkt, farbloses Öl", "z. B. 850 mg")[c])
                t.setItem(r, c, item)
        t.blockSignals(False)

    def _fraktion(self, item) -> None:
        zeilen = [[self.tabelle.item(r, c).text().strip() for c in range(3)] for r in range(self.tabelle.rowCount())]
        self.a.fraktionen[:] = [z for z in zeilen if any(z)]
        fehler = ""
        try:
            mg(self.tabelle.item(item.row(), 2).text())
        except ValueError as err:
            fehler = str(err)
        self.summe.setText(fehler or bilanz(self.a))
        self.geaendert.emit()
        if any(zeilen[-1]):  # erst wenn der Editor zu ist
            QtCore.QTimer.singleShot(0, self, self._anhaengen)

    def _anhaengen(self) -> None:
        t = self.tabelle
        r = t.rowCount()
        if not any(t.item(r - 1, c).text() for c in range(3)):
            return
        t.blockSignals(True)
        t.setRowCount(r + 1)
        for c in range(3):
            t.setItem(r, c, QtWidgets.QTableWidgetItem(""))
        t.blockSignals(False)
