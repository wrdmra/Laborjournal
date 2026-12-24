"""Erwartete exakte Massen von Produkt und Edukt und die Zuordnung einer gefundenen Masse. Gerechnet wird mit
``peakwerk.ms``; nichts davon wird gespeichert oder kommt in den Bericht."""

from __future__ import annotations

import re
from dataclasses import dataclass

from PySide6 import QtCore, QtWidgets
from peakwerk import ui

from . import kern, sprache
from .sprache import t

Qt = QtCore.Qt
IONEN = ("[M+H]+", "[M+Na]+", "[M+K]+", "[M+NH4]+", "[M-H]-")
TOLERANZ = 5.0  # ppm, wie beim Vergleich „Passt zum Produkt?“


@dataclass
class Masse:
    rolle: str
    name: str
    formel: str  # Summenformel des gerechneten Teils, leer bei Fehler
    ionen: list  # (Ion, m/z), bei Neutralen zuletzt „M“
    hinweis: str = ""


def _komma(wert: float, stellen: int = 4) -> str:
    return sprache.komma(f"{wert:.{stellen}f}")


def _anzeige(ion: str) -> str:
    return ion.replace("-", "−")


def _teile(s: kern.Stoff) -> list[tuple[dict, int]]:
    """(Formel, Ladung) je mit „.“ getrenntem Teil; aus der Struktur, sonst aus der eingetragenen Summenformel."""
    from peakwerk import chem
    from peakwerk.ms import core as msc

    if s.smiles.strip():
        try:
            mole = [chem.parse_smiles(x) for x in s.smiles.strip().split(".")]
            return [(msc.parse_formula(chem.formula(m)), sum(a.charge for a in m.atoms)) for m in mole]
        except ValueError:
            pass
    teile = [re.sub(r"^\s*\d+(/\d+)?\s*", "", x) for x in re.split(r"[.·•*]", s.formula)]  # „·5H2O“
    return [(msc.parse_formula(x), 0) for x in teile if x]


def masse(s: kern.Stoff) -> Masse:
    from peakwerk.ms import core as msc

    name = sprache.label(s)
    try:
        teile = _teile(s)
        if not teile:
            return Masse(s.role, name, "", [], t("Die Summenformel fehlt. Bitte Struktur oder Formel eintragen."))
        f, q = max(teile, key=lambda x: msc.mass(x[0]))
    except ValueError:
        return Masse(s.role, name, "", [], t("Die Summenformel „{formel}“ ist nicht lesbar.", formel=s.formula))
    hinweis = ""
    if len(teile) > 1:
        hinweis = t("Salz oder Komplex: gerechnet ist nur der größte Teil ({formel}), ohne Gegenion und Kristallwasser.", formel=msc.hill(f))
    if q:  # das Ion liegt schon vor
        ion = "M" + (str(abs(q)) if abs(q) > 1 else "") + ("+" if q > 0 else "-")
        return Masse(s.role, name, msc.hill(f), [(ion, (msc.mass(f) - q * msc.ELECTRON) / abs(q))], hinweis)
    ionen = []
    for ion in IONEN:
        try:
            ionen.append((ion, msc.mz(f, ion)))
        except ValueError:  # ohne H kein [M-H]-
            continue
    return Masse(s.role, name, msc.hill(f), [*ionen, ("M", msc.mass(f))], hinweis)


def zuordnung(eingabe: str, massen: list[Masse]) -> str:
    """Ein Satz, zu welchem Ion die gefundene Masse passt."""
    from peakwerk.ms import core as msc

    text = eingabe.strip().replace(",", ".")
    if not text:
        return ""
    if not re.fullmatch(r"\d+\.\d{3,}", text) or not float(text):
        return t("Bitte die Masse mit mindestens drei Nachkommastellen eingeben, z. B. 195,0877.")
    gefunden = float(text)
    alle = []
    for m in massen:
        for ion, wert in m.ionen:
            if ion == "M":  # gemessen wird ein Ion, z. B. bei EI das Radikalkation
                ion, wert = "[M]+", wert - msc.ELECTRON
            alle.append((msc.ppm(gefunden, wert), m, ion))
    if not alle:
        return t("Es gibt nichts zu vergleichen: Bei Produkt und Edukten fehlt die Summenformel.")
    alle.sort(key=lambda x: abs(x[0]))

    def satz(d, m, ion):
        return t("{ion} von {name}, Abweichung {ppm} ppm", ion=_anzeige(ion), name=m.name, ppm=("+" if d >= 0 else "−") + _komma(abs(d), 1))

    treffer = [x for x in alle if abs(x[0]) <= TOLERANZ]
    produkt = [satz(*x) for x in treffer if x[1].rolle == kern.PRODUKT]
    edukt = [satz(*x) for x in treffer if x[1].rolle == kern.EDUKT]
    if produkt and edukt:
        return t("Passt zum Produkt: {produkt}. Achtung, auch ein Edukt passt ({edukt}): Die Masse allein unterscheidet sie nicht.",
                 produkt="; ".join(produkt), edukt="; ".join(edukt))
    if produkt:
        return t("Passt zum Produkt: {produkt}.", produkt="; ".join(produkt))
    if edukt:
        return t("Das ist noch Edukt: {edukt}.", edukt="; ".join(edukt))
    return t("Passt zu keinem Ion von Produkt oder Edukt (erlaubt ±{toleranz} ppm). Am nächsten: {satz}.",
             toleranz=sprache.komma(f"{TOLERANZ:g}"), satz=satz(*alle[0]))


class Dialog(QtWidgets.QDialog):
    def __init__(self, parent, rows: list[kern.Stoff]) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Erwartete Massen"))
        self.setMinimumWidth(520)
        self.massen = [masse(s) for s in rows if s.role in (kern.PRODUKT, kern.EDUKT)]
        lay = QtWidgets.QVBoxLayout(self)
        tab = self.tabelle = QtWidgets.QTableWidget(0, 2)
        tab.setHorizontalHeaderLabels([t("Ion"), t("exakte Masse (m/z)")])
        tab.verticalHeader().hide()
        tab.setEditTriggers(tab.EditTrigger.NoEditTriggers)
        tab.setSelectionBehavior(tab.SelectionBehavior.SelectRows)
        tab.setSelectionMode(tab.SelectionMode.SingleSelection)
        tab.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        produkte = [m for m in self.massen if m.rolle == kern.PRODUKT]
        for m in produkte:
            self._titel(" · ".join(filter(None, (m.name, m.formel))))
            if m.hinweis:
                self._titel(m.hinweis, fett=False)
            for ion, wert in m.ionen:
                i = tab.rowCount()
                tab.insertRow(i)
                neutral = t("M (neutral, monoisotopisch)") if ion == "M" else _anzeige(ion)
                tab.setItem(i, 0, QtWidgets.QTableWidgetItem(neutral))
                tab.setItem(i, 1, QtWidgets.QTableWidgetItem(_komma(wert)))
        tab.cellClicked.connect(self._kopiere)
        tab.cellActivated.connect(self._kopiere)
        self.kopiert = ui.muted(t("Klick auf eine Zeile kopiert die Masse.") if produkte
                                else t("Noch kein Produkt eingetragen."))
        lay.addWidget(tab)
        lay.addWidget(self.kopiert)
        self.feld = QtWidgets.QLineEdit(placeholderText=t("z. B. 195,0877"))
        self.feld.setAccessibleName(t("Gefundene Masse"))
        lay.addLayout(ui.row(QtWidgets.QLabel(t("Gefundene Masse")), self.feld, stretch_last=True))
        self.ergebnis = QtWidgets.QLabel(wordWrap=True)
        self.ergebnis.setMinimumHeight(56)
        self.ergebnis.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self.ergebnis)
        self.feld.textChanged.connect(lambda x: self.ergebnis.setText(zuordnung(x, self.massen)))
        schliessen = ui.button(t("Schließen"), self.accept)
        schliessen.setAutoDefault(False)  # Eingabetaste im Feld soll das Fenster nicht schließen
        lay.addWidget(schliessen, 0, Qt.AlignmentFlag.AlignRight)
        tab.resizeRowsToContents()
        hoehe = tab.horizontalHeader().sizeHint().height() + sum(tab.rowHeight(i) for i in range(tab.rowCount())) + 4
        tab.setMinimumHeight(min(hoehe, 400))  # ab etwa zwei Produkten wird gerollt
        tab.setVisible(bool(produkte))

    def _titel(self, text: str, fett: bool = True) -> None:
        tab, i = self.tabelle, self.tabelle.rowCount()
        tab.insertRow(i)
        label = QtWidgets.QLabel(text, wordWrap=True, margin=6, textFormat=Qt.TextFormat.PlainText)
        schrift = label.font()
        schrift.setBold(fett)
        label.setFont(schrift)
        tab.setSpan(i, 0, 1, 2)
        tab.setCellWidget(i, 0, label)
        tab.setRowHeight(i, label.heightForWidth(470) + 4)

    def _kopiere(self, zeile: int, _spalte: int) -> None:
        if item := self.tabelle.item(zeile, 1):
            QtWidgets.QApplication.clipboard().setText(item.text())
            self.kopiert.setText(t("{masse} kopiert.", masse=item.text()))
