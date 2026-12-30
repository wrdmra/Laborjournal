"""Versuchsreihen: viele Ansätze auf einmal aus einer Vorlage anlegen und die Ergebnisse als Tabelle zeigen."""

from __future__ import annotations

import re
from dataclasses import replace

from PySide6 import QtCore, QtGui, QtWidgets
from peakwerk import ansatz, ui

from . import kern, sprache, suche
from .nummern import fett, ohne
from .kern import Experiment, Stoff
from .sprache import merke, t

Qt = QtCore.Qt
TEMPERATUR, ZEIT, TAUSCH, MENGE = "temperatur", "zeit", "tausch", "menge"
Spalte = tuple[str, int]  # (Art, Nummer der Zeile in ``rows``; bei Temperatur und Zeit -1)
_EINHEIT = {"mg": "mg", "g": "g", "ml": "mL", "ul": "µL", "n": "mmol", "eq": merke("Äq."), "molpct": merke("Mol-%")}


# ------------------------------------------------------------------ Anlegen
def menge(text: str, s: Stoff) -> tuple[str, float]:
    """„5“ → bei Katalysatoren Mol-%, bei Lösungsmitteln mL, sonst Äquivalente; mit Einheit jede Größe."""
    text = text.strip()
    if re.fullmatch(r"[\d.,]+", text):
        text += {kern.KATALYSATOR: " mol-%", kern.LOESUNGSMITTEL: " mL"}.get(s.role, " äq")  # de, liest beide Sprachen
    for groesse in ("masse", "volumen") if s.role == kern.LOESUNGSMITTEL else ("eq", "masse", "volumen", "n"):
        try:
            given, wert = kern.lies_menge(text, groesse)
        except ValueError:
            continue
        if wert is not None:
            return given, wert
    raise ValueError(t("Nicht lesbar: „{eingabe}“ (Beispiele: 1,5 Äq., 5 mol-%, 200 mg, 10 mL)", eingabe=text))


def mengentext(given: str, wert: float) -> str:
    return f"{sprache.komma(f'{wert:g}')} {t(_EINHEIT[given])}" if given in _EINHEIT else ""


def _tausche(alt: Stoff, o: ansatz.Out, neu: Stoff) -> Stoff:
    """Neuer Stoff mit derselben Menge im chemischen Sinn: gleiche Äquivalente, beim Bezug gleiche Stoffmenge, beim
    Lösungsmittel gleiches Volumen. Gleiche Gramm wären bei anderer Molmasse falsch."""
    given, wert = "", None
    if alt.role == kern.LOESUNGSMITTEL:
        if o.volume is not None:
            given, wert = "ml", o.volume
    elif alt.role != kern.PRODUKT:
        if alt.ref:
            if o.n is not None:
                given, wert = "n", o.n
        elif alt.given in ("eq", "molpct", "n"):
            given, wert = alt.given, alt.value
        elif o.eq is not None:
            given, wert = "eq", o.eq
    if wert is not None:
        wert = float(f"{wert:.6g}")
    return replace(neu, role=alt.role, ref=alt.ref, nu=alt.nu, given=given, value=wert)


def variante(e: Experiment, werte: dict[Spalte, object]) -> Experiment:
    """Die Vorlage mit geänderten Werten (``Stoff`` beim Tauschen, sonst Text); wird erst durch ``Journal.dupliziere`` angelegt."""
    rows, res, namen = [replace(r) for r in e.rows], kern.rechne(e.rows).rows, []
    felder = {}
    for (art, i), wert in sorted(werte.items(), key=lambda x: x[0][0] == MENGE):  # erst tauschen, dann Mengen
        if art == TAUSCH:
            rows[i] = _tausche(e.rows[i], res[i], wert)
            namen.append(sprache.label(wert))
        elif art == MENGE:
            rows[i].given, rows[i].value = menge(wert, rows[i])
            namen.append(f"{mengentext(rows[i].given, rows[i].value)} {sprache.label(rows[i])}")
        else:
            felder[art] = wert
            namen.append(wert)
    bisher = kern.grad(e.bedingungen()[0])
    schritte = [replace(s, temperatur=felder[TEMPERATUR]) if TEMPERATUR in felder and kern.grad(s.temperatur) == bisher != "" else s
                for s in e.schritte]
    name = kern.anzeigename(e, t("Ansatz"))
    # der Unterschied zuerst: hinten schnitte ihn die schmale Liste ab
    return replace(e, name=f"{', '.join(namen)} – {name}" if namen else name, rows=rows, schritte=schritte, **felder)


def oeffne_zelle(t: QtWidgets.QTableWidget, r: int, c: int) -> None:
    """Ein Klick genügt zum Tippen, auch in der Zelle, in der man gerade war."""
    if t.state() != t.State.EditingState:
        t.editItem(t.item(r, c))


class ReiheDialog(QtWidgets.QDialog):
    """Eine Zeile je Ansatz, eine Spalte je Größe, die sich ändert. Grau steht, was aus der Vorlage kommt."""

    def __init__(self, parent, e: Experiment, waehle) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Versuchsreihe anlegen"))
        self.e, self.waehle = e, waehle  # waehle(Rolle) → Stoff oder None
        self.spalten: list[Spalte] = []
        self.werte: list[dict[Spalte, object]] = []
        self.name = QtWidgets.QLineEdit(t("Reihe {name}", name=kern.anzeigename(e, e.id)))
        self.anzahl = QtWidgets.QSpinBox(minimum=1, maximum=24, value=4)
        self.anzahl.valueChanged.connect(self._zeige)
        self.wahl = QtWidgets.QToolButton(objectName="menuButton", text=t("+ Was soll sich ändern?"))
        self.wahl.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        m = QtWidgets.QMenu(self)
        self.aktionen: dict[Spalte, QtGui.QAction] = {}

        def dazu(spalte: Spalte) -> None:
            a = m.addAction(self._titel(spalte))
            a.setCheckable(True)
            a.toggled.connect(lambda an, spalte=spalte: self._spalte(spalte, an))
            self.aktionen[spalte] = a

        dazu((TEMPERATUR, -1))
        dazu((ZEIT, -1))
        m.addSeparator()
        for i, s in enumerate(e.rows):
            dazu((TAUSCH, i))
        m.addSeparator()
        for i, s in enumerate(e.rows):
            if not s.ref and s.role != kern.PRODUKT:
                dazu((MENGE, i))
        self.wahl.setMenu(m)
        self.tabelle = QtWidgets.QTableWidget()
        self.tabelle.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.AllEditTriggers)
        self.tabelle.cellClicked.connect(self._klick)
        self.tabelle.itemChanged.connect(self._eingabe)
        self.fehler = QtWidgets.QLabel(objectName="notice", wordWrap=True, visible=False, textFormat=QtCore.Qt.TextFormat.PlainText)
        self.hinweis = QtWidgets.QLabel(objectName="muted", wordWrap=True)
        self.knopf = ui.button("", self.accept, primary=True)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel(t("Vorlage: {id} {name}", id=e.id, name=kern.anzeigename(e, "")), objectName="abschnitt",
                                       wordWrap=True, textFormat=QtCore.Qt.TextFormat.PlainText))
        form = QtWidgets.QFormLayout()
        form.addRow(t("Neues Unterprojekt"), self.name)
        form.addRow(t("Zahl der Ansätze"), self.anzahl)
        lay.addLayout(form)
        lay.addLayout(ui.row(self.wahl))
        lay.addWidget(self.tabelle, 1)
        lay.addWidget(self.fehler)
        lay.addWidget(self.hinweis)
        unten = QtWidgets.QHBoxLayout()
        unten.addStretch(1)
        unten.addWidget(self.knopf)
        unten.addWidget(ui.button(t("Abbrechen"), self.reject))
        lay.addLayout(unten)
        for k in self.findChildren(QtWidgets.QPushButton):
            k.setAutoDefault(False)  # Eingabetaste in einer Zelle soll nichts anlegen
        self.resize(820, 520)
        self._zeige()

    def _titel(self, spalte: Spalte, kopf: bool = False) -> str:
        """Menüeintrag; ``kopf``: kürzer für die Spaltenüberschrift."""
        art, i = spalte
        if art in (TEMPERATUR, ZEIT):
            return t(merke("Temperatur") if art == TEMPERATUR else merke("Zeit"))
        s = self.e.rows[i]
        if art == MENGE:
            titel = t("Menge von {name}", name=sprache.label(s))
        elif kopf:
            titel = f"{t(s.role)} {sprache.label(s)}"
        else:
            titel = t("{rolle} {name} austauschen", rolle=t(s.role), name=sprache.label(s))
        return titel if kopf else titel.replace("&", "&&")

    def _vorlage(self, spalte: Spalte) -> str:
        art, i = spalte
        if art in (TEMPERATUR, ZEIT):
            return getattr(self.e, art)
        s = self.e.rows[i]
        return sprache.label(s) if art == TAUSCH else mengentext(s.given, s.value) if s.value is not None else ""

    def _spalte(self, spalte: Spalte, an: bool) -> None:
        if an:
            self.spalten.append(spalte)
        else:
            self.spalten.remove(spalte)
            for w in self.werte:
                w.pop(spalte, None)
        self._zeige()

    def _zeige(self) -> None:
        tabelle, n = self.tabelle, self.anzahl.value()
        self.werte += [{} for _ in range(n - len(self.werte))]  # beim Verkleinern bleibt Eingetragenes für später erhalten
        tabelle.blockSignals(True)
        tabelle.setColumnCount(len(self.spalten))
        tabelle.setRowCount(n)
        tabelle.setHorizontalHeaderLabels([self._titel(s, kopf=True) for s in self.spalten])
        tabelle.setVerticalHeaderLabels([t("Ansatz{nr}", nr=f" {r + 1}") for r in range(n)])
        tabelle.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        for r in range(n):
            for c, spalte in enumerate(self.spalten):
                wert = self.werte[r].get(spalte)
                item = QtWidgets.QTableWidgetItem(self._vorlage(spalte) if wert is None else
                                                  sprache.label(wert) if isinstance(wert, Stoff) else wert)
                if wert is None:
                    item.setForeground(QtGui.QColor("#9a9891"))
                if spalte[0] == TAUSCH:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    item.setToolTip(t("Klick wählt einen anderen Stoff, Rechtsklick nimmt wieder den der Vorlage"))
                tabelle.setItem(r, c, item)
        tabelle.blockSignals(False)
        self.knopf.setText(t("{n} Ansatz anlegen" if n == 1 else "{n} Ansätze anlegen", n=n))
        self.knopf.setEnabled(bool(self.spalten))
        self._hinweis()

    def _hinweis(self, fehler: str = "") -> None:
        self.fehler.setText(fehler)
        self.fehler.setVisible(bool(fehler))
        text = []
        if not self.spalten:
            text.append(t("Wähle zuerst, was sich von Ansatz zu Ansatz ändern soll. Es darf auch mehreres sein."))
        else:
            text.append(t("Grau kommt aus der Vorlage. Durchführung und Mengen werden übernommen; beim Austauschen bleiben die Äquivalente gleich."))
        rollen = {self.e.rows[i].role for w in self.werte[:self.anzahl.value()] for art, i in w if art == TAUSCH}
        if kern.EDUKT in rollen and kern.PRODUKT not in rollen and any(s.role == kern.PRODUKT for s in self.e.rows):
            text.append(t("Achtung: Edukt geändert, Produkt nicht. Entsteht ein anderes Produkt, tausche es auch aus, sonst stimmt die Ausbeute nicht."))
        self.hinweis.setText("\n".join(text))

    def _klick(self, r: int, c: int) -> None:
        spalte = self.spalten[c]
        if spalte[0] == TAUSCH and (s := self.waehle(self.e.rows[spalte[1]].role)) is not None:
            self.werte[r][spalte] = s
            self._zeige()
        elif spalte[0] != TAUSCH:
            oeffne_zelle(self.tabelle, r, c)

    def contextMenuEvent(self, ev) -> None:
        punkt = self.tabelle.viewport().mapFromGlobal(ev.globalPos())
        if (item := self.tabelle.itemAt(punkt)) and self.tabelle.viewport().rect().contains(punkt):
            self.werte[item.row()].pop(self.spalten[item.column()], None)
            self._zeige()

    def _eingabe(self, item) -> None:
        spalte, text, fehler = self.spalten[item.column()], item.text().strip(), ""
        w = self.werte[item.row()]
        if not text or text == self._vorlage(spalte):
            w.pop(spalte, None)
        elif spalte[0] == MENGE:
            try:
                w[spalte] = mengentext(*menge(text, self.e.rows[spalte[1]]))
            except ValueError as err:
                fehler = str(err)
        else:
            w[spalte] = text
        QtCore.QTimer.singleShot(0, self, lambda: (self._zeige(), self._hinweis(fehler)))  # der Editor schließt gerade

    def accept(self) -> None:
        self.setFocus()  # offene Zelle übernehmen
        super().accept()

    def ergebnis(self) -> list[Experiment]:
        return [variante(self.e, w) for w in self.werte[:self.anzahl.value()]]


# ------------------------------------------------------------------ Ergebnisse
def _prozent(wert: float | None) -> str:
    return "" if wert is None else kern.prozent(wert)


def tabelle(experimente: list[Experiment], nummern: dict | None = None) -> tuple[list[str], list[list[str]]]:
    """(Kopf, Zeilen): eine Zeile je Ansatz, dazu nur die Bedingungen, die sich unterscheiden, und die Ergebnisse."""
    paare = [list(zip(e.rows, kern.rechne(e.rows).rows)) for e in experimente]
    kopf, spalten = [t("Ansatz{nr}", nr="")], [[e.id for e in experimente]]

    def dazu(titel: str, werte: list[str], immer: bool = False) -> None:
        if immer or len(set(werte)) > 1:
            kopf.append(titel)
            spalten.append([w or "–" for w in werte])

    for rolle in kern.GRUPPEN:
        stoffe = [{(suche._schluessel(s), "" if rolle == kern.PRODUKT else suche._menge(s, o)):
                   sprache.label(s) + (f" ({n})" if (n := fett(nummern, s)) else "")
                   for s, o in p if s.role == rolle} for p in paare]
        gleich = set.intersection(*(set(x) for x in stoffe)) if stoffe else set()
        rest = [{k: name for k, name in x.items() if k not in gleich} for x in stoffe]
        mengen = {m for x in rest for _, m in x}
        # überall gleich viel: dann genügt der Name
        dazu(t(rolle), [" + ".join(name if len(mengen) == 1 or m in ("", t("ja")) else f"{name} ({m})" for (_, m), name in x.items())
                        for x in rest])
    dazu(t("Temperatur"), [kern.dezimal(e.bedingungen()[0]) for e in experimente])
    dazu(t("Zeit"), [kern.dezimal(e.bedingungen()[1]) for e in experimente])
    dazu(t("Status"), [t(e.status) for e in experimente])
    # shortcut: bei mehreren Produkten stehen die Ausbeuten nebeneinander in einer Zelle, eigene Spalten erst bei Bedarf
    dazu(t("Ausbeute"), [suche.ausbeutewerte(e) for e in experimente], True)
    if any(e.nmr_umsatz for e in experimente):
        dazu(t("Umsatz (NMR)"), [_prozent(e.nmr_umsatz.umsatz) if e.nmr_umsatz else "" for e in experimente], True)
    if any(e.nmr_umsatz and e.nmr_umsatz.ausbeute is not None for e in experimente):
        dazu(t("NMR-Ausbeute"), [_prozent(e.nmr_umsatz.ausbeute) if e.nmr_umsatz else "" for e in experimente], True)
    return kopf, [list(z) for z in zip(*spalten)]


class Seite(QtWidgets.QWidget):
    """Nur zum Lesen; ein Klick auf eine Zeile öffnet die Reaktion."""
    zurueck = QtCore.Signal()
    oeffnen = QtCore.Signal(str)
    word = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.titel, self.experimente = "", []
        self.tabelle = QtWidgets.QTableWidget(wordWrap=True)
        self.tabelle.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.tabelle.verticalHeader().hide()
        self.tabelle.cellClicked.connect(lambda r, _: self.oeffnen.emit(self.experimente[r].id))
        self.tabelle.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addLayout(ui.row(ui.button(t("Zurück zur Übersicht"), self.zurueck.emit), ui.button(t("Als Word speichern …"), self.word.emit),
                             QtWidgets.QLabel(t("Gezeigt werden nur Bedingungen, die sich unterscheiden. Ein Klick öffnet die Reaktion."),
                                              objectName="muted"), stretch_last=True))
        lay.addWidget(self.tabelle, 1)

    def zeige(self, titel: str, experimente: list[Experiment], nummern: dict | None = None) -> None:
        self.titel, self.experimente, self.nummern = titel, experimente, nummern
        kopf, zeilen = tabelle(experimente, nummern)
        blatt = self.tabelle
        blatt.clear()
        blatt.setColumnCount(len(kopf))
        blatt.setRowCount(len(zeilen))
        blatt.setHorizontalHeaderLabels(kopf)
        blatt.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        for r, werte in enumerate(zeilen):
            for c, text in enumerate(werte):
                item = QtWidgets.QTableWidgetItem(ohne(text))
                item.setToolTip(ohne(text))
                blatt.setItem(r, c, item)
        blatt.resizeRowsToContents()
        blatt.scrollToTop()
