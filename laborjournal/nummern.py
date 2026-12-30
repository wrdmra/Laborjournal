"""Stoffnummern wie in einer Abschlussarbeit (1, 2, 3a …): je oberstem Projekt eine Zählung, gleicher Stoff = gleiche Struktur.
Gespeichert wird nur am Projekt (Schlüssel des Stoffs → Nummer), nie im Namen des Stoffs."""

from __future__ import annotations

import re

from PySide6 import QtCore, QtGui, QtWidgets
from peakwerk import ui

from . import kern, sprache, suche, syntheseweg
from .kern import Experiment, Stoff
from .sprache import t

Qt = QtCore.Qt
AUF, ZU = "\ue000", "\ue001"  # Anfang und Ende von Fettdruck in Berichtstexten


def schluessel(s: Stoff) -> str:
    k = suche._schluessel(s)
    return "" if k == "|" else k  # Zeile ohne jede Angabe


def nummer(nummern: dict | None, s: Stoff) -> str:
    return nummern.get(schluessel(s), "") if nummern else ""


def fett(nummern: dict | None, s: Stoff) -> str:
    """Stoffnummer für Berichtstexte, zum Fettdrucken markiert; leer, wenn keine vergeben ist."""
    return f"{AUF}{n}{ZU}" if (n := nummer(nummern, s)) else ""


def ohne(text: str) -> str:
    """Berichtstext ohne die Zeichen für Fettdruck, z. B. für das Fenster."""
    return text.replace(AUF, "").replace(ZU, "")


def von(journal: kern.Journal, e: Experiment) -> dict[str, str]:
    """Die Nummern, die für diese Reaktion gelten: die ihres obersten Projekts."""
    weg = journal.pfad(e.projekt)
    return weg[0].nummern if weg else {}


def von_allen(journal: kern.Journal, experimente: list[Experiment]) -> dict[str, str]:
    """Für eine gemeinsame Tabelle; aus verschiedenen Arbeiten gemischt gibt es keine Nummern."""
    wurzeln = {weg[0].id if (weg := journal.pfad(e.projekt)) else "" for e in experimente}
    return von(journal, experimente[0]) if len(wurzeln) == 1 else {}


# ------------------------------------------------------------------ Liste und Reihenfolge
def reihenfolge(experimente: list[Experiment]) -> list[str]:
    """Edukte und Produkte in der Reihenfolge der Synthese: erst alles, woraus ein Stoff hergestellt wird, dann er selbst."""
    es = sorted(experimente, key=lambda e: (len(e.id), e.id))
    aus: dict[str, list[str]] = {}  # Produkt → Edukte
    for e in es:
        edukte = [k for s in e.rows if s.role == kern.EDUKT and (k := schluessel(s))]
        for s in e.rows:
            if s.role == kern.PRODUKT:
                aus.setdefault(schluessel(s), []).extend(edukte)
    folge, gesehen = [], {""}

    def besuche(k: str) -> None:
        if k not in gesehen:  # auch Kreise (hin und zurück) nur einmal
            gesehen.add(k)
            for v in aus.get(k, []):
                besuche(v)
            folge.append(k)

    for e in es:
        for rolle in (kern.EDUKT, kern.PRODUKT):
            for s in e.rows:
                if s.role == rolle:
                    besuche(schluessel(s))
    return folge


def automatisch(folge: list[str], vergeben: dict[str, str]) -> dict[str, str]:
    """Stoffe ohne Nummer bekommen die nächste freie ganze Zahl; Vorhandenes bleibt. „3a“ oder „rac-3“ belegen die 3, „S3“ nicht."""
    belegt = {int(m[1]) for n in vergeben.values() if (m := re.search(r"(?:^|-)(\d+)[a-z'′]*$", n, re.IGNORECASE))}
    neu, i = dict(vergeben), 1
    for k in folge:
        if not neu.get(k):
            while i in belegt:
                i += 1
            neu[k] = str(i)
            belegt.add(i)
    return neu


def doppelte(nummern: dict[str, str]) -> set[str]:
    """Schlüssel, deren Nummer noch ein anderer Stoff trägt (Groß- und Kleinschreibung gleich)."""
    zaehler: dict[str, list[str]] = {}
    for k, n in nummern.items():
        if n:
            zaehler.setdefault(n.casefold(), []).append(k)
    return {k for ks in zaehler.values() if len(ks) > 1 for k in ks}


def verschiebe(journal: kern.Journal, p: kern.Projekt, ziel: str) -> int | None:
    """Projekt verschieben und die Nummern mitnehmen. Gibt zurück, wie viele Stoffe in der neuen Arbeit eine andere
    Nummer haben, ``None``, wenn sich das Projekt nicht dorthin verschieben lässt."""
    alt = journal.pfad(p.id)[0]
    ordner = {q.id for q in journal.projekte if p in journal.pfad(q.id)}
    meine = {schluessel(s) for e in journal.experimente.values() if e.projekt in ordner for s in e.rows}
    mit = {k: n for k, n in alt.nummern.items() if k in meine}
    if not journal.verschiebe_projekt(p, ziel):
        return None
    neu = journal.pfad(p.id)[0]
    if neu is alt or not mit:
        return 0
    # wird p zur eigenen Arbeit, gilt das Jetzige vor früher Gespeichertem; sonst gelten die Nummern der Zielarbeit
    erst, dann = (mit, p.nummern) if neu is p else (neu.nummern, mit)
    zusammen, belegt = dict(erst), {n.casefold() for n in erst.values()}
    for k, n in dann.items():
        if k not in zusammen and n.casefold() not in belegt:
            zusammen[k] = n
            belegt.add(n.casefold())
    neu.nummern = zusammen  # p.nummern bleibt liegen: zurückgeschoben ist alles wieder da
    journal.speichere_projekte()
    return sum(zusammen.get(k) != n for k, n in mit.items())


# ------------------------------------------------------------------ Dialog
class NummernDialog(QtWidgets.QDialog):
    """Eine Zeile je Edukt oder Produkt der Arbeit; ``nummern`` nach „Speichern“."""

    def __init__(self, parent, journal: kern.Journal, projekt: kern.Projekt, strukturbild) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Stoffnummern – {name}", name=projekt.name))
        experimente = syntheseweg.baum(journal, projekt.id)
        stoffe: dict[str, Stoff] = {}
        vorkommen: dict[str, list[str]] = {}
        for e in sorted(experimente, key=lambda e: (len(e.id), e.id)):
            fehl = e.status == kern.STATUS[3]
            for s in e.rows:
                if s.role in (kern.EDUKT, kern.PRODUKT) and (k := schluessel(s)):
                    stoffe.setdefault(k, s)
                    vorkommen.setdefault(k, []).append(f"{e.id} {t(s.role)}" + (f" ({t(e.status)})" if fehl else ""))
        self.folge = reihenfolge(experimente)
        # fehlgeschlagene Ansätze zählen nicht mit: was nur dort steht, bekäme sonst eine Lücke in der Arbeit
        self.gelungen = [k for k in reihenfolge([e for e in experimente if e.status != kern.STATUS[3]]) if k in stoffe]
        self.gespeichert = projekt.nummern
        self.nummern = dict(projekt.nummern)
        self.tabelle = tabelle = QtWidgets.QTableWidget(len(self.folge), 4)
        tabelle.setHorizontalHeaderLabels([t("Nummer"), t("Struktur"), t("Name"), t("Kommt vor in")])
        tabelle.verticalHeader().hide()
        tabelle.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.AllEditTriggers)
        tabelle.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        kopf = tabelle.horizontalHeader()
        kopf.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Fixed)
        kopf.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for spalte, breite in ((0, 90), (1, 170), (3, 230)):
            tabelle.setColumnWidth(spalte, breite)
        for r, k in enumerate(self.folge):
            s = stoffe[k]
            for c, text in ((0, projekt.nummern.get(k, "")), (1, ""), (2, sprache.label(s)), (3, "\n".join(vorkommen[k]))):
                item = QtWidgets.QTableWidgetItem(text)
                if c:
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    item.setToolTip(text)
                tabelle.setItem(r, c, item)
            if s.smiles:
                tabelle.setCellWidget(r, 1, QtWidgets.QLabel(pixmap=strukturbild(s.smiles, 160, 80), alignment=Qt.AlignmentFlag.AlignCenter))
            tabelle.setRowHeight(r, max(86 if s.smiles else 36, 20 * len(vorkommen[k]) + 8))
        tabelle.cellClicked.connect(self._klick)
        self.fehler = QtWidgets.QLabel(objectName="notice", wordWrap=True, visible=False, textFormat=QtCore.Qt.TextFormat.PlainText)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(ui.muted(t("Die Nummern gelten für das ganze Projekt mit allen Unterprojekten und stehen in Schemata und "
                                 "Berichten. Frei eintragbar (3a, S1, rac-4); ein leeres Feld heißt: keine Nummer.")))
        lay.addWidget(tabelle, 1)
        if not self.folge:
            lay.addWidget(ui.muted(t("Noch keine Edukte oder Produkte in diesem Projekt.")))
        lay.addWidget(self.fehler)
        unten = QtWidgets.QHBoxLayout()
        unten.addWidget(ui.button(t("Automatisch nummerieren"), self._automatisch))
        unten.addStretch(1)
        unten.addWidget(ui.button(t("Speichern"), self.accept, primary=True))
        unten.addWidget(ui.button(t("Abbrechen"), self.reject))
        lay.addLayout(unten)
        for k in self.findChildren(QtWidgets.QPushButton):
            k.setAutoDefault(False)  # Eingabetaste in einer Zelle soll nichts auslösen
        self.resize(860, 620)

    def _klick(self, r: int, c: int) -> None:
        from .reihe import oeffne_zelle  # reihe.py braucht selbst dieses Modul

        if not c:
            self._unmarkiert()
            oeffne_zelle(self.tabelle, r, c)

    def _eingaben(self) -> dict[str, str]:
        self.setFocus()  # offene Zelle übernehmen
        return {k: n for r, k in enumerate(self.folge) if (n := self.tabelle.item(r, 0).text().strip())}

    def _automatisch(self) -> None:
        neu = automatisch(self.gelungen, self._eingaben())
        for r, k in enumerate(self.folge):
            self.tabelle.item(r, 0).setText(neu.get(k, ""))
        self._unmarkiert()

    def _unmarkiert(self) -> None:
        """Die Meldung über doppelte Nummern gilt nur, bis wieder geändert wird."""
        self.fehler.hide()
        for r in range(len(self.folge)):
            self.tabelle.item(r, 0).setBackground(QtGui.QBrush())

    def accept(self) -> None:
        eingaben = self._eingaben()
        doppelt = doppelte(eingaben)
        for r, k in enumerate(self.folge):
            self.tabelle.item(r, 0).setBackground(QtGui.QColor("#f6c7c2") if k in doppelt else QtGui.QBrush())
        if doppelt:
            namen = ", ".join(sorted({eingaben[k] for k in doppelt}, key=str.casefold))
            self.fehler.setText(t("Nicht gespeichert. Diese Nummern sind an verschiedene Stoffe vergeben: {namen} (rot markiert).", namen=namen))
            self.fehler.show()
            return
        # Nummern von Stoffen, die gerade nirgends stehen (z. B. Reaktion im Papierkorb), bleiben, solange sie nicht stören
        belegt = {n.casefold() for n in eingaben.values()}
        self.nummern = {k: n for k, n in self.gespeichert.items() if k not in self.folge and n.casefold() not in belegt} | eingaben
        super().accept()
