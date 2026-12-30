"""Hauptfenster: links Projekte und Reaktionen, rechts die geöffnete Reaktion oder eine ihrer Messungen."""

from __future__ import annotations

import functools
import html
import importlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.parse
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

from PySide6 import QtCore, QtGui, QtSvg, QtWidgets
from peakwerk import ansatz, lookup, style, ui
from peakwerk.ansatz_view import parse_number
from peakwerk.mol import core as mol

from . import __version__, abgabe, auswerten, auswertung, bericht, dcplatte, fotos, geraete, kern, massen, nummern, papierkorb, planen, reihe, saeule, sprache, stoffdaten, suche, syntheseseite, syntheseweg, update, vergleich
from .filter import Kriterien, pruefung, worte
from .filterdialog import FilterDialog
from .kern import Experiment, Journal, Schritt, Stoff
from .sprache import t

MIME = "application/x-laborjournal-stoff"
Qt = QtCore.Qt
STIL = """
QScrollArea#seite, QWidget#blatt { background: #ffffff; border: none; }
QLabel#abschnitt { font-size: 11pt; font-weight: 600; color: #111111; padding-top: 10px; }
QLineEdit#titel { font-size: 15pt; font-weight: 600; border: 1px solid transparent; padding: 4px 6px; }
QLineEdit#titel:hover { border-color: #dedcd7; }
QLineEdit#titel:focus { border-color: #1f6c9f; }
QTreeWidget::item { padding: 5px 4px; }
QTreeWidget#projekte { background: transparent; border: none; }
QTreeWidget#projekte::item { padding: 4px 2px; }
QTreeWidget#projekte::item:hover { background: #efeee9; }
QTreeWidget#projekte::item:selected { background: #e8e7e2; color: #111111; }
QPushButton#datei { border: none; background: transparent; color: #1f6c9f; text-align: left; padding: 2px 6px; }
QPushButton#datei:hover { text-decoration: underline; }
QPushButton#plus { border: none; background: transparent; color: #1f6c9f; padding: 2px 8px; }
QPushButton#plus:hover { background: #e8e7e2; }
QWidget#sprung { background: #ffffff; border-bottom: 1px solid #ebe9e4; }
QPushButton#sprungziel { border: none; background: transparent; color: #6b6a66; padding: 3px 8px; }
QPushButton#sprungziel:hover { color: #111111; background: #efeee9; }
QLabel#kopftitel { font-size: 15pt; font-weight: 600; color: #111111; padding: 5px 7px; }
QListWidget#uebersicht { border: none; background: #ffffff; padding: 8px 12px; }
QListWidget#uebersicht::item { border-bottom: 1px solid #ebe9e4; padding: 8px; color: #111111; }
QListWidget#uebersicht::item:hover { background: #f6f5f1; }
QListWidget#uebersicht::item:selected { background: #dcebf6; }
QWidget#filterhinweis { background: #ffeeb8; border-radius: 4px; }
QWidget#filterhinweis QLabel { background: transparent; color: #111111; }
QListWidget#bilder { border: none; background: transparent; }
QTableWidget#literatur { border: none; background: transparent; }
/* Sonst bleibt in den 32×32-Feldern des Periodensystems wegen des Innenabstands nur „…“ */
EditorDialog QToolButton { padding: 1px; }
"""  # de: CSS
# Nur diese Dateien öffnet Windows; Spektren, PDF und Bilder zeigt das Laborjournal selbst
EXTERN = {".tif", ".tiff", ".doc", ".docx", ".ppt", ".pptx", ".odt", ".zip", ".md", ".heic"}


def _messbar(p: Path) -> bool:
    """Könnte eine Messung mit Kurve sein (für „Messungen vergleichen“); am Namen erkannt, ohne die Datei zu lesen."""
    return p.suffix.lower() not in bericht.BILDER | EXTERN | {".pdf", ".mol", ".sdf"}


def einstellungen() -> QtCore.QSettings:
    return QtCore.QSettings(QtCore.QSettings.defaultFormat(), QtCore.QSettings.Scope.UserScope, "laborjournal", "laborjournal")


ui.settings = einstellungen  # auch die Spektrenansichten: nichts mit einem installierten Peakwerk teilen


def fetch_text(url: str) -> str:
    """Abruf im Hintergrund; PubChem meldet öfter kurz „ServerBusy“ (503), dann nach 1, 3 und 6 s noch einmal."""
    for pause in (1, 3, 6):
        try:
            return lookup.fetch_text(url)
        except ConnectionError as e:
            if str(e) not in ("HTTP 429", "HTTP 503"):  # überlastet bzw. zu viele Anfragen
                raise
        time.sleep(pause)
    return lookup.fetch_text(url)


@functools.lru_cache(maxsize=300)
def _vorschau(pfad: Path, _stand: int) -> QtGui.QImage:
    return bericht.lade_bild(pfad, 340, 256)


def vorschau(pfad: Path) -> QtGui.QImage:
    """Kleines Bild eines Fotos; gemerkt, denn große Fotos zu verkleinern dauert je 0,1 s und fiel bei jedem Öffnen an."""
    return _vorschau(pfad, pfad.stat().st_mtime_ns)


def klartext(text: str) -> str:
    """Für Meldungsfenster: „<i>“ in einem Namen bleibt lesbar, statt den Text schräg zu stellen."""
    return QtGui.Qt.convertFromPlainText(text) if QtGui.Qt.mightBeRichText(text) else text


def melde(parent, fehler) -> None:
    QtWidgets.QMessageBox.warning(parent, "Laborjournal", klartext(str(fehler)))


def zeile(*teile) -> QtWidgets.QHBoxLayout:
    """Wie ``ui.row``, aber ohne dessen Höchstbreite für Eingabefelder."""
    lay = QtWidgets.QHBoxLayout()
    for w in teile:
        lay.addWidget(w)
    return lay


def umbrechbar(name: str) -> str:
    """Nullbreiten-Leerzeichen, damit Qt lange Stoffnamen auch hinter Bindestrichen und Klammern umbricht."""
    return re.sub(r"([\-)\]])", "\\1\u200b", name)


def struktur_svg(smiles: str, w: int, h: int) -> bytes:
    """Struktur ganz in Schwarz (``mol.svg`` färbt Heteroatome)."""
    from rdkit.Chem.Draw import rdMolDraw2D

    d = rdMolDraw2D.MolDraw2DSVG(w, h)
    d.drawOptions().useBWAtomPalette()
    d.drawOptions().clearBackground = False
    rdMolDraw2D.PrepareAndDrawMolecule(d, mol.mol(Stoff(smiles=smiles)))
    d.FinishDrawing()
    return d.GetDrawingText().encode()


def strukturbild(smiles: str, w: int, h: int) -> QtGui.QPixmap:
    bild = QtGui.QPixmap(w * 2, h * 2)
    bild.setDevicePixelRatio(2)
    bild.fill(Qt.GlobalColor.white)
    if smiles and mol.kind(smiles) == "smiles":
        maler = QtGui.QPainter(bild)
        QtSvg.QSvgRenderer(QtCore.QByteArray(struktur_svg(smiles, w * 2, h * 2))).render(
            maler, QtCore.QRectF(0, 0, w, h))
        maler.end()
    return bild


def stoff_aus(m: mol.Molecule) -> Stoff:
    return Stoff(name=m.name, formula=m.formula, smiles=m.smiles, cid=m.cid, cas=m.cas)


def zeichne(parent, smiles: str, suchen: bool = False) -> mol.Molecule | None:
    from peakwerk.mol.editor import COLORS, EditorDialog

    COLORS.clear()  # auch im Editor alle Atome schwarz; Valenzfehler bleiben rot
    start = mol.parse_local(smiles, "smiles") if smiles and mol.kind(smiles) == "smiles" else None
    d = EditorDialog(parent, start)
    d.setMinimumWidth(900)  # schmaler wird aus „Aufräumen“, „Einpassen“, „Leeren“ ein „A…n“
    knoepfe = d.findChild(QtWidgets.QDialogButtonBox)

    def fertig() -> None:  # Peakwerk schlösse auch bei unmöglicher Struktur, die Zeichnung wäre ohne Meldung weg
        if d.molecule() is not None:
            d.accept()
        elif not d.editor.model.atoms:
            melde(d, t("Es ist noch nichts gezeichnet."))
        elif falsch := d.editor.model.valence_errors():
            melde(d, t("So kann es die Struktur nicht geben: Zu viele Bindungen an {atome} (in der Zeichnung rot).\n\n"
                       "Bitte eine Bindung entfernen oder die fehlende Ladung setzen, z. B. N⁺ bei Ammonium. "
                       "Strg+Z nimmt den letzten Schritt zurück.",
                       atome=", ".join(sorted({d.editor.model.atoms[i].element for i in falsch}))))
        else:
            melde(d, t("Diese Struktur lässt sich nicht lesen. Strg+Z nimmt den letzten Schritt zurück."))

    knoepfe.accepted.disconnect(d.accept)
    knoepfe.accepted.connect(fertig)
    if suchen:  # derselbe Editor wie beim Anlegen eines Stoffs: sagen, wozu er hier offen ist
        d.setWindowTitle(t("Struktursuche"))
        d.layout().insertWidget(0, QtWidgets.QLabel(t("Zeichne ein Molekül oder nur einen Teil davon. „Suchen“ zeigt alle "
                                                      "Reaktionen im Journal, in denen es vorkommt."), wordWrap=True))
        knoepfe.button(knoepfe.StandardButton.Ok).setText(t("Suchen"))
    return d.molecule() if d.exec() else None


# ------------------------------------------------------------------ Stoff bearbeiten
class StoffDialog(QtWidgets.QDialog):
    """Stoffdaten; „Lösung“ für Reagenzien wie n-BuLi 2,5 M in Hexan."""

    def __init__(self, parent, stoff: Stoff, in_reaktion: bool) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Stoff bearbeiten"))
        self.stoff = replace(stoff)
        self.name_vorher, self.cas_vorher = stoff.name.strip(), stoff.cas.strip()
        self.zu = False
        self.finished.connect(lambda _: setattr(self, "zu", True))  # de
        self.bild = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        s = stoff
        zahl = lambda x: "" if x is None else sprache.komma(f"{x:.10g}")  # noqa: E731
        self.name = QtWidgets.QLineEdit(s.name, placeholderText=t("leer = wird gesucht"))
        self.cas = QtWidgets.QLineEdit(s.cas)
        self.smiles = QtWidgets.QLineEdit(s.smiles)
        self.smiles.editingFinished.connect(self._struktur)
        self.formel = QtWidgets.QLineEdit(s.formula)
        self.formel.textChanged.connect(self._molmasse)
        self.m = QtWidgets.QLineEdit(zahl(s.m))
        self.dichte = QtWidgets.QLineEdit(zahl(s.density))
        self.dichte.setToolTip(dichtequelle(s.density_source))
        self.fetch = fetch_text
        self._gewaehlt: tuple[float, str] | None = None  # von PubChem übernommene Dichte und ihre Quelle
        self.gehalt = QtWidgets.QLineEdit(zahl(s.purity), placeholderText="100")
        self.conc = QtWidgets.QLineEdit(zahl(s.conc), placeholderText=t("z. B. 2,5 – leer = Reinstoff"))
        self.solvent = QtWidgets.QLineEdit(s.solvent, placeholderText=t("z. B. Hexan"))
        self.nu = QtWidgets.QLineEdit(zahl(s.nu))
        self.nu.setToolTip(t("Stöchiometrischer Koeffizient in der Reaktionsgleichung"))
        self.pubchem = ui.button(t("Von PubChem …"), self._pubchem_suchen,
                                 t("Dichte, Schmelz- und Siedepunkt und CAS-Nummer abrufen"))
        self.smp_lit = QtWidgets.QLineEdit(s.smp_lit, placeholderText=t("Literaturwert"))
        self.siedepunkt = QtWidgets.QLineEdit(s.siedepunkt, placeholderText=t("Literaturwert"))
        self.herkunft = QtWidgets.QLineEdit(s.herkunft, placeholderText=t("z. B. Sigma-Aldrich, Charge BCCD1234"))
        self.aussehen = QtWidgets.QLineEdit(s.aussehen, placeholderText=t("z. B. farbloser Feststoff"))
        self.schmelzpunkt = QtWidgets.QLineEdit(s.schmelzpunkt, placeholderText=t("z. B. 82–84 °C"))
        form = QtWidgets.QFormLayout()
        form.addRow(t("Name"), self.name)
        form.addRow(t("CAS-Nummer"), self.cas)
        form.addRow("SMILES", zeile(self.smiles, ui.button(t("Zeichnen …"), self._zeichnen)))
        form.addRow(t("Summenformel"), self.formel)
        form.addRow(t("M / (g/mol)"), self.m)
        form.addRow(t("Dichte / (g/mL)"), zeile(self.dichte, self.pubchem))
        form.addRow(t("Gehalt / %"), self.gehalt)
        form.addRow(t("Lösung: c / (mol/L)"), self.conc)
        form.addRow(t("gelöst in"), self.solvent)
        if in_reaktion:
            form.addRow(t("Koeffizient ν"), self.nu)
        if s.role == kern.PRODUKT and in_reaktion:
            form.addRow(t("Aussehen"), self.aussehen)
            form.addRow(t("Schmelzpunkt"), self.schmelzpunkt)
        form.addRow(t("Smp. laut Literatur"), self.smp_lit)
        form.addRow(t("Siedepunkt"), self.siedepunkt)
        if not (s.role == kern.PRODUKT and in_reaktion):
            form.addRow(t("Hersteller, Charge"), self.herkunft)
        self.fehler = QtWidgets.QLabel(objectName="notice", wordWrap=True, visible=False, textFormat=Qt.TextFormat.PlainText)
        box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                         | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        box.accepted.connect(self._fertig)
        box.rejected.connect(self.reject)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(self.bild)
        lay.addLayout(form)
        lay.addWidget(self.fehler)
        lay.addWidget(box)
        self.setMinimumWidth(480)
        self._zeige_bild()
        self._molmasse()

    def _melde(self, text) -> None:
        self.fehler.setText(sprache.i18n.tr(str(text)))  # auch Meldungen aus Peakwerk
        self.fehler.setVisible(bool(str(text)))

    def _zeige_bild(self) -> None:
        self.bild.setPixmap(strukturbild(self.smiles.text().strip(), 280, 130))
        self.bild.setVisible(bool(self.smiles.text().strip()))

    def _molmasse(self) -> None:
        try:
            self.m.setPlaceholderText(t("{m} (aus der Formel)", m=sprache.komma(f"{ansatz.formula_mass(self.formel.text()):.2f}")))
        except ValueError:
            self.m.setPlaceholderText("")

    def _uebernimm(self, m: mol.Molecule) -> None:
        self.smiles.setText(m.smiles)
        self.formel.setText(m.formula)
        self.m.clear()
        self.stoff.cid = None  # gehört zur alten Struktur
        self._melde("")
        if self.stoff.smiles:  # Literaturwerte der alten Struktur wären jetzt falsch
            weg = [(self.dichte, t("Dichte"))] if self.stoff.density_source.startswith("PubChem") and self.dichte.text() else []
            weg += [(f, titel) for f, alt, titel in ((self.smp_lit, self.stoff.smp_lit, t("Schmelzpunkt")),
                                                     (self.siedepunkt, self.stoff.siedepunkt, t("Siedepunkt"))) if alt and f.text() == alt]
            for feld, _ in weg:
                feld.clear()
            if weg:
                self._melde(t("Entfernt, weil zur alten Struktur gehörig: {liste}.", liste=", ".join(titel for _, titel in weg)))
        self._zeige_bild()

    def _struktur(self) -> None:
        text = self.smiles.text().strip()
        if text == self.stoff.smiles:
            return
        try:
            if text:
                self._uebernimm(mol.parse_local(text, "smiles"))
            self.stoff.smiles = self.smiles.text().strip()
        except ValueError as e:
            self._melde(e)
        self._zeige_bild()

    def _zeichnen(self) -> None:
        if (m := zeichne(self, self.smiles.text().strip())) is not None and m.smiles != self.stoff.smiles:
            self._uebernimm(m)
            self.stoff.smiles = m.smiles

    def _angaben(self) -> tuple[str, str, str]:
        return self.name.text().strip(), self.cas.text().strip(), self.smiles.text().strip()

    def _pubchem_suchen(self) -> None:
        from peakwerk.mol.view import cache_dir

        name, cas, smiles = stand = self._angaben()
        s = replace(self.stoff, name=name, cas=cas, smiles=smiles)
        if not smiles and (name, cas) != (self.name_vorher, self.cas_vorher):
            s.cid = None  # ohne Struktur gehört die Nummer zum alten Namen
        self.pubchem.setEnabled(False)
        self._melde(t("Frage PubChem …"))
        fetch = self.fetch
        ui.background(self, lambda: stoffdaten.hole(s, fetch, cache_dir()), lambda r: self._pubchem_da(stand, r))

    def _pubchem_da(self, stand, ergebnis) -> None:
        if self.zu:
            return
        self.pubchem.setEnabled(True)
        if stand != self._angaben():
            self._melde(t("Die Angaben wurden inzwischen geändert, bitte noch einmal abrufen."))
            return
        if isinstance(ergebnis, Exception):
            self._melde(ergebnis if isinstance(ergebnis, stoffdaten.Unbekannt) else
                        t("PubChem ist gerade überlastet, später noch einmal versuchen.") if "503" in str(ergebnis)
                        else t("PubChem ist nicht erreichbar: {fehler}", fehler=ergebnis))
            return
        felder = {"density": self.dichte, "smp_lit": self.smp_lit, "siedepunkt": self.siedepunkt, "cas": self.cas}
        d = stoffdaten.Uebernahme(self, ergebnis, {k: f.text().strip() for k, f in felder.items()},
                                  bool(self.conc.text().strip()))
        if d.leer:
            self._melde(t("PubChem nennt dazu keine verwertbaren Angaben."))
            return
        self._melde("")
        self.stoff.cid = ergebnis["cid"]
        if not d.exec():
            return
        for k, wert in d.wahl().items():
            if k == "density":
                self._gewaehlt = wert
                felder[k].setText(sprache.komma(f"{wert[0]:.6g}"))
                felder[k].setToolTip(dichtequelle(wert[1]))
            else:
                felder[k].setText(wert)

    def _fertig(self) -> None:
        s = self.stoff
        werte = {}
        for feld, attribut, titel in ((self.m, "m", "M"), (self.dichte, "density", t("Dichte")), (self.gehalt, "purity", t("Gehalt")),
                                      (self.conc, "conc", t("Konzentration")), (self.nu, "nu", t("Koeffizient"))):
            try:
                werte[attribut] = parse_number(feld.text())
                if werte[attribut] == 0 or attribut == "purity" and (werte[attribut] or 0) > 100:
                    raise ValueError
            except ValueError:
                self._melde(t("{titel}: „{wert}“ ist kein gültiger Wert.", titel=titel, wert=feld.text()))
                return
        if werte["nu"] is None:
            werte["nu"] = 1.0
        smiles, formel = self.smiles.text().strip(), self.formel.text().strip()
        if smiles and mol.kind(smiles) != "smiles":
            self._melde(t("SMILES nicht lesbar."))
            return
        if formel and werte["m"] is None:
            try:
                ansatz.formula_mass(formel)
            except ValueError as e:
                self._melde(e)
                return
        if not (self.name.text().strip() or formel):
            self._melde(t("Bitte einen Namen eintragen."))
            return
        if self._gewaehlt and werte["density"] == float(f"{self._gewaehlt[0]:.6g}"):
            s.density_source = self._gewaehlt[1]
        elif werte["density"] != s.density:  # selbst eingetragen
            s.density_source = ""
        self.stoff = replace(s, name=self.name.text().strip(), cas=self.cas.text().strip(), smiles=smiles, formula=formel,
                             solvent=self.solvent.text().strip(), herkunft=self.herkunft.text().strip(),
                             aussehen=self.aussehen.text().strip(), schmelzpunkt=self.schmelzpunkt.text().strip(),
                             smp_lit=self.smp_lit.text().strip(), siedepunkt=self.siedepunkt.text().strip(), **werte)
        self.accept()


# ------------------------------------------------------------------ Stoff hinzufügen
class NeuDialog(QtWidgets.QDialog):
    """Stoff für eine Gruppe der Reaktion suchen, zeichnen oder aus den schon verwendeten wählen; Ergebnis ``stoff``."""

    def __init__(self, parent, rolle: str, bekannte: list[Stoff]) -> None:
        super().__init__(parent)
        self.setWindowTitle(hinzufuegen(rolle))
        self.resize(460, 520)
        self.stoff: Stoff | None = None
        self.bekannte = bekannte
        self.rolle = rolle
        self.zu = False  # geschlossen: eine späte Antwort aus dem Netz öffnet nichts mehr
        self.finished.connect(lambda _: setattr(self, "zu", True))  # de
        self.fetch = fetch_text
        self.eingabe = QtWidgets.QLineEdit(placeholderText=t("Name, CAS-Nummer, PubChem-CID, SMILES oder Summenformel"))
        self.eingabe.setToolTip(t("Namen, CAS- und PubChem-Nummern werden bei PubChem gesucht; Deutsche Namen werden über Wikidata gefunden; "
                                "gesendet wird nur dieser Text."))
        self.eingabe.textChanged.connect(self._filtere)
        self.knopf = ui.button(t("Suchen"), self.suche, primary=True)
        self.status = QtWidgets.QLabel(objectName="muted", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.liste = QtWidgets.QListWidget()
        self.liste.setIconSize(QtCore.QSize(96, 64))
        self.liste.setWordWrap(True)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.liste.itemActivated.connect(self._bekannt)
        self.liste.itemClicked.connect(self._bekannt)
        self.titel = QtWidgets.QLabel(t("Lösungsmittel (Klick übernimmt)" if rolle == kern.LOESUNGSMITTEL else "Schon verwendet (Klick übernimmt)"),
                                      objectName="muted")
        for b, s in enumerate(bekannte):
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(strukturbild(s.smiles, 96, 64)),
                                             "\n".join(z for z in (umbrechbar(sprache.label(s)), kern.loesung(s) or t(self._weitere(s)) or s.formula) if z))
            item.setData(Qt.ItemDataRole.UserRole, b)
            self.liste.addItem(item)
        for w in (self.titel, self.liste):
            w.setVisible(bool(bekannte))
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(self.eingabe)
        lay.addLayout(ui.row(self.knopf, ui.button(t("Struktur zeichnen …"), self.zeichne_neu)))
        lay.addWidget(self.status)
        lay.addWidget(self.titel)
        lay.addWidget(self.liste, 1)
        if not bekannte:
            lay.addStretch(1)
            self.resize(460, 150)

    @staticmethod
    def _weitere(s: Stoff) -> str:
        return kern.WEITERE_NAMEN.get(s.smiles or s.name, "")

    def _filtere(self, text: str) -> None:
        for i in range(self.liste.count()):
            s = self.bekannte[i]
            self.liste.item(i).setHidden(text.strip().lower() not in
                                           f"{s.name} {sprache.label(s)} {s.formula} {s.cas} {s.smiles} {s.cid or ''} {self._weitere(s)} {t(self._weitere(s))}".lower())

    def _bekannt(self, item) -> None:
        self._fertig(replace(self.bekannte[item.data(Qt.ItemDataRole.UserRole)]))

    def _fertig(self, s: Stoff) -> None:
        if self.stoff is None:  # Doppelklick meldet zweimal
            self.stoff = s
            self.accept()

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.suche()
        else:
            super().keyPressEvent(e)

    def _dialog(self, s: Stoff) -> None:
        d = StoffDialog(self, s, False)
        if d.exec():
            self._fertig(d.stoff)

    def zeichne_neu(self) -> None:
        if (m := zeichne(self, "")) is not None:
            self._dialog(stoff_aus(m))

    def suche(self) -> None:
        text = self.eingabe.text().strip()
        if not text or not self.knopf.isEnabled():
            return
        if self.rolle == kern.LOESUNGSMITTEL:  # „THF“ und Enter: ohne Umweg über das Netz
            for s in kern.VORAUSWAHL:
                if text.lower() in (n.lower() for n in (s.name, sprache.label(s), *self._weitere(s).split(", "), *t(self._weitere(s)).split(", "))):
                    self._fertig(replace(s))
                    return
        if smiles := kern.KUERZEL.get(text):
            self._dialog(stoff_aus(replace(mol.parse_local(smiles, "smiles"), name=text)))
            return
        try:
            art = mol.kind(text)
            if art not in mol.REMOTE:
                self._dialog(stoff_aus(mol.parse_local(text, art)))
                return
            if art == "name" and not re.fullmatch(r"(?![HK])[A-Z]{3,}", text):  # sonst eher Abkürzung als Formel, außer HCN, KOH
                try:
                    ansatz.formula_mass(text)
                except ValueError:
                    pass
                else:
                    self._dialog(Stoff(formula=text))
                    return
        except ValueError as e:
            self.status.setText(sprache.i18n.tr(str(e)))
            return
        from peakwerk.mol.view import cache_dir

        self.knopf.setEnabled(False)
        self.status.setText(t("Suche bei PubChem …"))
        ui.background(self, lambda: self._frage(text, art, cache_dir()), lambda r: self._gefunden(text, art, r))

    def _frage(self, text: str, art: str, cache: Path) -> list[mol.Molecule]:
        """Läuft im Hintergrund. Kennt PubChem den Namen nicht, hilft Wikidata mit dem deutschen Namen."""
        treffer = mol.resolve(text, self.fetch, cache)
        if treffer or art != "name":
            return treffer
        try:
            cid = kern.deutsch_cid(text, self.fetch)
        except (ConnectionError, LookupError, ValueError, KeyError, TypeError) as e:
            raise ConnectionError(f"Wikidata: {e}") from e
        return [replace(m, name=text) for m in mol.resolve(f"CID {cid}", self.fetch, cache)] if cid else []

    def _gefunden(self, text: str, art: str, treffer) -> None:
        if self.zu:
            return
        self.knopf.setEnabled(True)
        if isinstance(treffer, ValueError):
            self.status.setText(sprache.i18n.tr(str(treffer)))
            return
        if isinstance(treffer, Exception) or not treffer:
            grund = (t("Die Suche nach deutschen Namen (Wikidata) antwortet gerade nicht, später noch einmal versuchen.")
                     if "Wikidata" in str(treffer) else
                     t("PubChem ist gerade überlastet, später noch einmal versuchen.") if "503" in str(treffer)
                     else t("PubChem ist nicht erreichbar.")) if isinstance(treffer, Exception) else t("„{text}“ nicht gefunden.", text=text)
            self.status.setText(t("{grund} Sonst die Daten von Hand eintragen.", grund=grund))
            self._dialog(Stoff(name=text if art == "name" else "", cas=text if art == "cas" else ""))
            return
        m = treffer[0]
        if len(treffer) > 1:
            namen = [f"{x.name} · {x.formula} · CID {x.cid}" for x in treffer]
            wahl, ok = QtWidgets.QInputDialog.getItem(self, t("Treffer"), t("Mehrere Treffer – bitte wählen"), namen, 0, False)
            if not ok:
                self.status.clear()
                return
            m = treffer[namen.index(wahl)]
        self._fertig(stoff_aus(m))


# ------------------------------------------------------------------ Reaktionstabelle
SPALTEN = [sprache.merke("Stoff"), sprache.merke("Masse"), sprache.merke("Volumen"), sprache.merke("Stoffmenge"),
           sprache.merke("Äquivalente")]
STOFF, MASSE, VOLUMEN, MENGE, AEQ = range(5)
GROESSE = {MASSE: "masse", VOLUMEN: "volumen", MENGE: "n", AEQ: "eq"}
VORGABE = {"mg": (MASSE, "mg"), "g": (MASSE, "g"), "ml": (VOLUMEN, "mL"), "ul": (VOLUMEN, "µL"), "n": (MENGE, "mmol"),
           "eq": (AEQ, ""), "molpct": (AEQ, "mol-%")}
ZEILE, ROLLE, ZUSATZ, FEHLER = (Qt.ItemDataRole.UserRole + i for i in range(4))


def einheit(s: Stoff, spalte: int) -> str:
    """Einheit für eine Zahl ohne Einheit; steht blass im leeren Feld."""
    if s.role == kern.KATALYSATOR and spalte in (MASSE, AEQ):
        return "mg" if spalte == MASSE else t("mol-%")
    return {MASSE: "g", VOLUMEN: "mL", MENGE: "mmol", AEQ: t("Äq.")}[spalte]


def lies_eingabe(text: str, groesse: str) -> tuple[str, float | None]:
    """Wie ``kern.lies_menge``, dazu die englischen Schreibweisen „equiv“ und „mol %“, die so im Feld stehen."""
    text = re.sub(r"(?i)equiv(alents?)?\.?|eq\.", "eq", text)  # de
    return kern.lies_menge(re.sub(r"(?i)mol %", "mol%", text), groesse)


def hinzufuegen(rolle: str) -> str:
    """„Edukt hinzufügen“; im Englischen steht die Rolle mitten im Satz klein."""
    return t("{rolle} hinzufügen", rolle=rolle if sprache.deutsch() else t(rolle).lower())


# „Lösungsmittel“ heißt als Überschrift der Gruppe anders (Mehrzahl) als bei einem einzelnen Stoff
KOEPFE = {kern.EDUKT: sprache.merke("<b>Edukte</b>"), kern.REAGENZ: sprache.merke("<b>Reagenzien</b>"),
          kern.KATALYSATOR: sprache.merke("<b>Katalysatoren</b>"), kern.LOESUNGSMITTEL: sprache.merke("<b>Lösungsmittel</b>"),
          kern.PRODUKT: sprache.merke("<b>Produkte</b>")}


def dichtequelle(quelle: str) -> str:
    """Gespeichert deutsch (``stoffdaten``), angezeigt in der Programmsprache."""
    if quelle == "Tabellenwert, etwa 20 °C":  # de
        return t("Tabellenwert, etwa 20 °C")
    if not sprache.deutsch():
        quelle = quelle.replace("Temperatur nicht genannt", t("Temperatur nicht genannt"))  # de
        quelle = re.sub(r", bei (-?[\d,]+) °C", lambda m: f", at {m[1].replace(',', '.')} °C", quelle)  # de
    return quelle


def eintragbar(s: Stoff | None, spalte: int) -> bool:
    if s is None or spalte not in GROESSE:
        return False
    if s.role == kern.LOESUNGSMITTEL:
        return spalte in (MASSE, VOLUMEN)
    return spalte != AEQ or not (s.ref or s.role == kern.PRODUKT)


SCHLOSS = 24  # Breite des Schlosses links in der Spalte Äquivalente


def mit_schloss(s: Stoff | None) -> bool:
    return s is not None and s.role not in (kern.LOESUNGSMITTEL, kern.PRODUKT)


def male_schloss(p: QtGui.QPainter, mitte: QtCore.QPointF, zu: bool, farbe: QtGui.QColor) -> None:
    """Schlichtes einfarbiges Schloss; offen hängt der Bügel nur auf einer Seite."""
    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing)
    p.translate(mitte)
    p.setPen(QtGui.QPen(farbe, 1.3))
    p.setBrush(farbe if zu else Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QtCore.QRectF(-5, -1, 10, 8), 1.5, 1.5)
    buegel = QtGui.QPainterPath(QtCore.QPointF(-3, -1))
    buegel.lineTo(-3, -4)
    buegel.arcTo(QtCore.QRectF(-3, -7, 6, 6), 180, -180)
    buegel.lineTo(3, -1 if zu else -3.5)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(buegel)
    p.restore()


class Zellen(QtWidgets.QStyledItemDelegate):
    """Name über beliebig viele Zeilen mit den Stoffdaten darunter; Mengen als Eingabefelder."""
    UMBRUCH = int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    @staticmethod
    def _name(index) -> str:
        return umbrechbar(index.data() or "")

    @staticmethod
    def _klein(schrift) -> QtGui.QFont:
        f = QtGui.QFont(schrift)
        f.setPointSizeF(f.pointSizeF() * 0.9)
        return f

    def _hoehen(self, option, index, breite: int) -> tuple[int, int]:
        hoch = QtCore.QRect(0, 0, breite, 10_000)
        return (QtGui.QFontMetrics(option.font).boundingRect(hoch, self.UMBRUCH, self._name(index)).height(),
                QtGui.QFontMetrics(self._klein(option.font)).boundingRect(hoch, self.UMBRUCH, index.data(ZUSATZ) or "").height())

    def sizeHint(self, option, index):
        if index.siblingAtColumn(0).data(ZEILE) is None:
            return QtCore.QSize(0, 28)
        if index.column() != STOFF:
            return QtCore.QSize(0, 38)
        self.initStyleOption(option, index)
        baum = option.widget
        return QtCore.QSize(0, max(38, sum(self._hoehen(option, index, baum.columnWidth(0) - baum.indentation() - 20)) + 10))

    @staticmethod
    def _feld(rect) -> QtCore.QRect:
        return QtCore.QRect(rect.x() + 4, rect.center().y() - 14, rect.width() - 8, 29)

    def paint(self, p, option, index) -> None:
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text, opt.text = opt.text, ""
        opt.widget.style().drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, p, opt.widget)
        s = index.siblingAtColumn(0).data(ZEILE)
        blass = QtGui.QColor(style.MUTED)
        mitte = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        p.save()
        p.setFont(opt.font)
        if s is None:
            p.setPen(blass)
            p.drawText(opt.rect.adjusted(14, 0, 0, 0), mitte, text)
        elif index.column() == STOFF:
            r = opt.rect.adjusted(10, 4, -10, -4)
            hoch, _ = self._hoehen(opt, index, r.width())
            p.setPen(QtGui.QColor(style.TEXT))
            p.drawText(r, self.UMBRUCH, self._name(index))
            p.setFont(self._klein(opt.font))
            p.setPen(QtGui.QColor("#9f2f2d") if index.data(FEHLER) else blass)
            p.drawText(r.adjusted(0, hoch + 2, 0, 0), self.UMBRUCH, index.data(ZUSATZ) or "")
        else:
            r = self._feld(opt.rect)
            if index.column() == AEQ and mit_schloss(s):
                male_schloss(p, QtCore.QPointF(r.x() + SCHLOSS / 2, r.center().y()), s.ref, QtGui.QColor(style.MUTED))
                r = r.adjusted(SCHLOSS, 0, 0, 0)
            if eintragbar(s, index.column()):
                p.setRenderHint(p.RenderHint.Antialiasing)
                p.setPen(QtGui.QColor(style.FIELD))
                p.setBrush(QtGui.QColor("#ffffff"))
                p.drawRoundedRect(QtCore.QRectF(r).adjusted(.5, .5, -.5, -.5), 5, 5)
                if not text:
                    text = einheit(s, index.column())
                    p.setPen(QtGui.QColor("#b5b3ad"))
                else:
                    p.setPen(QtGui.QColor(style.TEXT))
            else:
                p.setPen(QtGui.QColor(style.TEXT) if s.role == kern.PRODUKT else blass)
            p.drawText(r.adjusted(10, 0, -4, 0), mitte, text)
        p.restore()

    def createEditor(self, parent, option, index):
        s = index.siblingAtColumn(0).data(ZEILE)
        if not eintragbar(s, index.column()):
            return None
        return QtWidgets.QLineEdit(parent, placeholderText=einheit(s, index.column()))

    def updateEditorGeometry(self, editor, option, index) -> None:
        r = self._feld(option.rect)
        if index.column() == AEQ and mit_schloss(index.siblingAtColumn(0).data(ZEILE)):
            r = r.adjusted(SCHLOSS, 0, 0, 0)
        editor.setGeometry(r)

    def setModelData(self, editor, model, index) -> None:
        """Nur eine echte Änderung zählt als Eingabe. Eine bloße Zahl behält die Einheit, die im Feld stand."""
        text, alt = editor.text().strip(), index.data() or ""
        if text == alt:
            return
        if re.fullmatch(r"[\d.,]+", text):
            text = f"{text} {re.sub(r'^[0-9., ]+', '', alt) if alt else einheit(index.siblingAtColumn(0).data(ZEILE), index.column())}"
        model.setData(index, text.strip())


SUCHT_NAMEN = sprache.merke("Name wird gesucht …")
KEIN_PUBCHEM = sprache.merke("PubChem antwortet gerade nicht, neuer Versuch folgt (oder Name eintragen: Doppelklick)")
UNBEKANNT = sprache.merke("PubChem und CACTUS durchsucht, kein Name gefunden, bitte selbst eintragen: Doppelklick")


class Reaktionstabelle(QtWidgets.QTreeWidget):
    geaendert = QtCore.Signal()
    neu = QtCore.Signal(str)  # Rolle
    stoff_geaendert = QtCore.Signal(object)
    meldung = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[Stoff] = []
        self.namensstand: dict[tuple[str, str], str] = {}  # (SMILES, Formel) → wie weit die Namenssuche ist
        self.setHeaderLabels([t(x) for x in SPALTEN])
        self.setItemDelegate(Zellen(self))
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setIndentation(12)
        self.setDragDropMode(self.DragDropMode.DragDrop)
        self.setEditTriggers(self.EditTrigger.DoubleClicked | self.EditTrigger.EditKeyPressed
                             | self.EditTrigger.AnyKeyPressed)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menue)
        self.itemChanged.connect(self._eingabe)
        self.itemClicked.connect(self._klick)
        self.itemDoubleClicked.connect(self._doppelklick)
        kopf = self.header()
        kopf.setStretchLastSection(False)
        kopf.setSectionsMovable(False)
        kopf.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Fixed)
        kopf.setSectionResizeMode(STOFF, QtWidgets.QHeaderView.ResizeMode.Stretch)
        kopf.sectionResized.connect(lambda i, *_: i == STOFF and QtCore.QTimer.singleShot(0, self, self._hoehe))

    def mousePressEvent(self, e) -> None:
        index = self.indexAt(e.position().toPoint())
        s = index.siblingAtColumn(0).data(ZEILE)
        links = e.position().x() - self.visualRect(index).x()
        if e.button() == Qt.MouseButton.LeftButton and index.column() == AEQ and mit_schloss(s) and links < SCHLOSS + 4:
            self.setze_schloss(s)
            return
        super().mousePressEvent(e)

    def _klick(self, item, spalte: int) -> None:
        if eintragbar(item.data(0, ZEILE), spalte):
            self.editItem(item, spalte)

    def _doppelklick(self, item, spalte: int) -> None:
        s = item.data(0, ZEILE)
        if spalte == STOFF:
            self.bearbeite()
        elif s is not None and s.ref and spalte == AEQ:
            self.setze_schloss(s)

    # ---- Ziehen und Ablegen
    def mimeTypes(self):
        return [MIME]

    def supportedDropActions(self):
        return Qt.DropAction.CopyAction  # sonst entfernte Qt beim Verschieben die Zeile selbst

    def mimeData(self, items):
        d = QtCore.QMimeData()
        s = items[0].data(0, Qt.ItemDataRole.UserRole) if items else None
        d.setData(MIME, json.dumps({"zeile": next(i for i, r in enumerate(self.rows) if r is s)} if s else {}).encode())
        return d

    def dropMimeData(self, parent, index, data, action):
        if parent is None or not data.hasFormat(MIME):
            return False
        d = json.loads(bytes(data.data(MIME)))
        if parent.parent() is not None:  # auf einer Zeile statt auf der Gruppe abgelegt
            parent, index = parent.parent(), parent.parent().indexOfChild(parent) + 1
        elif index < 0 or not parent.childCount():
            index = None
        if "zeile" not in d:
            return False
        s = self.rows[d["zeile"]]
        rolle = parent.data(0, ROLLE)
        # verzögert: der Neuaufbau löscht Einträge, mit denen Qt beim Ablegen noch arbeitet
        QtCore.QTimer.singleShot(0, self, lambda: self.setze_ein(s, rolle, index))
        return True

    # ---- Änderungen
    def setze_ein(self, s: Stoff, rolle: str, platz: int | None = None) -> None:
        kern.setze_ein(self.rows, s, rolle, platz)
        self._fertig(s)

    def _fertig(self, s: Stoff | None = None) -> None:
        self.zeige(s)
        self.geaendert.emit()

    def gewaehlt(self) -> Stoff | None:
        item = self.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else None

    def _eingabe(self, item, spalte: int) -> None:
        s = item.data(0, Qt.ItemDataRole.UserRole)
        if s is None or spalte not in GROESSE:
            return
        try:
            s.given, s.value = lies_eingabe(item.text(spalte), GROESSE[spalte])
        except ValueError as e:
            self.meldung.emit(str(e))
        else:
            if s.value is None and s.role == kern.EDUKT and not s.ref:  # Feld geleert: zurück auf 1 Äquivalent
                s.given, s.value = "eq", 1.0
            self.meldung.emit("")
            self.geaendert.emit()
        QtCore.QTimer.singleShot(0, self, lambda: self.zeige(s))  # der Editor dieser Zelle schließt gerade

    def bearbeite(self) -> None:
        if (s := self.gewaehlt()) is None:
            self.meldung.emit(t("Zuerst einen Stoff in der Tabelle anklicken."))
            return
        d = StoffDialog(self, s, True)
        if d.exec():
            i = next(i for i, r in enumerate(self.rows) if r is s)
            self.rows[i] = d.stoff
            self._fertig(d.stoff)
            self.stoff_geaendert.emit(d.stoff)

    def entferne(self) -> None:
        if (s := self.gewaehlt()) is None:
            self.meldung.emit(t("Zuerst einen Stoff in der Tabelle anklicken."))
            return
        kern.entferne(self.rows, s)
        self._fertig()

    def setze_schloss(self, s: Stoff) -> None:
        """Offenes Schloss: dieser Stoff wird 1 Äquivalent. Das geschlossene öffnet sich erst, wenn ein anderes schließt,
        denn ohne Bezug ließen sich keine Äquivalente rechnen."""
        if s.ref:
            self.meldung.emit(t("Dieser Stoff ist 1 Äquivalent. Soll ein anderer die 1 sein, dort auf das offene Schloss "
                                "klicken; dann lässt sich hier eine Zahl eintragen."))
            return
        self.meldung.emit("")
        kern.setze_bezug(self.rows, s)
        self._fertig(s)

    def skaliere(self) -> None:
        faktor, ok = QtWidgets.QInputDialog.getDouble(
            self, t("Ansatz skalieren"), t("Alle eingetragenen Massen, Volumen und Stoffmengen mal\n(2 = doppelter Ansatz, 0,5 = halber)"),
            2, 0.001, 1000, 3)
        if ok:
            kern.skaliere(self.rows, faktor)
            self._fertig()

    def _menue(self, punkt) -> None:
        if (s := self.gewaehlt()) is None:
            return
        m = QtWidgets.QMenu(self)
        m.addAction(t("Bearbeiten …"), self.bearbeite)
        for rolle, titel in kern.GRUPPEN.items():
            if rolle != s.role:
                m.addAction(t("Nach „{titel}“ verschieben", titel=t(titel)), lambda r=rolle: self.setze_ein(s, r))
        m.addSeparator()
        m.addAction(t("Entfernen"), self.entferne)
        m.exec(self.viewport().mapToGlobal(punkt))

    # ---- Anzeige
    def zeige(self, aktuell: Stoff | None = None) -> None:
        res = kern.rechne(self.rows)
        self.blockSignals(True)
        self.clear()
        for c in range(MASSE, len(SPALTEN)):  # hier, weil style.sheet leere Tabellen neu misst
            self.setColumnWidth(c, 122)
        for rolle, titel in kern.GRUPPEN.items():
            gruppe = QtWidgets.QTreeWidgetItem(self)
            if rolle == kern.PRODUKT:
                gruppe.setText(MASSE, t("isoliert"))
                gruppe.setText(AEQ, t("Ausbeute"))
            gruppe.setData(0, ROLLE, rolle)
            gruppe.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsDropEnabled)
            gruppe.setFirstColumnSpanned(rolle != kern.PRODUKT)
            for c in range(len(SPALTEN)):
                gruppe.setBackground(c, QtGui.QColor(style.CANVAS))
            plus = ui.button(f"+ {t(rolle)}", lambda rolle=rolle: self.neu.emit(rolle), hinzufuegen(rolle))
            plus.setObjectName("plus")
            kopf = QtWidgets.QWidget()
            lay = QtWidgets.QHBoxLayout(kopf)
            lay.setContentsMargins(8, 0, 4, 0)
            lay.addWidget(QtWidgets.QLabel(t(KOEPFE[rolle])))
            lay.addWidget(plus)
            lay.addStretch(1)
            self.setItemWidget(gruppe, 0, kopf)
            for i, (s, o) in enumerate(zip(self.rows, res.rows)):
                if s.role == rolle:
                    item = self._zeile(gruppe, s, o, i in res.limiting and len(res.limiting) < 2)
                    if s is aktuell:
                        self.setCurrentItem(item)
        self.expandAll()
        self.blockSignals(False)
        self._hoehe()

    def _hoehe(self) -> None:
        self.doItemsLayout()  # Namen brechen je nach Breite anders um
        hoehe = sum(self.sizeHintForIndex(self.indexFromItem(it)).height() for g in range(self.topLevelItemCount())
                    for it in [self.topLevelItem(g), *(self.topLevelItem(g).child(k)
                                                      for k in range(self.topLevelItem(g).childCount()))])
        self.setFixedHeight(hoehe + self.header().sizeHint().height() + 4)

    def _zeile(self, gruppe, s: Stoff, o: ansatz.Out, limitierend: bool) -> QtWidgets.QTreeWidgetItem:
        produkt = s.role == kern.PRODUKT
        komma = sprache.komma
        texte = [sprache.label(s) + (f"  ({s.nu:g}×)" if s.nu != 1 else ""),
                 "" if o.mass is None else ansatz.mass_text(o.mass, sprache.deutsch()),
                 "" if o.volume is None else ansatz.volume_text(o.volume, sprache.deutsch()),
                 "" if o.n is None or s.role == kern.LOESUNGSMITTEL else f"{ansatz.sig(o.n, 3, sprache.deutsch())} mmol", ""]
        if produkt:
            texte[AEQ] = "–" if o.yield_pct is None else komma(t("{x:.1f} %", x=o.yield_pct))
        elif s.ref:
            texte[AEQ] = komma("1.00")
        elif o.eq is not None:
            texte[AEQ] = komma(f"{o.eq:.2f}") if o.eq >= 0.0995 else ansatz.sig(o.eq, 2, sprache.deutsch())
        vorgabe = VORGABE.get(s.given) if s.value is not None else None
        if s.role == kern.EDUKT and (s.given, s.value) == ("eq", 1.0):  # von selbst gesetzt, nicht eingetragen
            vorgabe, texte[AEQ] = None, komma("1.00")
        if vorgabe:  # eigene Eingabe ungerundet zeigen
            texte[vorgabe[0]] = f"{komma(f'{s.value:.10g}')} {t(vorgabe[1]) if vorgabe[1] == 'mol-%' else vorgabe[1]}".strip()
        if o.error:
            zusatz = [sprache.i18n.tr(o.error) + (t(" – Doppelklick auf den Namen zum Eintragen") if "fehlt" in o.error else "")]
        else:
            zusatz = [ansatz._formula_text(s.formula) if s.name.strip() else "", "" if o.m is None else komma(f"{o.m:.2f} g/mol"), kern.loesung(s),
                      "" if s.name.strip() else t(self.namensstand.get((s.smiles, s.formula), "Name eintragen: Doppelklick")),
                      t("Name automatisch aus der Struktur gebildet") if s.name and s.name == s.name_auto else "",
                      "" if s.density is None else komma(f"ρ {s.density:g} g/mL")
                      + (t(" (Temperatur unbekannt)") if "Temperatur nicht genannt" in s.density_source else ""),  # de
                      "" if s.purity is None else t("Gehalt {x} %", x=komma(f"{s.purity:g}")),
                      s.herkunft, s.aussehen, t("Smp. {wert}", wert=s.schmelzpunkt) if s.schmelzpunkt else "",
                      t("theoretisch {m}", m=ansatz.mass_text(o.theo_mass, sprache.deutsch())) if produkt and o.theo_mass is not None else "",
                      t("limitierend") if limitierend else ""]
        item = QtWidgets.QTreeWidgetItem(gruppe, texte)
        item.setData(0, ZEILE, s)
        item.setData(0, ZUSATZ, " · ".join(z for z in zusatz if z))
        item.setData(0, FEHLER, bool(o.error))
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        if s.density is not None and s.density_source:
            for c in (STOFF, VOLUMEN):
                item.setToolTip(c, t("Dichte: {quelle}", quelle=dichtequelle(s.density_source)))
        if vorgabe:
            schrift = item.font(vorgabe[0])
            schrift.setBold(True)
            item.setFont(vorgabe[0], schrift)
            item.setToolTip(vorgabe[0], t("Von dir eingetragen; die übrigen Werte sind daraus berechnet"))
        if s.ref:
            item.setToolTip(AEQ, t("Fest 1 Äquivalent: Änderst du hier die Masse, rechnen sich die anderen Stoffe mit um"))
        elif mit_schloss(s):
            item.setToolTip(AEQ, t("Auf das Schloss klicken: dieser Stoff wird 1 Äquivalent"))
        return item


class Schema(QtWidgets.QWidget):
    """Reaktionsschema, auf die Breite verkleinert, nie vergrößert."""

    def __init__(self) -> None:
        super().__init__()
        self.renderer = QtSvg.QSvgRenderer(self)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)

    def zeige(self, e: Experiment, nr: dict | None = None) -> None:
        try:
            self.renderer.load(QtCore.QByteArray(e.schema(nr).encode()))
        except ValueError:
            self.renderer.load(QtCore.QByteArray())
        self.setVisible(self.renderer.isValid())
        self._passe_an()
        self.update()

    def resizeEvent(self, _) -> None:
        self._passe_an()

    def _passe_an(self) -> None:
        """Nur so hoch, wie das Schema bei dieser Breite wird."""
        g = self.renderer.defaultSize()
        self.setFixedHeight(max(90, round(g.height() * min(1, self.width() / g.width()))) if self.renderer.isValid() else 90)

    def paintEvent(self, _) -> None:
        maler = QtGui.QPainter(self)
        if not self.renderer.isValid():
            return
        g = QtCore.QSizeF(self.renderer.defaultSize())
        if g.width() > self.width() or g.height() > self.height():
            g.scale(QtCore.QSizeF(self.size()), Qt.AspectRatioMode.KeepAspectRatio)
        self.renderer.render(maler, QtCore.QRectF(QtCore.QPointF((self.width() - g.width()) / 2,
                                                                 (self.height() - g.height()) / 2), g))


def schemabild(e: Experiment, groesse: QtCore.QSize, nr: dict | None = None) -> QtGui.QPixmap:
    """Kleines Schema, mittig; leer, solange noch Stoffe fehlen."""
    bild = QtGui.QPixmap(groesse * 2)  # doppelt so fein für hochauflösende Bildschirme
    bild.setDevicePixelRatio(2)
    bild.fill(Qt.GlobalColor.transparent)
    try:
        r = QtSvg.QSvgRenderer(QtCore.QByteArray(e.schema(nr).encode()))
    except ValueError:  # noch keine Stoffe
        return bild
    g = QtCore.QSizeF(r.defaultSize())
    if g.width() > groesse.width() or g.height() > groesse.height():
        g.scale(QtCore.QSizeF(groesse), Qt.AspectRatioMode.KeepAspectRatio)
    maler = QtGui.QPainter(bild)
    r.render(maler, QtCore.QRectF(QtCore.QPointF((groesse.width() - g.width()) / 2, (groesse.height() - g.height()) / 2), g))
    maler.end()
    return bild


class Uebersicht(QtWidgets.QListWidget):
    """Reaktionen mit kleinem Schema untereinander; ein Klick öffnet sie, Strg/Umschalt markiert mehrere zum Vergleichen."""
    BILD = QtCore.QSize(260, 76)

    def __init__(self) -> None:
        super().__init__(objectName="uebersicht", iconSize=self.BILD, verticalScrollMode=self.ScrollMode.ScrollPerPixel)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSelectionMode(self.SelectionMode.ExtendedSelection)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._bilder: dict[str, tuple[str, QtGui.QIcon]] = {}  # Nummer → (Inhalt des Schemas, Bild)
        self._offen: list[tuple] = []  # Bilder, die noch zu zeichnen sind
        self._uhr = QtCore.QTimer(self, interval=0)
        self._uhr.timeout.connect(self._male)

    def zeige(self, eintraege: list[tuple[Experiment, str, dict]]) -> None:
        self.clear()
        self._offen = []
        leer = QtGui.QPixmap(self.BILD)
        leer.fill(Qt.GlobalColor.transparent)
        for e, text, nr in eintraege:
            stand = repr((e.rows, e.bedingungen(), nr))  # ändert sich die Reaktion, wird neu gezeichnet
            alt = self._bilder.get(e.id)
            item = QtWidgets.QListWidgetItem(alt[1] if alt and alt[0] == stand else QtGui.QIcon(leer), text, self)
            item.setData(Qt.ItemDataRole.UserRole, e.id)
            if not alt or alt[0] != stand:
                self._offen.append((item, e, stand, nr))
        self._uhr.start()
        self._male()

    def _male(self) -> None:
        """In Häppchen, damit auch bei hunderten Treffern Tippen und Klicken sofort gehen."""
        ende = time.monotonic() + 0.05
        while self._offen and time.monotonic() < ende:
            item, e, stand, nr = self._offen.pop(0)
            bild = schemabild(e, self.BILD, nr)
            icon = QtGui.QIcon(bild)
            icon.addPixmap(bild, QtGui.QIcon.Mode.Selected)  # sonst blau eingefärbt
            self._bilder[e.id] = stand, icon
            item.setIcon(icon)
        if not self._offen:
            self._uhr.stop()


# ------------------------------------------------------------------ Protokoll mit Timer
class Auswahl(QtWidgets.QComboBox):
    def wheelEvent(self, e) -> None:
        e.ignore()  # Blättern auf der Seite soll keine Auswahl verstellen


# „Schritt“ steht ein, wenn keiner genannt wurde; Vorschläge werden deutsch gespeichert und beim Anzeigen übersetzt
SCHRITTNAMEN = (*kern.SCHRITTE, sprache.merke("Schritt"))


def schritt_anzeige(text: str) -> str:
    return t(text) if text in SCHRITTNAMEN else text


def schritt_gespeichert(text: str) -> str:
    return next((x for x in SCHRITTNAMEN if text == t(x)), text)


def lies_zeitpunkt(text: str) -> datetime:
    """„24.12.2026 20:39“, „2026-12-24 20:39“ oder „24 Dec 2026, 20:39“; sonst ``ValueError``."""
    if m := re.fullmatch(r"(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{4}),? (\d{1,2}:\d\d)", text):
        monat = "jan feb mar apr may jun jul aug sep oct nov dec".split().index(m[2].lower()) + 1  # nicht über die Locale
        text = f"{m[3]}-{monat}-{m[1]} {m[4]}"
    return datetime.strptime(text, "%Y-%m-%d %H:%M" if "-" in text else "%d.%m.%Y %H:%M").astimezone()


class Protokoll(QtWidgets.QWidget):
    geaendert = QtCore.Signal()
    meldung = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.schritte: list[Schritt] = []
        self.auswahl = Auswahl(editable=True, insertPolicy=QtWidgets.QComboBox.InsertPolicy.NoInsert, maxVisibleItems=25)
        self.auswahl.addItems([t(x) for x in kern.SCHRITTE])
        self.auswahl.setCompleter(None)  # ergänzte sonst „Trocknen“ ungefragt zu „Trocknen im Vakuum“
        self.auswahl.setCurrentIndex(-1)
        self.auswahl.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.was = self.auswahl.lineEdit()
        self.was.setPlaceholderText(t("Schritt auswählen oder selbst eintippen, z. B. Zutropfen n-BuLi"))
        self.temperatur = QtWidgets.QLineEdit(placeholderText=t("Temperatur, z. B. −78 °C"))
        self.temperatur.setMaximumWidth(190)
        self.wecker = QtWidgets.QLineEdit(placeholderText=t("Wecker nach …"))
        self.wecker.setToolTip(t("Freiwillig: 30 min, 1,5 h oder 1 h 30 min. Dann meldet sich das Programm, solange es offen ist; "
                                 "die Zeit läuft bis „Stopp“ weiter."))
        self.wecker.setMaximumWidth(140)
        self.wecker.returnPressed.connect(self.start)
        self.was.returnPressed.connect(self.start)
        self.temperatur.returnPressed.connect(self.start)
        self.tabelle = QtWidgets.QTableWidget(0, 6)
        self.tabelle.setHorizontalHeaderLabels([t("Schritt"), t("Temperatur"), t("Start"), t("Ende"), t("Dauer"), ""])
        self.tabelle.verticalHeader().hide()
        self.tabelle.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tabelle.itemChanged.connect(self._eingabe)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(zeile(self.auswahl, self.temperatur, self.wecker, ui.button(t("Timer starten"), self.start, primary=True)))
        lay.addWidget(self.tabelle)
        self.uhr = QtCore.QTimer(self, interval=1000)
        self.uhr.timeout.connect(self._tick)
        self.uhr.start()

    def start(self) -> None:
        try:
            soll = kern.lies_dauer(self.wecker.text())
        except ValueError as e:
            self.meldung.emit(str(e))
            return
        self.meldung.emit("")
        self.wecker.clear()
        self.schritte.append(Schritt(schritt_gespeichert(self.was.text().strip()) or "Schritt", self.temperatur.text().strip(), kern.jetzt(), soll=soll))
        self.auswahl.setCurrentIndex(-1)
        self.was.clear()
        self.temperatur.clear()
        self._fertig()

    def _beginne(self, s: Schritt) -> None:
        s.start = kern.jetzt()
        self._fertig()

    def _stopp(self, s: Schritt) -> None:
        s.ende = kern.jetzt()
        self._fertig()

    def _entferne(self, s: Schritt) -> None:
        if QtWidgets.QMessageBox.question(self, t("Schritt entfernen"), klartext(t("„{name}“ mit seinen Zeiten endgültig entfernen?",
                                                                                   name=schritt_anzeige(s.text)))
                                          ) == QtWidgets.QMessageBox.StandardButton.Yes:
            self.schritte[:] = [x for x in self.schritte if x is not s]
            self._fertig()

    def _fertig(self) -> None:
        self.geaendert.emit()
        QtCore.QTimer.singleShot(0, self, self.zeige)

    def zeige(self) -> None:
        tab = self.tabelle
        tab.blockSignals(True)
        tab.setRowCount(len(self.schritte))
        for c, b in ((1, 110), (2, 135), (3, 135), (4, 150), (5, 110)):  # hier, weil style.sheet leere Tabellen neu misst
            tab.setColumnWidth(c, b)
        for i, s in enumerate(self.schritte):
            for c, text in enumerate((schritt_anzeige(s.text), s.temperatur, bericht.zeitpunkt(s.start), bericht.zeitpunkt(s.ende), self._dauer(s))):
                item = QtWidgets.QTableWidgetItem(text)
                if c == 4 or c == 3 and not s.ende:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                tab.setItem(i, c, item)
            if s.start and not s.ende:
                knopf = ui.button(t("Stopp"), lambda s=s: self._stopp(s), primary=True)
            else:
                knopf = ui.button(t("Entfernen"), lambda s=s: self._entferne(s))
            if not s.start:
                feld = QtWidgets.QWidget()
                lay = zeile(ui.button(t("Starten"), lambda s=s: self._beginne(s), primary=True), knopf)
                lay.setContentsMargins(0, 0, 0, 0)
                feld.setLayout(lay)
                knopf = feld
                tab.setColumnWidth(5, 210)
            tab.setCellWidget(i, 5, knopf)
            tab.setRowHeight(i, 40)
        tab.blockSignals(False)
        tab.setFixedHeight(tab.horizontalHeader().sizeHint().height() + 40 * len(self.schritte) + 4)
        tab.setVisible(bool(self.schritte))

    @staticmethod
    def _dauer(s: Schritt) -> str:
        return t("{dauer} von {soll}", dauer=s.dauer(), soll=kern.uhr(s.soll)) if s.soll and not s.ende else s.dauer()

    def _tick(self) -> None:
        self.tabelle.blockSignals(True)
        for i, s in enumerate(self.schritte):
            if s.start and not s.ende and (item := self.tabelle.item(i, 4)):
                item.setText(self._dauer(s))
        self.tabelle.blockSignals(False)

    def _eingabe(self, item) -> None:
        s, text = self.schritte[item.row()], item.text().strip()
        if item.column() < 2:
            setattr(s, ("text", "temperatur")[item.column()], text if item.column() else schritt_gespeichert(text))
        else:
            try:
                neu = lies_zeitpunkt(text)
                start = neu if item.column() == 2 else datetime.fromisoformat(s.start)
                ende = neu if item.column() == 3 else datetime.fromisoformat(s.ende or kern.jetzt())
                if ende < start:
                    raise ValueError
            except (ValueError, OSError):
                self.meldung.emit(t("Zeit bitte als TT.MM.JJJJ HH:MM eintragen; das Ende darf nicht vor dem Start liegen."))
                QtCore.QTimer.singleShot(0, self, self.zeige)
                return
            setattr(s, ("start", "ende")[item.column() - 2], neu.isoformat(timespec="seconds"))
        self.meldung.emit("")
        self._fertig()


# ------------------------------------------------------------------ Dünnschichtchromatographie
class DCListe(QtWidgets.QWidget):
    geaendert = QtCore.Signal()
    FELDER = ("zeit", "laufmittel", "detektion", "rf", "ergebnis")

    def __init__(self) -> None:
        super().__init__()
        self.eintraege: list[kern.DC] = []
        self.fotos = lambda: []  # Fotos der offenen Reaktion, setzt das Hauptfenster
        self.tabelle = QtWidgets.QTableWidget(0, 6)
        self.tabelle.setHorizontalHeaderLabels([t("Zeitpunkt"), t("Laufmittel"), t("Detektion"), t("Rf-Werte"), t("Ergebnis"), ""])
        self.tabelle.verticalHeader().hide()
        self.tabelle.horizontalHeader().setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tabelle.itemChanged.connect(self._eingabe)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabelle.setToolTip(t("Zum Ausfüllen in die Felder doppelklicken. Fotos der Platte kommen zur Analytik."))
        lay.addWidget(self.tabelle)
        lay.addLayout(ui.row(ui.button(t("+ weitere DC"), self.neu)))

    def neu(self) -> None:
        alt = self.eintraege[-1] if self.eintraege else kern.DC()  # meist dasselbe System wie zuvor
        self.eintraege.append(kern.DC(kern.jetzt(), alt.laufmittel, alt.detektion))
        self.geaendert.emit()
        self.zeige()
        self.tabelle.editItem(self.tabelle.item(len(self.eintraege) - 1, 3 if alt.laufmittel else 1))

    def _eingabe(self, item) -> None:
        setattr(self.eintraege[item.row()], self.FELDER[item.column()], item.text().strip())
        self.geaendert.emit()

    def _entferne(self, d: kern.DC) -> None:
        if QtWidgets.QMessageBox.question(self, t("DC entfernen"), t("Diesen DC-Eintrag endgültig entfernen?")
                                          ) == QtWidgets.QMessageBox.StandardButton.Yes:
            self.eintraege[:] = [x for x in self.eintraege if x is not d]
            self.geaendert.emit()
            QtCore.QTimer.singleShot(0, self, self.zeige)

    def _platte(self, d: kern.DC) -> None:
        dialog = dcplatte.PlattenDialog(self, d, self.fotos())
        dialog.geaendert.connect(self.geaendert)
        dialog.exec()
        dialog.deleteLater()
        QtCore.QTimer.singleShot(0, self, self.zeige)  # erst nach dem Klick: die Zeile samt Knopf entsteht neu

    def zeige(self) -> None:
        tab = self.tabelle
        tab.blockSignals(True)
        tab.setRowCount(len(self.eintraege))
        for c, b in ((0, 125), (1, 135), (2, 90), (3, 150), (5, 200)):
            tab.setColumnWidth(c, b)
        for i, d in enumerate(self.eintraege):
            for c, text in enumerate((bericht.zeitpunkt(d.zeit), d.laufmittel, d.detektion, d.rf, d.ergebnis)):
                item = QtWidgets.QTableWidgetItem(text)
                item.setToolTip(text or t(("", sprache.merke("z. B. Cyclohexan/EtOAc 4:1"), sprache.merke("z. B. UV 254 nm, KMnO₄"),
                                           sprache.merke("z. B. Edukt 0,60; Produkt 0,35"), sprache.merke("z. B. Umsatz vollständig"))[c]))
                if c == 0:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                tab.setItem(i, c, item)
            knoepfe = QtWidgets.QWidget()
            lay = ui.row(ui.button(t("Platte …"), lambda d=d: self._platte(d), t("Platte zeichnen und Rf-Werte ablesen")),
                         ui.button(t("Entfernen"), lambda d=d: self._entferne(d)))
            lay.setContentsMargins(2, 0, 2, 0)
            knoepfe.setLayout(lay)
            tab.setCellWidget(i, 5, knoepfe)
            tab.setRowHeight(i, 40)
        tab.blockSignals(False)
        tab.setFixedHeight(tab.horizontalHeader().sizeHint().height() + 40 * len(self.eintraege) + 4)
        tab.setVisible(bool(self.eintraege))


# ------------------------------------------------------------------ Aufreinigung
# Feld → (Name, wenn es zur gewählten Art nicht gehört; Beispiel)
ANGABEN = dict(kieselgel=(sprache.merke("Kieselgel"), "30 g"), loesungsmittel=(sprache.merke("Lösungsmittel"), sprache.merke("Cyclohexan/EtOAc 4:1")),
               temperatur=(sprache.merke("Temperatur"), "78 °C"), druck=(sprache.merke("Druck"), "12 mbar"),
               anzahl=(sprache.merke("Wie oft"), "3"), volumen=(sprache.merke("Volumen"), sprache.merke("je 20 mL")))


class AufreinigungListe(QtWidgets.QWidget):
    geaendert = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.eintraege: list[kern.Aufreinigung] = []
        self.dc = lambda: []  # DC-Einträge der offenen Reaktion, setzt das Hauptfenster
        self.karten: list[QtWidgets.QWidget] = []
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.liste = QtWidgets.QVBoxLayout()
        self.liste.setSpacing(14)
        lay.addLayout(self.liste)
        lay.addLayout(ui.row(ui.button(t("+ weitere Aufreinigung"), self.neu)))

    def neu(self) -> None:
        self.eintraege.append(kern.Aufreinigung())
        self.geaendert.emit()
        self.zeige()
        self.karten[-1].findChild(Auswahl).setFocus()

    def _entferne(self, a: kern.Aufreinigung) -> None:
        if QtWidgets.QMessageBox.question(self, t("Aufreinigung entfernen"), klartext(t("„{name}“ mit ihren Angaben endgültig entfernen?",
                                                                                       name=t(a.art) if a.art in kern.AUFREINIGUNGEN else a.art))
                                          ) == QtWidgets.QMessageBox.StandardButton.Yes:
            self.eintraege[:] = [x for x in self.eintraege if x is not a]
            self.geaendert.emit()
            QtCore.QTimer.singleShot(0, self, self.zeige)

    def zeige(self) -> None:
        for karte in self.karten:
            karte.hide()
            karte.deleteLater()
        self.karten = [self._karte(a) for a in self.eintraege]
        for karte in self.karten:
            self.liste.addWidget(karte)

    def _karte(self, a: kern.Aufreinigung) -> QtWidgets.QWidget:
        karte = QtWidgets.QWidget()
        art = Auswahl()
        for wert in kern.AUFREINIGUNGEN:
            art.addItem(t(wert), wert)
        if a.art not in kern.AUFREINIGUNGEN:
            art.addItem(a.art, a.art)
        art.setCurrentIndex(art.findData(a.art))
        art.setAccessibleName(t("Art der Aufreinigung"))
        art.setFixedWidth(220)
        oben, felder = zeile(art), {}
        for name, (_, beispiel) in ANGABEN.items():
            titel, eingabe = QtWidgets.QLabel(), QtWidgets.QLineEdit(getattr(a, name), placeholderText=t("z. B. {beispiel}", beispiel=t(beispiel)))
            eingabe.setMinimumWidth(110)
            eingabe.setCursorPosition(0)
            titel.setBuddy(eingabe)
            eingabe.textChanged.connect(lambda text, name=name: self._eingabe(a, name, text))
            oben.addWidget(titel)
            oben.addWidget(eingabe, 3 if name == "loesungsmittel" else 1)
            felder[name] = titel, eingabe
        oben.addStretch()
        bemerkung = QtWidgets.QLineEdit(a.bemerkung)
        bemerkung.textChanged.connect(lambda text: self._eingabe(a, "bemerkung", text))
        unten, rest = QtWidgets.QLabel(), QtWidgets.QLabel(objectName="muted", wordWrap=True, textFormat=Qt.TextFormat.PlainText)

        plan = ui.button(t("Säule …"), lambda: self._saeule(a), t("Größe der Säule vorschlagen lassen und Fraktionen eintragen"))
        stand = QtWidgets.QLabel(objectName="muted", wordWrap=True)

        def passe_an() -> None:
            sichtbar = dict(kern.AUFREINIGUNGEN.get(a.art, ()))
            for name, (titel, eingabe) in felder.items():
                titel.setText(t(sichtbar.get(name, "")))
                eingabe.setAccessibleName(t(sichtbar.get(name, "")))
                titel.setVisible(name in sichtbar)
                eingabe.setVisible(name in sichtbar)
            ist_saeule = a.art == kern.SAEULE
            plan.setVisible(ist_saeule)
            text = " · ".join(filter(None, (a.saeule(), *(" ".join(filter(None, f)) for f in a.fraktionen), saeule.bilanz(a))))
            stand.setText(text)
            stand.setVisible(ist_saeule and bool(text))
            unten.setText(t("Fraktionen / Bemerkung" if ist_saeule else "Bemerkung"))
            bemerkung.setAccessibleName(unten.text())
            bemerkung.setPlaceholderText(t("z. B. Produkt in Fraktion 12–20") if ist_saeule else "")
            weg = [t("{feld} „{wert}“", feld=t(ANGABEN[name][0]), wert=getattr(a, name)) for name in felder
                   if name not in sichtbar and getattr(a, name)]
            if not ist_saeule and text:
                weg.append(t("Säule „{wert}“", wert=text))
            rest.setText(t("Bei dieser Art ausgeblendet, aber noch gespeichert: {liste}", liste=", ".join(weg)))
            rest.setVisible(bool(weg))

        def wechsle(_) -> None:
            a.art = art.currentData()
            passe_an()
            self.geaendert.emit()

        art.currentIndexChanged.connect(wechsle)
        lay = QtWidgets.QVBoxLayout(karte)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(oben)
        zwei = zeile(unten, bemerkung, plan, ui.button(t("Entfernen"), lambda: self._entferne(a)))
        lay.addLayout(zwei)
        lay.addWidget(stand)
        lay.addWidget(rest)
        passe_an()
        return karte

    def _saeule(self, a: kern.Aufreinigung) -> None:
        dialog = saeule.SaeuleDialog(self, a, self.dc())
        dialog.geaendert.connect(self.geaendert)
        dialog.exec()
        dialog.deleteLater()
        QtCore.QTimer.singleShot(0, self, self.zeige)  # erst nach dem Klick: die Karte samt Knopf entsteht neu

    def _eingabe(self, a: kern.Aufreinigung, name: str, text: str) -> None:
        setattr(a, name, text.strip())
        self.geaendert.emit()


class Freitext(QtWidgets.QPlainTextEdit):
    """Ein eingefügtes Bild geht zu den Fotos, eine Datei zur Analytik, statt als Dateiadresse im Text zu landen."""
    bild = QtCore.Signal()
    dateien = QtCore.Signal(list)

    def canInsertFromMimeData(self, daten) -> bool:
        return daten.hasImage() or daten.hasUrls() or super().canInsertFromMimeData(daten)

    def insertFromMimeData(self, daten) -> None:
        if daten.hasUrls() and all(u.isLocalFile() for u in daten.urls()):
            self.dateien.emit([Path(u.toLocalFile()) for u in daten.urls()])
        elif daten.hasImage() and not daten.hasText():
            self.bild.emit()
        else:
            super().insertFromMimeData(daten)


class Textbausteine(QtWidgets.QPushButton):
    """Knopf mit Menü: häufige Sätze an der Schreibmarke einfügen und eigene verwalten."""
    meldung = QtCore.Signal(str)

    def __init__(self, text: Freitext) -> None:
        super().__init__(t("Textbausteine"))
        self.feld = text
        self.journal: Journal | None = None
        menue = QtWidgets.QMenu(self)
        menue.setToolTipsVisible(True)
        menue.aboutToShow.connect(self._fuelle)
        self.setMenu(menue)

    def _fuelle(self) -> None:
        m, liste = self.menu(), self._liste()
        m.clear()
        titel = [b.name.replace("&", "&&") for b in liste]  # „&“ wäre sonst ein Tastenkürzel
        for name, b in zip(titel, liste):
            m.addAction(name, lambda b=b: self.einfuegen(b.text)).setToolTip(b.text)
        m.addSeparator()
        m.addAction(t("Markierten Text als Baustein speichern …"), self._neu).setEnabled(self.feld.textCursor().hasSelection())
        for wort, fn in ((t("Umbenennen"), self._benenne_um), (t("Löschen"), self._loesche)):
            unter = m.addMenu(wort)
            unter.setEnabled(bool(liste))
            for name, b in zip(titel, liste):
                unter.addAction(name, lambda b=b, fn=fn: fn(b, liste))

    def _liste(self) -> list[kern.Baustein]:
        """Solange das Journal noch keine eigenen gespeichert hat, gelten die Vorgaben in der Programmsprache."""
        if (self.journal.ordner / "bausteine.json").exists():
            return self.journal.bausteine
        return [kern.Baustein(t(b.name), t(b.text)) for b in self.journal.bausteine]

    def einfuegen(self, baustein: str) -> None:
        c = self.feld.textCursor()
        start = c.selectionStart()
        if start and not str(self.feld.document().characterAt(start - 1)).isspace():
            baustein = " " + baustein
        c.beginEditBlock()  # ein Strg+Z nimmt den ganzen Baustein zurück, nicht auch das zuvor Getippte
        c.insertText(baustein)
        c.endEditBlock()
        platz = self.feld.document().find("…", start)
        self.feld.setTextCursor(platz if not platz.isNull() and platz.selectionEnd() <= c.position() else c)
        self.feld.setFocus()

    def _name(self, titel: str, vorher: str) -> str:
        name, ok = QtWidgets.QInputDialog.getText(self, titel, t("Name"), text=vorher)
        return name.strip() if ok else ""

    def _speichere(self, liste: list[kern.Baustein]) -> None:
        try:
            self.journal.speichere_bausteine(liste)
        except OSError as err:
            self.meldung.emit(t("Der Textbaustein konnte nicht gespeichert werden: {fehler}", fehler=err))
        else:
            self.meldung.emit("")

    def _neu(self) -> None:
        text = self.feld.textCursor().selectedText().replace("\u2029", "\n").strip()  # Qt trennt Absätze mit U+2029
        if text and (name := self._name(t("Neuer Textbaustein"), " ".join(text.split())[:40])):
            self._speichere([*self._liste(), kern.Baustein(name, text)])

    def _benenne_um(self, b: kern.Baustein, liste: list[kern.Baustein] | None = None) -> None:
        if name := self._name(t("Textbaustein umbenennen"), b.name):
            self._speichere([replace(x, name=name) if x is b else x for x in liste or self._liste()])

    def _loesche(self, b: kern.Baustein, liste: list[kern.Baustein] | None = None) -> None:
        if QtWidgets.QMessageBox.question(self, t("Textbaustein löschen"), klartext(t("Den Baustein „{name}“ löschen?", name=b.name))
                                          ) == QtWidgets.QMessageBox.StandardButton.Yes:
            self._speichere([x for x in liste or self._liste() if x is not b])


# ------------------------------------------------------------------ Analytik
class Analytik(QtWidgets.QWidget):
    abgelegt = QtCore.Signal(list)
    einfuegen = QtCore.Signal()
    handy = QtCore.Signal()
    messgeraete = QtCore.Signal()
    massen = QtCore.Signal()
    vergleichen = QtCore.Signal()
    KLEIN = QtCore.QSize(170, 128)

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptDrops(True)
        self.tabelle = QtWidgets.QTableWidget(0, 3)
        self.tabelle.setHorizontalHeaderLabels([t("Datei (Klick öffnet)"), t("Bezeichnung"), ""])
        self.tabelle.verticalHeader().hide()
        self.tabelle.setAcceptDrops(False)  # Ablegen nimmt das umgebende Feld an
        self.tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        kopf.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.bilder = QtWidgets.QListWidget(objectName="bilder", viewMode=QtWidgets.QListView.ViewMode.IconMode, iconSize=self.KLEIN,
                                            gridSize=self.KLEIN + QtCore.QSize(14, 34), movement=QtWidgets.QListView.Movement.Static,
                                            resizeMode=QtWidgets.QListView.ResizeMode.Adjust, verticalScrollBarPolicy=Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.bilder.setAcceptDrops(False)
        self.handyfotos = ui.button(t("Handyfotos …"), self.handy.emit, t("Neue Fotos aus einem Cloud-Ordner übernehmen, in den dein Handy hochlädt"))
        self.messungen = ui.button(t("Messungen vom Gerät …"), self.messgeraete.emit,
                                   t("Neue Dateien aus den Ordnern übernehmen, in denen die Messgeräte ablegen"))
        knoepfe = zeile(ui.button(t("Datei hinzufügen …"), self._dateien),
                        ui.button(t("Ordner hinzufügen …"), self._ordner, t("z. B. ein Bruker-Experiment")),
                        ui.button(t("Bild einfügen"), self.einfuegen.emit, t("Kopiertes Foto oder Bildschirmfoto aus der Zwischenablage")),
                        ui.button(t("Erwartete Massen …"), self.massen.emit, t("Exakte Massen der Produkte und Vergleich mit einer HRMS-Masse")))
        self.vergleich_knopf = ui.button(t("Messungen vergleichen …"), self.vergleichen.emit,
                                         t("Mehrere Messungen derselben Art in einem Diagramm, auch aus anderen Reaktionen"))
        knoepfe.addStretch(1)
        neues = zeile(self.messungen, self.handyfotos, self.vergleich_knopf)
        neues.addStretch(1)
        lay.addLayout(neues)
        lay.addLayout(knoepfe)
        lay.addWidget(ui.muted(t("Oder Dateien hierher ziehen (sie werden ins Journal kopiert). Ein Klick zeigt NMR, IR, Raman, MS, UV/Vis, "
                                 "Fluoreszenz, Lebensdauer, CD, HPLC/GC, TGA/DSC, PXRD, CV, EPR, DLS, Kristallstrukturen, PDF und Bilder.")))
        lay.addWidget(self.tabelle)
        lay.addWidget(self.bilder)

    def resizeEvent(self, _) -> None:
        self.passe_an()

    def passe_an(self) -> None:
        """Höhe der Fotoreihe: so viele Zeilen, wie bei dieser Breite nötig sind."""
        g, n = self.bilder.gridSize(), self.bilder.count()
        self.bilder.setFixedHeight(-(-n // max(1, (self.width() - 4) // g.width())) * g.height() + 4)
        self.bilder.setVisible(bool(n))

    def _dateien(self) -> None:
        if pfade := QtWidgets.QFileDialog.getOpenFileNames(self, t("Messdaten hinzufügen"))[0]:
            self.abgelegt.emit([Path(p) for p in pfade])

    def _ordner(self) -> None:
        """Mehrere Ordner auf einmal; das kann nur der Dialog von Qt, nicht der von Windows."""
        d = QtWidgets.QFileDialog(self, t("Messordner hinzufügen – mehrere mit Strg oder Umschalt markieren"),
                                  einstellungen().value("messordner", ""))
        d.setOption(d.Option.DontUseNativeDialog)
        d.setFileMode(d.FileMode.Directory)
        d.setLabelText(d.DialogLabel.Accept, t("Hinzufügen"))
        for liste in (d.findChild(QtWidgets.QListView, "listView"), d.findChild(QtWidgets.QTreeView, "treeView")):
            liste.setSelectionMode(liste.SelectionMode.ExtendedSelection)
        if d.exec():
            einstellungen().setValue("messordner", d.directory().absolutePath())
            self.abgelegt.emit([Path(p) for p in d.selectedFiles()])
        d.deleteLater()

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        if pfade := [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]:
            e.acceptProposedAction()
            self.abgelegt.emit(pfade)


class Klicksperre(QtWidgets.QWidget):
    """Unsichtbare Scheibe über dem Fenster: fängt den zweiten Klick eines Doppelklicks ab, der sonst einen Knopf der eben
    geöffneten Seite träfe. Kein programmweiter Ereignisfilter: räumt Python darin auf, kann der Empfänger des Ereignisses
    verschwinden, und das Programm stürzt ab."""

    def __init__(self, fenster: QtWidgets.QWidget) -> None:
        super().__init__(fenster)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.hide()

    def starte(self) -> None:
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        # die Frist zählt erst, wenn die Seite gezeichnet ist
        QtCore.QTimer.singleShot(0, self, lambda: QtCore.QTimer.singleShot(
            QtWidgets.QApplication.doubleClickInterval(), self, self.hide))


# ------------------------------------------------------------------ Literatur
class Literaturliste(QtWidgets.QWidget):
    geaendert = QtCore.Signal()
    hinzu = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.eintraege: list[kern.Literatur] = []
        self.eingabe = QtWidgets.QLineEdit(placeholderText=t("+ Literatur: DOI, Link oder freie Angabe einfügen, dann Enter"))
        self.eingabe.setMaximumWidth(520)
        self.eingabe.setToolTip(t("Zu einer DOI werden Autoren, Titel und Zeitschrift bei Crossref abgefragt; gesendet wird nur die DOI."))
        self.eingabe.returnPressed.connect(self._hinzu)
        self.tabelle = QtWidgets.QTableWidget(0, 3, objectName="literatur", showGrid=False)
        self.tabelle.horizontalHeader().hide()
        self.tabelle.verticalHeader().hide()
        self.tabelle.verticalHeader().setMinimumSectionSize(20)
        self.tabelle.setToolTip(t("Doppelklick ändert den Text"))
        self.tabelle.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tabelle.itemChanged.connect(self._text)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addWidget(self.tabelle)
        lay.addWidget(self.eingabe)

    def _hinzu(self) -> None:
        if text := self.eingabe.text().strip():
            self.eingabe.clear()
            self.hinzu.emit(text)

    def _text(self, item) -> None:
        self.eintraege[item.row()].text = item.text().strip()
        self.geaendert.emit()

    def _entferne(self, z) -> None:
        self.eintraege[:] = [x for x in self.eintraege if x is not z]
        self.geaendert.emit()
        QtCore.QTimer.singleShot(0, self, self.zeige)

    def zeige(self) -> None:
        tab = self.tabelle
        tab.blockSignals(True)
        tab.setRowCount(len(self.eintraege))
        tab.setColumnWidth(1, 230)
        tab.setColumnWidth(2, 90)
        for i, z in enumerate(self.eintraege):
            item = QtWidgets.QTableWidgetItem(z.text)
            item.setToolTip(z.text)
            tab.setItem(i, 0, item)
            if z.link:
                knopf = ui.button((z.doi or z.link).replace("&", "&&"),
                                  lambda z=z: QtGui.QDesktopServices.openUrl(QtCore.QUrl(z.link)))
                knopf.setToolTip(z.link)
                knopf.setObjectName("datei")
                tab.setCellWidget(i, 1, knopf)
            else:
                tab.removeCellWidget(i, 1)
            leer = QtWidgets.QTableWidgetItem()
            leer.setFlags(Qt.ItemFlag.ItemIsEnabled)
            tab.setItem(i, 1, leer)
            weg = ui.button(t("Entfernen"), lambda z=z: self._entferne(z))
            weg.setObjectName("plus")
            tab.setCellWidget(i, 2, weg)
            tab.setRowHeight(i, 28)
        tab.blockSignals(False)
        tab.setFixedHeight(28 * len(self.eintraege) + 2)
        tab.setVisible(bool(self.eintraege))


# ------------------------------------------------------------------ Projektbaum (links)
def _natuerlich(text: str) -> list:
    """„Versuch 2“ vor „Versuch 10“."""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.findall(r"\d+|\D+", text.lower())]


class Projektbaum(QtWidgets.QTreeWidget):
    """Projekte und Unterprojekte als Ordner, darin die Reaktionen. Jede Zeile trägt Projekt-Kennung oder Experiment-Nummer."""
    verschoben = QtCore.Signal(str, str, str)  # Art, Kennung, Zielprojekt
    PROJEKT, EXPERIMENT = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1

    def __init__(self) -> None:
        super().__init__(objectName="projekte")
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.header().setStretchLastSection(False)
        self.header().setMinimumSectionSize(30)
        self.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(1, 32)
        self.setIndentation(14)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setDragDropMode(self.DragDropMode.InternalMove)

    def selectionCommand(self, index, event=None):
        """Klick ins Leere oder Strg+Klick nähme der offenen Reaktion die Markierung."""
        befehl = super().selectionCommand(index, event)
        flag = QtCore.QItemSelectionModel.SelectionFlag
        if event is not None and (not index.isValid() or befehl & flag.Deselect):
            return flag.NoUpdate
        return befehl

    def dropEvent(self, e) -> None:
        """Nur melden; das Hauptfenster ändert die Daten und baut den Baum neu auf."""
        quelle, ziel = self.currentItem(), self.itemAt(e.position().toPoint())
        e.setDropAction(Qt.DropAction.IgnoreAction)
        e.accept()
        if ziel is not None and ziel.data(0, self.EXPERIMENT):
            ziel = ziel.parent()
        if quelle is not None and ziel is not quelle:
            art = "experiment" if quelle.data(0, self.EXPERIMENT) else "projekt"
            kennung = quelle.data(0, self.EXPERIMENT) or quelle.data(0, self.PROJEKT)
            ordner = ziel.data(0, self.PROJEKT) if ziel is not None else ""
            QtCore.QTimer.singleShot(0, self, lambda: self.verschoben.emit(art, kennung, ordner))


class DuplizierDialog(QtWidgets.QDialog):
    """Fragt nach Zielordner (``projekt``) und Umfang (``alles``)."""

    def __init__(self, parent, e: Experiment, journal: Journal) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Reaktion duplizieren"))
        self.resize(460, 520)
        self.baum = QtWidgets.QTreeWidget()
        self.baum.setHeaderHidden(True)
        symbol = self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DirIcon)
        knoten = {"": QtWidgets.QTreeWidgetItem(self.baum, [t("Ohne Projekt")])}
        # nach Tiefe: der übergeordnete Ordner steht immer schon da
        for p in sorted(journal.projekte, key=lambda p: (len(journal.pfad(p.id)), _natuerlich(p.name))):
            item = QtWidgets.QTreeWidgetItem(knoten[p.eltern] if p.eltern in knoten and p.eltern else self.baum, [p.name])
            item.setIcon(0, symbol)
            item.setData(0, Qt.ItemDataRole.UserRole, p.id)
            knoten[p.id] = item
        self.baum.expandAll()
        self.baum.setCurrentItem(knoten.get(e.projekt, knoten[""]))
        self.nur_reaktion = QtWidgets.QRadioButton(t("Nur die Reaktion"), checked=True)
        self.mit_allem = QtWidgets.QRadioButton(t("Alles, mit Einwaagen und Durchführung"))
        knoepfe = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        knoepfe.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText(t("Abbrechen"))
        knoepfe.addButton(ui.button(t("Duplizieren"), self.accept, primary=True), QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        knoepfe.rejected.connect(self.reject)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel(f"<b>{html.escape(kern.anzeigename(e, e.id))}</b>", wordWrap=True))
        lay.addWidget(QtWidgets.QLabel(t("In welchen Ordner?")))
        lay.addWidget(self.baum, 1)
        lay.addWidget(QtWidgets.QLabel(t("Was übernehmen?")))
        for knopf, text in ((self.nur_reaktion, t("Edukte, Reagenzien, Produkte, Temperatur und Zeit. Die Mengen bleiben leer.")),
                            (self.mit_allem, t("Zusätzlich Mengen, Zeitschritte, Aufreinigung, Durchführung und Literatur. "
                                               "Ausbeute, Uhrzeiten und Messdaten bleiben beim alten Ansatz."))):
            lay.addWidget(knopf)
            lay.addWidget(QtWidgets.QLabel(text, objectName="muted", wordWrap=True, indent=26))
        lay.addWidget(knoepfe)

    @property
    def projekt(self) -> str:
        return self.baum.currentItem().data(0, Qt.ItemDataRole.UserRole) or ""

    @property
    def alles(self) -> bool:
        return self.mit_allem.isChecked()


# ------------------------------------------------------------------ Hauptfenster
class StandDialog(QtWidgets.QDialog):
    """Frühere Stände einer Reaktion ansehen und zurückholen."""

    def __init__(self, parent, staende: list[Path]) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Frühere Stände"))
        self.staende = staende
        self.liste = QtWidgets.QListWidget()
        self.liste.setMaximumWidth(170)
        self.liste.addItems([bericht.zeitpunkt(kern.stand_zeit(p).isoformat()) for p in staende])
        self.vorschau = QtWidgets.QTextBrowser()
        self.liste.currentRowChanged.connect(self._zeige)
        box = QtWidgets.QDialogButtonBox()
        self.knopf = box.addButton(t("Diesen Stand zurückholen"), box.ButtonRole.AcceptRole)
        box.addButton(t("Schließen"), box.ButtonRole.RejectRole)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(ui.muted(t("Während du arbeitest, wird etwa alle 30 Minuten ein Stand aufgehoben. Beim Zurückholen bleibt "
                                 "auch der jetzige Stand in dieser Liste. Messdaten sind davon nicht betroffen.")))
        lay.addLayout(zeile(self.liste, self.vorschau))
        lay.addWidget(box)
        self.resize(820, 560)
        self.liste.setCurrentRow(0)

    @property
    def stand(self) -> Path:
        return self.staende[self.liste.currentRow()]

    def _zeige(self, _) -> None:
        try:
            e = Experiment.from_dict(json.loads(self.stand.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, AttributeError) as err:
            self.vorschau.setPlainText(t("Nicht lesbar: {fehler}", fehler=err))
            self.knopf.setEnabled(False)
            return
        self.knopf.setEnabled(True)
        teile = []
        for art, *args in bericht.bloecke(e, []):
            if art in ("titel", "kopf"):
                teile.append(f"<h3>{html.escape(args[0])}</h3>")
            elif art == "text":
                teile.append("<p>" + html.escape(args[0]).replace("\n", "<br>") + "</p>")
            elif art == "tabelle":
                teile.append("<table cellpadding=3>" + "".join("<tr>" + "".join(f"<td>{html.escape(z)}</td>" for z in zl) + "</tr>"
                                                               for zl in args[0]) + "</table>")
        self.vorschau.setHtml("".join(teile))


class Hauptfenster(QtWidgets.QMainWindow):
    def __init__(self, ordner: Path) -> None:
        super().__init__()
        self.setWindowTitle("Laborjournal")
        self.resize(1440, 900)
        self.journal: Journal | None = None
        self.e: Experiment | None = None
        self.projekt = ""  # ohne offene Reaktion: angezeigtes Projekt, leer = zuletzt bearbeitete Reaktionen
        self._laedt = False
        self._ungespeichert = False
        self._molekuele_ungespeichert = False
        self._backup_laeuft = False
        self._sperre: QtCore.QLockFile | None = None
        self._gemeldet: set[tuple] = set()  # Schritte, deren Wecker schon geklingelt hat

        # links
        self.suche = QtWidgets.QLineEdit(placeholderText=t("Suchen"), clearButtonEnabled=True, toolTip=t("Suchen (Strg+F)"))
        self.suche.textChanged.connect(self._zeige_liste)
        self.struktur = ""  # SMILES der laufenden Struktursuche
        self.statusfilter = Auswahl()
        self.statusfilter.addItem(t("Status: Alle"), "")
        for s in kern.STATUS:
            self.statusfilter.addItem(t("Status: {s}", s=t(s)), s)
        self.statusfilter.currentIndexChanged.connect(self._zeige_liste)
        self.kriterien = Kriterien()  # laufende Suche nach Eigenschaften
        self.filterhinweis = QtWidgets.QWidget(objectName="filterhinweis")
        self.filterhinweis.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.filtertext = QtWidgets.QLabel(wordWrap=True)
        self.musterbild = QtWidgets.QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.struktur_aus = ui.button(t("Struktursuche beenden"), self.beende_struktursuche)
        self.filter_aus = ui.button(t("Filter aufheben"), self.hebe_filter_auf)
        kasten = QtWidgets.QVBoxLayout(self.filterhinweis)
        kasten.setContentsMargins(8, 8, 8, 8)
        for w in (self.filtertext, self.musterbild, self.struktur_aus, self.filter_aus, ui.button(t("Alle anzeigen"), self.zeige_alle)):
            kasten.addWidget(w)
        self.filterhinweis.hide()
        self.liste = Projektbaum()
        # nur die Markierung zählt: Qt setzt bei Fokus von selbst eine „aktuelle“ Zeile, ohne sie zu markieren
        self.liste.itemSelectionChanged.connect(lambda: self._gewaehlt(next(iter(self.liste.selectedItems()), None)))
        self.liste.itemExpanded.connect(lambda item: self._klappe(item, True))
        self.liste.itemCollapsed.connect(lambda item: self._klappe(item, False))
        self.liste.customContextMenuRequested.connect(self._baummenue)
        self.liste.verschoben.connect(self._verschiebe)
        self.backup_status = QtWidgets.QLabel(objectName="muted", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        links = QtWidgets.QWidget(objectName="sidebar")
        lay = QtWidgets.QVBoxLayout(links)
        lay.addWidget(QtWidgets.QLabel("Laborjournal", objectName="brand"))
        lay.addWidget(self.suche)
        lay.addLayout(zeile(ui.button(t("Struktursuche"), self.struktursuche, t("Zeichne ein Molekül und finde alle Reaktionen, in denen es vorkommt.")),
                            ui.button(t("Filter …"), self.mehr_filter, t("Nach Ausbeute, Stoff, Element, Temperatur, Datum … suchen"))))
        lay.addWidget(self.statusfilter)
        lay.addWidget(self.filterhinweis)
        lay.addWidget(ui.button(t("Zuletzt bearbeitet"), self.zeige_letzte, t("Übersicht der letzten Reaktionen")))
        lay.addWidget(ui.button(t("Neues Projekt …"), self.neues_projekt))
        lay.addWidget(self.liste, 1)
        lay.addWidget(self.backup_status)
        self.update_knopf = ui.button("", self.aktualisiere, primary=True)
        self.update_knopf.hide()
        self._update: update.Update | None = None
        lay.addWidget(self.update_knopf)

        # Mitte
        self.titel = QtWidgets.QLineEdit(objectName="titel", placeholderText=t("Name des Experiments"))
        self.kopftitel = QtWidgets.QLabel(objectName="kopftitel", textFormat=Qt.TextFormat.PlainText)
        self.status = Auswahl()
        for s in kern.STATUS:
            self.status.addItem(t(s), s)
        self.gespeichert = QtWidgets.QLabel(objectName="muted")
        menue = QtWidgets.QToolButton(objectName="menuButton", text=t("Menü"))
        menue.setPopupMode(menue.ToolButtonPopupMode.InstantPopup)
        menue.setMenu(self._menue())
        self.info = QtWidgets.QLabel(objectName="muted", textFormat=Qt.TextFormat.PlainText)
        self.hinweis = QtWidgets.QLabel(objectName="notice", wordWrap=True, visible=False, textFormat=Qt.TextFormat.PlainText)
        self.schema = Schema()
        self.tabelle = Reaktionstabelle()
        self.temperatur = QtWidgets.QLineEdit(placeholderText=t("z. B. −78 °C → RT"))
        self.zeit = QtWidgets.QLineEdit(placeholderText=t("z. B. 2 h"))
        for feld in (self.temperatur, self.zeit):
            feld.setToolTip(t("Bleibt das Feld leer, gilt, was sich aus den Zeitschritten ergibt (grau)."))
        self.warnung = QtWidgets.QLabel(objectName="muted", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.konzentration = QtWidgets.QLabel()
        self.protokoll = Protokoll()
        self.dc = DCListe()
        self.aufreinigung = AufreinigungListe()
        self.text = Freitext(placeholderText=t("Was wurde gemacht? Beobachtungen, Aufarbeitung, Reinigung …"))
        self.text.setMinimumHeight(260)
        self.analytik = Analytik()
        self.literatur = Literaturliste()
        sprung = QtWidgets.QWidget(objectName="sprung")
        spruenge = QtWidgets.QHBoxLayout(sprung)
        spruenge.setContentsMargins(12, 2, 12, 2)

        ziele: dict[str, QtWidgets.QPushButton] = {}

        def abschnitt(titel: str, kurz: str = "") -> QtWidgets.QLabel:
            """Überschrift; dazu ein Eintrag in der Sprungleiste."""
            label = QtWidgets.QLabel(t(titel), objectName="abschnitt")
            knopf = ui.button(t(kurz or titel), lambda: seite.verticalScrollBar().setValue(label.mapTo(blatt, QtCore.QPoint()).y() - 4))
            knopf.setObjectName("sprungziel")
            spruenge.addWidget(knopf)
            ziele[kurz or titel] = knopf
            return label

        def teil(*inhalt) -> QtWidgets.QWidget:
            w = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(w)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(8)
            for x in inhalt:
                lay.addWidget(x)
            return w

        seite = QtWidgets.QScrollArea(objectName="seite", widgetResizable=True)
        blatt = QtWidgets.QWidget(objectName="blatt")
        lay = QtWidgets.QVBoxLayout(blatt)
        lay.setContentsMargins(20, 8, 20, 20)
        lay.setSpacing(8)
        lay.addWidget(self.info)
        lay.addWidget(self.schema)
        lay.addLayout(ui.row(QtWidgets.QLabel(t("Temperatur")), self.temperatur, QtWidgets.QLabel(t("Zeit")), self.zeit))
        lay.addWidget(self.literatur)
        lay.addWidget(abschnitt(sprache.merke("Stoffe und Mengen"), sprache.merke("Stoffe")))
        self.tabelle.header().setToolTip(t("Feld anklicken und die Menge eintragen, z. B. 1,2 g oder 4,5 mL. "
                                           "Fett steht, was du eingetragen hast, der Rest wird berechnet."))
        lay.addWidget(self.tabelle)
        lay.addLayout(ui.row(ui.button(t("Bearbeiten …"), self.tabelle.bearbeite, t("Dichte, Gehalt oder Lösung (z. B. 2,5 M in Hexan)")),
                             ui.button(t("Skalieren …"), self.tabelle.skaliere, t("Ganzen Ansatz vergrößern oder verkleinern")),
                             ui.button(t("Entfernen"), self.tabelle.entferne), self.konzentration, self.warnung,
                             stretch_last=True))
        self.bausteine = Textbausteine(self.text)
        ueberschrift = ui.row(abschnitt(sprache.merke("Durchführung")), self.bausteine)
        ueberschrift.setAlignment(self.bausteine, Qt.AlignmentFlag.AlignBottom)
        ueberschrift.addStretch(1)
        lay.addLayout(ueberschrift)
        lay.addWidget(self.text)
        # DC, Zeitschritte und Aufreinigung erst auf Wunsch; mit Inhalt immer sichtbar
        self.plus_dc = ui.button(t("+ DC"), self.dc.neu, t("Dünnschichtchromatogramm eintragen"))
        self.plus_zeit = ui.button(t("+ Zeitschritt"), self._neuer_zeitschritt, t("Schritt mit Uhrzeit, Timer und Wecker"))
        self.plus_rein = ui.button(t("+ Aufreinigung"), self.aufreinigung.neu, t("Säule, Umkristallisation, Destillation … eintragen"))
        lay.addLayout(ui.row(self.plus_dc, self.plus_zeit, self.plus_rein))
        self.dc_teil = teil(abschnitt(sprache.merke("Dünnschichtchromatographie"), sprache.merke("DC")), self.dc)
        lay.addWidget(self.dc_teil)
        self.zeit_teil = teil(abschnitt(sprache.merke("Zeitschritte")), self.protokoll)
        lay.addWidget(self.zeit_teil)
        self.rein_teil = teil(abschnitt(sprache.merke("Aufreinigung")), self.aufreinigung)
        lay.addWidget(self.rein_teil)
        lay.addWidget(abschnitt(sprache.merke("Analytik")))
        lay.addWidget(self.analytik)
        self.auswerten = auswerten.Auswerten()
        lay.addWidget(self.auswerten)
        self._ziel_dc, self._ziel_zeit, self._ziel_rein = ziele["DC"], ziele["Zeitschritte"], ziele["Aufreinigung"]
        self._zeitschritt_offen = False
        lay.addStretch(1)
        spruenge.addStretch(1)
        seite.setWidget(blatt)
        leer = QtWidgets.QLabel(t("Noch keine Reaktion.\nLinks ein Projekt anlegen und mit „+“ Unterprojekte und Reaktionen einfügen."),
                                objectName="dropTitle", alignment=Qt.AlignmentFlag.AlignCenter)
        self.uebersicht = Uebersicht()
        self.uebersicht.itemClicked.connect(self._aus_uebersicht)
        self.uebersicht.itemActivated.connect(self._aus_uebersicht)  # Eingabetaste
        self.uebersicht.itemSelectionChanged.connect(self._markiert)
        self.uebersicht.customContextMenuRequested.connect(self._uebersichtmenue)
        self.nichts = QtWidgets.QLabel(t("Hier passt keine Reaktion zum Filter."), objectName="dropTitle",
                                       alignment=Qt.AlignmentFlag.AlignCenter)
        self.markiert_text = QtWidgets.QLabel(objectName="muted")
        self.vergleichen_knopf = ui.button(t("Vergleichen"), lambda: self.vergleiche(self._markierte()), primary=True)
        self.aufheben_knopf = ui.button(t("Markierung aufheben"), self.uebersicht.clearSelection)
        uebersicht_seite = QtWidgets.QWidget(objectName="blatt")
        lay = QtWidgets.QVBoxLayout(uebersicht_seite)
        lay.setContentsMargins(0, 0, 0, 0)
        leiste = ui.row(self.markiert_text, self.vergleichen_knopf, self.aufheben_knopf, stretch_last=False)
        leiste.setContentsMargins(20, 6, 20, 0)
        lay.addLayout(leiste)
        lay.addWidget(self.nichts, 1)
        lay.addWidget(self.uebersicht, 1)
        self.vergleich = vergleich.Vergleich()
        self.vergleich.zurueck.connect(self._zeige_uebersicht)
        self.vergleich.oeffnen.connect(self._oeffne)
        self.syntheseseite = syntheseseite.Seite(self._schemabild, Auswahl)
        self.syntheseseite.zurueck.connect(self._zeige_uebersicht)
        self.syntheseseite.oeffnen.connect(self._oeffne)
        self.reihenseite = reihe.Seite()
        self.reihenseite.zurueck.connect(self._zeige_uebersicht)
        self.reihenseite.oeffnen.connect(self._oeffne)
        self.reihenseite.word.connect(self._reihe_als_word)
        self.abgabe = abgabe.Seite()
        self.abgabe.zurueck.connect(self._zeige_uebersicht)
        self.abgabe.oeffnen.connect(self._oeffne)
        self.start = QtWidgets.QStackedWidget()
        self.start.addWidget(leer)
        self.start.addWidget(uebersicht_seite)
        self.start.addWidget(self.vergleich)
        self.start.addWidget(self.syntheseseite)
        self.start.addWidget(self.reihenseite)
        self.start.addWidget(self.abgabe)
        self.seiten = QtWidgets.QStackedWidget()
        self.seiten.addWidget(self.start)
        self.seiten.addWidget(seite)
        self.klicksperre = Klicksperre(self)
        self.messung = None  # Seite 2, entsteht beim ersten Öffnen einer Messung (Startzeit)
        kopf = QtWidgets.QWidget(objectName="header")
        lay = QtWidgets.QHBoxLayout(kopf)
        lay.addWidget(self.titel, 1)
        lay.addWidget(self.kopftitel, 1)
        duplizieren = ui.button(t("Duplizieren …"), lambda: self.dupliziere(self.e), t("Diese Reaktion als neuen Ansatz anlegen (Strg+D)"))
        self.braucht_e.append(duplizieren)
        self._nur_mit_e = (self.titel, self.status, self.gespeichert, duplizieren)
        for w in (self.gespeichert, self.status, duplizieren, menue):
            lay.addWidget(w)
        mitte = QtWidgets.QWidget(objectName="main")
        lay = QtWidgets.QVBoxLayout(mitte)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(kopf)
        lay.addWidget(sprung)
        lay.addWidget(self.hinweis)
        lay.addWidget(self.seiten, 1)
        self.seiten.currentChanged.connect(lambda i: sprung.setVisible(i == 1))
        sprung.hide()

        teiler = QtWidgets.QSplitter()
        teiler.addWidget(links)
        teiler.addWidget(mitte)
        teiler.setSizes([270, 1170])
        teiler.setStretchFactor(1, 1)
        teiler.setChildrenCollapsible(False)
        self.setCentralWidget(teiler)

        self.speicheruhr = QtCore.QTimer(self, singleShot=True, interval=800)
        self.speicheruhr.timeout.connect(self.speichere)
        for feld in (self.titel, self.temperatur, self.zeit):
            feld.textChanged.connect(self._geaendert)
        self.text.textChanged.connect(self._geaendert)
        self.status.currentIndexChanged.connect(self._geaendert)
        for teil in (self.tabelle, self.protokoll):
            teil.geaendert.connect(self._geaendert)
            teil.meldung.connect(self.melde)
        self.analytik.tabelle.itemChanged.connect(self._bezeichnung)
        self.analytik.abgelegt.connect(self.haenge_an)
        self.analytik.einfuegen.connect(self.fuege_bild_ein)
        self.analytik.handy.connect(self.zeige_handyfotos)
        self.analytik.massen.connect(self.zeige_massen)
        self.analytik.messgeraete.connect(self.zeige_messungen)
        self.analytik.vergleichen.connect(self.vergleiche_messungen)
        self.text.bild.connect(self.fuege_bild_ein)
        self.text.dateien.connect(self.haenge_an)
        self.bausteine.meldung.connect(self.melde)
        self.analytik.bilder.itemClicked.connect(lambda item: self.oeffne_datei(item.data(Qt.ItemDataRole.UserRole)))
        self.dc.geaendert.connect(self._geaendert)
        self.dc.fotos = lambda: [p for p in self.journal.dateien(self.e) if p.suffix.lower() in bericht.BILDER]
        self.aufreinigung.geaendert.connect(self._geaendert)
        self.aufreinigung.dc = lambda: self.e.dc
        self.protokoll.uhr.timeout.connect(self._klingle)
        self.literatur.geaendert.connect(self._geaendert)
        self.auswerten.geaendert.connect(self._geaendert)
        self.literatur.hinzu.connect(self._neue_literatur)
        self.fetch = fetch_text
        self._gefragt: set[str] = set()  # Namensfragen, die laufen oder ohne Ergebnis blieben
        self._nachschlagen = threading.Lock()  # Stoffdaten nacheinander, sonst weist PubChem sie ab
        self._pubchem_pause = 0.0
        self.tabelle.neu.connect(self._neuer_stoff)
        self.tabelle.stoff_geaendert.connect(self._merke_stoff)
        self._fotosuche = self._fotosuche_nochmal = False
        self.fotouhr = QtCore.QTimer(self, interval=60_000)
        self.fotouhr.timeout.connect(self._suche_fotos)
        self._geraetesuche = self._geraetesuche_nochmal = False
        self.fotouhr.timeout.connect(lambda: self._geraetesuche or self._suche_geraete())  # langsames Netzlaufwerk: nicht pausenlos suchen
        self.fotouhr.start()
        self.backupuhr = QtCore.QTimer(self, interval=3_600_000)
        self.backupuhr.timeout.connect(self.backup_wenn_faellig)
        self.backupuhr.start()
        self.oeffne_journal(ordner)

    def _menue(self) -> QtWidgets.QMenu:
        m = QtWidgets.QMenu(self)

        def kuerzel(text: str, taste: str, tun) -> QtGui.QAction:
            a = m.addAction(text, tun)
            a.setShortcut(QtGui.QKeySequence(taste))
            self.addAction(a)  # nur im Menü gälte das Kürzel nicht
            return a

        kuerzel(t("Neue Reaktion"), "Ctrl+N", self._neue_hier)
        kuerzel(t("Suchen"), "Ctrl+F", self._zur_suche)
        duplizieren = kuerzel(t("Duplizieren …"), "Ctrl+D", lambda: (self.setFocus(), self.dupliziere(self.e)))
        kuerzel(t("Zurück"), "Alt+Left", self.zurueck)
        m.addSeparator()
        self.braucht_e = [duplizieren, m.addAction(t("Ansatz planen …"), lambda: self.plane_ansatz(self.e)),
                          m.addAction(t("Versuchsreihe anlegen …"), lambda: self.neue_reihe(self.e)), kuerzel(t("Ansatzzettel drucken …"), "Ctrl+P", self.drucke_zettel),
                          m.addAction(t("Bericht als Word …"), lambda: self.exportiere("docx")),
                          m.addAction(t("Bericht als PDF …"), lambda: self.exportiere("pdf")),
                          m.addAction(t("Bericht als Markdown …"), lambda: self.exportiere("md")),
                          m.addAction(t("Experimentalteil als Word …"), lambda: self.exportiere("docx", experimentalteil=True)),
                          m.addAction(t("Frühere Stände …"), self.zeige_staende)]
        m.addSeparator()
        m.addAction(t("Backup jetzt erstellen"), self.backup)
        m.addAction(t("Backup-Ordner (Cloud) wählen …"), self.waehle_backup)
        m.addAction(t("Backup wiederherstellen …"), self.stelle_her)
        m.addSeparator()
        m.addAction(t("Journal-Ordner öffnen …"), self.waehle_journal)
        m.addAction(t("Nach Updates suchen (Version {version})", version=__version__), lambda: self.suche_update(True))
        m.addSeparator()
        m.addAction(t("Papierkorb …"), self.zeige_papierkorb)
        self.braucht_e.append(m.addAction(t("Reaktion löschen …"), self.loesche))
        self._sprachmenue(m)
        return m

    def _sprachmenue(self, m: QtWidgets.QMenu) -> None:
        """Titel und Einträge stehen immer in ihrer eigenen Sprache, damit man sie in jeder findet."""
        sm = m.addMenu("Sprache / Language")
        jetzt = "de" if sprache.deutsch() else "en"
        for schluessel, texte in (("sprache", ("Programm: Deutsch", "Program: English")),  # de
                                  ("berichtsprache", ("Berichte: Deutsch", "Reports: English"))):  # de
            gruppe = QtGui.QActionGroup(sm)
            gewaehlt = einstellungen().value(schluessel, "") or jetzt  # Berichte ohne eigene Wahl: wie das Programm
            for code, text in zip(sprache.SPRACHEN, texte):
                a = sm.addAction(text)
                a.setCheckable(True)
                a.setChecked(code == gewaehlt)
                gruppe.addAction(a)
                a.triggered.connect(lambda _=False, k=schluessel, c=code: self._setze_sprache(k, c))
            sm.addSeparator()

    def _setze_sprache(self, schluessel: str, code: str) -> None:
        einstellungen().setValue(schluessel, code)
        if schluessel == "sprache" and (code == "de") != sprache.deutsch():
            QtWidgets.QMessageBox.information(self, "Sprache / Language",
                                              "Die Sprache gilt nach einem Neustart des Programms.\n\n"  # de
                                              "The language takes effect after restarting the program.")

    def _in_berichtssprache(self, tun):
        """``tun()`` mit der Sprache für Berichte; Peakwerks Spektrenbilder ziehen mit."""
        code = einstellungen().value("berichtsprache", "") or ("de" if sprache.deutsch() else "en")
        vorher = sprache.i18n.LANG
        with sprache.fuer_bericht(code):
            sprache.i18n.set_language(code)
            try:
                return tun()
            finally:
                sprache.i18n.set_language(vorher)

    @staticmethod
    def _datum(d: datetime, uhrzeit: bool = True) -> str:
        # Monatsnamen selbst: Qt stellt die Locale des Rechners ein
        tag = f"{d:%d.%m.%Y}" if sprache.deutsch() else f"{d.day} {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[d.month - 1]} {d.year}"
        return tag + (("" if sprache.deutsch() else ",") + f" {d:%H:%M}" if uhrzeit else "")

    def melde(self, text: str) -> None:
        self.hinweis.setText(text)
        self.hinweis.setVisible(bool(text))

    # -------------------------------------------------------------- Journal
    def oeffne_journal(self, ordner: Path) -> bool:
        ordner = Path(ordner)
        if self.journal and ordner.resolve() == self.journal.ordner.resolve():
            return True
        if not self.speichere():
            return False
        ordner.mkdir(parents=True, exist_ok=True)
        sperre = QtCore.QLockFile(str(ordner / "journal.lock"))
        sperre.setStaleLockTime(0)
        if not sperre.tryLock(100):
            raise OSError(t("Das Journal „{ordner}“ ist schon in einem anderen Fenster geöffnet.", ordner=ordner))
        self.journal = Journal(ordner)
        if self._sperre:
            self._sperre.unlock()
        self._sperre = sperre
        einstellungen().setValue("journal", str(ordner))
        self.e, self.projekt = None, ""
        self._filter_aus()
        self._zeige_liste()
        self._zeige()
        self.melde(t("Nicht lesbar, bitte aus einem Backup zurückholen:\n{liste}", liste="\n".join(self.journal.fehler))
                   if self.journal.fehler else "")
        self._zeige_backup()
        return True

    def waehle_journal(self) -> None:
        if ordner := QtWidgets.QFileDialog.getExistingDirectory(self, t("Journal-Ordner"), str(self.journal.ordner)):
            self.oeffne_journal(Path(ordner))

    # -------------------------------------------------------------- Suchen und Filtern
    def _gefiltert(self) -> bool:
        return bool(self.suche.text().strip() or self.statusfilter.currentData() or self.struktur or self.kriterien != Kriterien())

    def _treffer(self, kriterien: Kriterien | None = None) -> dict[str, tuple[bool, str]]:
        """Nummern der Reaktionen, die zu Text, Status, Eigenschaften und Struktur passen; dazu ``(genaues Molekül, Angabe zur Struktur)``."""
        j, begriff, status = self.journal, self.suche.text().strip().lower(), self.statusfilter.currentData()
        eigenschaften = pruefung(self.kriterien if kriterien is None else kriterien)
        treffer = {}

        def traegt(e: Experiment) -> bool:  # Stoffnummer nur genau: „3a“ soll nicht auch „13a“ finden
            nr = nummern.von(j, e)
            return any(nummern.nummer(nr, r).lower() == begriff for r in e.rows)

        for e in j.experimente.values():
            if status and e.status != status or begriff and not traegt(e) and begriff not in " ".join(
                    (e.id, kern.anzeigename(e, ""), e.text, *(x for r in e.rows for x in (r.name, r.cas, r.formula, r.herkunft)),
                     *e.analysen.values(), *(x for z in e.literatur for x in (z.text, z.link)),
                     *(p.name for p in j.pfad(e.projekt)),
                     *(() if sprache.deutsch() else (t(e.status), *(sprache.stoffname(r.name) for r in e.rows))))).lower() or not eigenschaften(e):
                continue
            if fund := suche.finde(self.struktur, e) if self.struktur else (False, ""):
                treffer[e.id] = fund
        return treffer

    def _filter_aus(self) -> None:
        """Alles zurücksetzen, ohne die Liste neu aufzubauen."""
        self.struktur, self.kriterien = "", Kriterien()
        for w in (self.suche, self.statusfilter):
            w.blockSignals(True)
        self.suche.clear()
        self.statusfilter.setCurrentIndex(0)
        for w in (self.suche, self.statusfilter):
            w.blockSignals(False)

    def zeige_alle(self) -> None:
        self._filter_aus()
        self._zeige_liste()

    def struktursuche(self) -> None:
        if (m := zeichne(self, self.struktur, suchen=True)) is None:
            return
        self.struktur = m.smiles
        self._zeige_ergebnis()

    def _zeige_ergebnis(self) -> None:
        if self.e:
            self._zu_projekt("")  # Ergebnis steht in der Übersicht über alle Projekte
        self.projekt = ""
        self._zeige_liste()

    def mehr_filter(self) -> None:
        self.setFocus()  # offene Zelle übernehmen, damit sie mitgezählt wird
        dazu = self._filterworte(Kriterien())
        d = FilterDialog(self, self.kriterien, lambda k: len(self._treffer(k)), ", ".join(dazu))
        if not d.exec():
            return
        self.kriterien = d.kriterien
        if self.kriterien == Kriterien():
            self._zeige_liste()
        else:
            self._zeige_ergebnis()

    def hebe_filter_auf(self) -> None:
        self.kriterien = Kriterien()
        self._zeige_liste()

    def beende_struktursuche(self) -> None:
        self.struktur = ""
        self._zeige_liste()

    def _filterworte(self, kriterien: Kriterien) -> list[str]:
        """Wonach gefiltert ist, in Worten."""
        status = self.statusfilter.currentData()
        return [*([t("Struktursuche läuft")] if self.struktur else []), *([t("Status „{status}“", status=t(status))] if status else []),
                *([t("Text „{begriff}“", begriff=self.suche.text().strip())] if self.suche.text().strip() else []), *worte(kriterien)]

    def _zeige_filterhinweis(self, anzahl: int) -> None:
        was = self._filterworte(self.kriterien)
        self.filterhinweis.setVisible(bool(was))
        self.filtertext.setText(f"<b>{t('Gefiltert:')}</b> {html.escape(', '.join(was))}<br>"
                                + t("{anzahl} von {gesamt} Reaktionen passen", anzahl=anzahl, gesamt=len(self.journal.experimente)))
        for w in (self.musterbild, self.struktur_aus):
            w.setVisible(bool(self.struktur))
        self.filter_aus.setVisible(self.kriterien != Kriterien())
        if self.struktur:
            self.musterbild.setPixmap(strukturbild(self.struktur, 200, 90))

    # -------------------------------------------------------------- Liste
    def _zeige_liste(self) -> None:
        j, gefiltert = self.journal, self._gefiltert()
        zu = set(einstellungen().value("zugeklappt", "").split())
        passend = self._treffer()
        self._zeige_filterhinweis(len(passend))
        # die offene Reaktion bleibt immer in der Liste: was rechts steht, ist links markiert
        treffer = [e for e in j.experimente.values() if e.id in passend or e is self.e]
        sichtbar = ({p.id for e in treffer for p in j.pfad(e.projekt)} | {p.id for p in j.pfad(self.projekt)}
                    if gefiltert else {p.id for p in j.projekte})
        baum = self.liste
        baum.blockSignals(True)
        baum.clear()
        knoten = {}

        def ordner(p: kern.Projekt):
            if p.id not in knoten:
                weg = j.pfad(p.eltern)
                item = QtWidgets.QTreeWidgetItem(ordner(weg[-1]) if weg and p not in weg else baum, [p.name])
                item.setData(0, baum.PROJEKT, p.id)
                item.setIcon(0, self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DirIcon))
                schrift = item.font(0)
                schrift.setBold(True)
                item.setFont(0, schrift)
                plus = QtWidgets.QToolButton(text="+", toolTip=t("Reaktion oder Unterprojekt hinzufügen"),
                                             accessibleName=t("In {name} hinzufügen", name=p.name))
                plus.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Fokus darauf gälte als Klick aufs Projekt; Tastatur: Menü der Zeile
                plus.clicked.connect(lambda: self._neu_menue(p).exec(plus.mapToGlobal(plus.rect().bottomLeft())))
                baum.setItemWidget(item, 1, plus)
                knoten[p.id] = item
            return knoten[p.id]

        for p in sorted(j.projekte, key=lambda p: _natuerlich(p.name)):
            if p.id in sichtbar:
                ordner(p)
        for e in sorted(treffer, key=lambda e: (len(e.id), e.id)):
            item = QtWidgets.QTreeWidgetItem(knoten.get(e.projekt, baum))
            item.setData(0, baum.EXPERIMENT, e.id)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled | Qt.ItemFlag.ItemIsDragEnabled)
            self._beschrifte(item, e)
            if e is self.e:
                baum.setCurrentItem(item)
        for kennung, item in knoten.items():
            item.setExpanded(gefiltert or kennung not in zu)
        if self.e is None and self.projekt in knoten:
            baum.setCurrentItem(knoten[self.projekt])
        baum.blockSignals(False)
        if self.e is None:
            self._zeige_uebersicht(passend)

    def _zeige_uebersicht(self, passend: dict | None = None) -> None:
        j, gefiltert = self.journal, self._gefiltert()
        weg = j.pfad(self.projekt)
        self.kopftitel.setText(" / ".join(p.name for p in weg) or (t("Suchergebnis") if gefiltert else t("Zuletzt bearbeitet")))
        passend = self._treffer() if passend is None else passend
        zeiten = {e.id: j.geaendert(e) for e in j.experimente.values()}
        treffer = sorted((e for e in j.experimente.values() if e.id in passend and (not weg or weg[-1] in j.pfad(e.projekt))),
                         key=lambda e: (passend[e.id][0], zeiten[e.id]), reverse=True)  # genaue Treffer zuerst
        eintraege = []
        for e in treffer if weg or gefiltert else treffer[:15]:
            ort = " / ".join(p.name for p in j.pfad(e.projekt))
            teile = (kern.anzeigename(e), " · ".join(filter(None, (e.id, t(e.status), suche.ausbeuten(e)))),
                     " · ".join(filter(None, (ort, t("geändert {zeit}", zeit=self._datum(zeiten[e.id]))))), passend[e.id][1])
            eintraege.append((e, "\n".join(filter(None, teile)), nummern.von(j, e)))
        self.uebersicht.zeige(eintraege)
        self.uebersicht.setVisible(bool(treffer))
        self.nichts.setVisible(not treffer)
        self._markiert()
        self.start.setCurrentIndex(int(bool(treffer) or gefiltert))

    # -------------------------------------------------------------- Vergleichen
    def _markierte(self) -> list[Experiment]:
        u = self.uebersicht
        return [self.journal.experimente[u.item(i).data(Qt.ItemDataRole.UserRole)] for i in range(u.count()) if u.item(i).isSelected()]

    def _markiert(self) -> None:
        n = len(self.uebersicht.selectedItems())
        self.markiert_text.setText((t("1 markiert – mit Strg+Klick eine weitere wählen") if n == 1 else t("{n} markiert", n=n)) if n
                                   else t("Strg+Klick markiert mehrere Reaktionen zum Vergleichen."))
        self.markiert_text.setVisible(self.uebersicht.count() > 1)
        self.vergleichen_knopf.setVisible(n > 1)
        self.aufheben_knopf.setVisible(n > 0)

    def _schliesse_und(self, projekt: str, dann) -> None:
        """Reaktion schließen (auf den Leseseiten lässt sich nichts ändern), danach die Seite zeigen."""
        self._zu_projekt(projekt)
        if self.e is None:
            self.liste.blockSignals(True)  # bliebe die Reaktion markiert, ließe sie sich nicht wieder anklicken
            self.liste.setCurrentItem(None)
            self.liste.blockSignals(False)
            # nach einem eventuell vorgemerkten Neuaufbau der Liste, der sonst zur Übersicht zurückspränge
            QtCore.QTimer.singleShot(0, self, dann)

    def vergleiche(self, experimente: list[Experiment]) -> None:
        self._schliesse_und(self.projekt, lambda: self._zeige_vergleich(experimente))

    def _zeige_vergleich(self, experimente: list[Experiment]) -> None:
        self.vergleich.zeige(experimente, [self._schemabild(e, vergleich.BILD) for e in experimente])
        self.kopftitel.setText(t("Vergleich von {n} Ansätzen", n=len(experimente)))
        self.start.setCurrentWidget(self.vergleich)
        self.klicksperre.starte()

    def vergleiche_aehnliche(self, e: Experiment) -> None:
        andere = suche.aehnliche(e, self.journal.experimente.values())
        if not andere:
            self.melde(t("Keine andere Reaktion mit gleichem Produkt gefunden.") if any(s.role == kern.PRODUKT and s.smiles for s in e.rows)
                       else t("Zum Vergleich braucht die Reaktion ein Produkt mit Struktur."))
            return
        self.vergleiche([e, *sorted(andere, key=self.journal.geaendert, reverse=True)])

    # -------------------------------------------------------------- Syntheseweg
    def zeige_syntheseweg(self, projekt: str, reaktion: Experiment | None = None) -> None:
        """Zur Reaktion der Weg bis zu ihrem Produkt, zum Projekt der bis zum Endprodukt."""
        self._schliesse_und(projekt, lambda: self._zeige_weg(projekt, reaktion))

    def _zeige_weg(self, projekt: str, reaktion: Experiment | None) -> None:
        netz = syntheseweg.Netz(syntheseweg.baum(self.journal, projekt))
        if weg := self.journal.pfad(projekt):
            netz.namen = {k: n + (f" ({nr})" if (nr := weg[0].nummern.get(k)) else "") for k, n in netz.namen.items()}
        if reaktion:
            ziele = list(syntheseweg.stoffe(reaktion, kern.PRODUKT))
        else:
            ids = {p.id for p in self.journal.projekte if any(q.id == projekt for q in self.journal.pfad(p.id))}
            ziele = netz.ziele([e for e in self.journal.experimente.values() if e.projekt in ids])
        if not ziele:
            self.melde(t("Für den Syntheseweg braucht es ein Produkt mit Struktur."))
            return
        self.syntheseseite.zeige(netz, ziele)
        self.kopftitel.setText(" / ".join([t("Syntheseweg"), *(p.name for p in self.journal.pfad(projekt))]))
        self.start.setCurrentWidget(self.syntheseseite)
        self.klicksperre.starte()

    # -------------------------------------------------------------- Versuchsreihe
    def neue_reihe(self, e: Experiment) -> None:
        def waehle(rolle: str) -> Stoff | None:
            d = NeuDialog(dialog, rolle, self.journal.loesungsmittel() if rolle == kern.LOESUNGSMITTEL else self.journal.molekuele)
            titel = f"{rolle} wählen"  # de: je Rolle ein Eintrag im Wörterbuch
            d.setWindowTitle(t(titel))
            if not d.exec():
                return None
            self._merke_stoff(d.stoff)
            return d.stoff

        if not self.speichere():
            return
        dialog = reihe.ReiheDialog(self, e, waehle)
        if not dialog.exec() or not self.speichere():
            return
        p = kern.Projekt(dialog.name.text().strip() or t("Versuchsreihe"), e.projekt)
        try:
            self.journal.projekte.append(p)
            self.journal.speichere_projekte()
            for x in dialog.ergebnis():
                self.journal.dupliziere(x, p.id, True)
        except OSError as err:
            melde(self, t("Die Versuchsreihe wurde nicht vollständig angelegt:\n{err}", err=err))
        self._zeige_neu(p.id)
        self.zeige_ergebnisse(p)

    def zeige_ergebnisse(self, p: kern.Projekt) -> None:
        self._zeige_reihe(p.id, p.name, [e for _, e in bericht.reihenfolge(self.journal, p, _natuerlich)])

    def _zeige_reihe(self, projekt: str, titel: str, experimente: list[Experiment]) -> None:
        if not experimente:
            self.melde(t("In diesem Projekt gibt es noch keine Reaktion."))
            return
        self._schliesse_und(projekt, lambda: self._reihe_da(titel, experimente))

    def _reihe_da(self, titel: str, experimente: list[Experiment]) -> None:
        self.reihenseite.zeige(titel, experimente, nummern.von_allen(self.journal, experimente))
        self.kopftitel.setText(t("Ergebnisse: {titel}", titel=titel))
        self.start.setCurrentWidget(self.reihenseite)
        self.klicksperre.starte()

    def _reihe_als_word(self) -> None:
        s, auswahl = self.reihenseite, t("Auswahl")
        # „Auswahl“ kommt aus dem Programm und gehört in die Berichtssprache, ein Projektname bleibt
        titel, name = self._in_berichtssprache(lambda: (x := t("Auswahl") if s.titel == auswahl else s.titel, t("{titel} Ergebnisse", titel=x)))
        if (ziel := self._zieldatei(name, "docx")) is None:
            return
        try:
            self._in_berichtssprache(lambda: bericht.schreibe(bericht.ergebnistabelle(titel, s.experimente, s.nummern), ziel))
        except OSError as err:
            melde(self, t("Die Tabelle wurde nicht gespeichert (ist die Datei noch geöffnet?):\n{err}", err=err))
            return
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(ziel)))

    # -------------------------------------------------------------- Fertig zum Abgeben?
    def zeige_abgabe(self, p: kern.Projekt) -> None:
        self._schliesse_und(p.id, lambda: self._zeige_abgabe(p))

    def _zeige_abgabe(self, p: kern.Projekt) -> None:
        self.abgabe.lade(self.journal, bericht.reihenfolge(self.journal, p, _natuerlich))
        self.kopftitel.setText(" / ".join([t("Fertig zum Abgeben?"), *(q.name for q in self.journal.pfad(p.id))]))
        self.start.setCurrentWidget(self.abgabe)
        self.abgabe.tabelle.setFocus()  # sonst bliebe die Eingabe im Suchfeld, und Esc täte nichts
        self.klicksperre.starte()

    def _uebersichtmenue(self, punkt) -> None:
        item = self.uebersicht.itemAt(punkt)
        if item is None:
            return
        e, markierte = self.journal.experimente[item.data(Qt.ItemDataRole.UserRole)], self._markierte()
        m = QtWidgets.QMenu(self)
        if len(markierte) > 1:
            m.addAction(t("{n} markierte vergleichen", n=len(markierte)), lambda: self.vergleiche(markierte))
            m.addAction(t("{n} markierte als Ergebnistabelle", n=len(markierte)),
                        lambda: self._zeige_reihe(self.projekt, t("Auswahl"), sorted(markierte, key=lambda x: (len(x.id), x.id))))
        m.addAction(t("Mit ähnlichen Ansätzen vergleichen"), lambda: self.vergleiche_aehnliche(e))
        m.exec(self.uebersicht.viewport().mapToGlobal(punkt))

    def zeige_letzte(self) -> None:
        self._zu_projekt("")

    def _zu_projekt(self, kennung: str) -> None:
        """Reaktion schließen und die Übersicht zeigen; was offen war, lässt sich danach nicht mehr versehentlich ändern."""
        if not self.speichere():  # Meldung steht schon da; bei der Reaktion bleiben, sonst ginge sie verloren
            QtCore.QTimer.singleShot(0, self, self._zeige_liste)
            return
        war, self.e, self.projekt = self.e, None, kennung
        if war and war.id not in self._treffer():  # stand nur als offene Reaktion in der gefilterten Liste
            QtCore.QTimer.singleShot(0, self, self._zeige_liste)
        self.melde("")
        self._zeige()
        self._zeige_uebersicht()
        if not kennung:
            self.liste.setCurrentItem(None)

    def _aus_uebersicht(self, item) -> None:
        mod = Qt.KeyboardModifier
        if QtWidgets.QApplication.keyboardModifiers() & (mod.ControlModifier | mod.ShiftModifier):
            return  # nur markieren
        self._oeffne(item.data(Qt.ItemDataRole.UserRole))

    def _oeffne(self, kennung: str) -> None:
        e = self.journal.experimente[kennung]
        if self._eintrag(e) is None:  # von Suche oder Filter ausgeblendet
            self.zeige_alle()
        self.liste.setCurrentItem(self._eintrag(e))
        if self.e is e:
            self.klicksperre.starte()  # ein Doppelklick träfe sonst die eben geöffnete Reaktion

    @staticmethod
    def _beschrifte(item, e: Experiment) -> None:
        item.setText(0, f"{kern.anzeigename(e)}\n{e.id} · {t(e.status)}")
        item.setToolTip(0, f"{kern.anzeigename(e, '')}\n{Hauptfenster._datum(datetime.fromisoformat(e.angelegt), False)}".strip())

    def _eintrag(self, e: Experiment):
        it = QtWidgets.QTreeWidgetItemIterator(self.liste)
        while item := it.value():
            if item.data(0, self.liste.EXPERIMENT) == e.id:
                return item
            it += 1
        return None

    def _klappe(self, item, offen: bool) -> None:
        if self._gefiltert():  # Suche und Filter klappen nur vorübergehend auf
            return
        zu = set(einstellungen().value("zugeklappt", "").split())
        (zu.discard if offen else zu.add)(item.data(0, self.liste.PROJEKT))
        einstellungen().setValue("zugeklappt", " ".join(sorted(zu)))

    def _gewaehlt(self, item) -> None:
        kennung = item.data(0, self.liste.EXPERIMENT) if item is not None else None
        if item is not None and not kennung:
            self._zu_projekt(item.data(0, self.liste.PROJEKT))
            return
        if not kennung or (ziel := self.journal.experimente[kennung]) is self.e:
            return
        if not self.speichere():  # Meldung steht schon da; beim alten Experiment bleiben, sonst ginge es verloren
            QtCore.QTimer.singleShot(0, self, self._zeige_liste)
            return
        self.e = ziel
        self.melde("")
        self._zeige()

    def neue_reaktion(self, projekt: str = "") -> None:
        if not self.speichere():
            return
        self.e = self.journal.neu(projekt=projekt)
        self._zeige_neu(projekt)
        self.melde("")
        self._zeige()
        self.titel.setFocus()

    # -------------------------------------------------------------- Tastenkürzel
    def _neue_hier(self) -> None:
        self.setFocus()  # offene Zelle übernehmen
        projekt = self.e.projekt if self.e else self.projekt
        self.neue_reaktion(projekt if self.journal.pfad(projekt) else "")  # das Projekt kann inzwischen gelöscht sein

    def _zur_suche(self) -> None:
        self.suche.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.suche.selectAll()

    def zurueck(self) -> None:
        """Alt+Links (und Esc): Messung → Reaktion → Übersicht; Vergleich, Syntheseweg, Abgabe → Übersicht."""
        self.setFocus()
        if self.seiten.currentWidget() is self.messung:
            self._zur_reaktion()
        elif self.e:
            it = QtWidgets.QTreeWidgetItemIterator(self.liste)
            while (item := it.value()) and not (self.projekt and item.data(0, self.liste.PROJEKT) == self.projekt):
                it += 1
            if item:
                self.liste.setCurrentItem(item)
            else:
                self.zeige_letzte()
        elif self.start.currentWidget() in (self.vergleich, self.syntheseseite, self.reihenseite, self.abgabe):
            self._zeige_uebersicht()

    def keyPressEvent(self, ev) -> None:
        # Esc nicht beim Tippen und nicht im Spektrum: dort heißt es „zurück zum Zoom“
        w = QtWidgets
        tippt = isinstance(w.QApplication.focusWidget(), (w.QLineEdit, w.QPlainTextEdit, w.QTextEdit, w.QAbstractSpinBox, w.QComboBox))
        spektrum = self.seiten.currentWidget() is self.messung and self.messung.datei
        if ev.key() == Qt.Key.Key_Escape and not tippt and not spektrum:
            self.zurueck()
        else:
            super().keyPressEvent(ev)

    # -------------------------------------------------------------- Papierkorb
    def zeige_papierkorb(self) -> None:
        if not self.speichere():
            return
        d = papierkorb.PapierkorbDialog(self, self.journal, schemabild)
        if not d.exec():
            return
        if self.messung:
            self.messung.schliesse()  # sonst speicherte sie über die zurückgeholte Auswertung
            self.seiten.setCurrentIndex(1)
        try:
            e, hinweis = papierkorb.hole_zurueck(self.journal, d.eintrag)
        except OSError as err:
            self.melde(t("Nicht zurückgeholt:\n{err}", err=err))
            return
        self.e = e
        self._zeige_neu(e.projekt)
        self._zeige()
        self.melde(hinweis)

    def dupliziere(self, e: Experiment) -> None:
        d = DuplizierDialog(self, e, self.journal)
        if not d.exec() or not self.speichere():
            return
        self.e = self.journal.dupliziere(e, d.projekt, d.alles)
        self._zeige_neu(d.projekt)
        self.melde("")
        self._zeige()
        self.titel.setFocus()

    def plane_ansatz(self, e: Experiment) -> None:
        """Einwaagen aus gewünschter Menge Produkt und Ausbeute zurückrechnen; je Stufe entsteht eine neue geplante Reaktion."""
        if all(r.role != kern.PRODUKT for r in e.rows):
            self.melde(t("Zum Planen braucht die Reaktion ein Produkt."))
            return
        d = planen.Dialog(self, e, self.journal)
        if not d.exec() or not self.speichere():
            return
        neue = planen.lege_an(self.journal, d.stufen, e.projekt)
        self._zeige_neu(e.projekt)
        if len(neue) == 1:
            self.e = neue[0]
            self.melde("")
            self._zeige()
            self.titel.setFocus()
        elif neue:
            self._schliesse_und(e.projekt, lambda: None)

    def _zeige_neu(self, projekt: str) -> None:
        """Baum neu aufbauen und die Ordner bis ``projekt`` aufklappen, damit der neue Eintrag zu sehen ist."""
        zu = set(einstellungen().value("zugeklappt", "").split()) - {p.id for p in self.journal.pfad(projekt)}
        einstellungen().setValue("zugeklappt", " ".join(sorted(zu)))
        self._filter_aus()  # sonst verschwände der neue Eintrag, sobald man etwas anderes anklickt
        self._zeige_liste()

    # -------------------------------------------------------------- Projekte
    def _projektname(self, titel: str, vorher: str = "") -> str:
        name, ok = QtWidgets.QInputDialog.getText(self, titel, t("Name"), text=vorher)
        return name.strip() if ok else ""

    def neues_projekt(self, eltern: str = "") -> None:
        if name := self._projektname(t("Neues Unterprojekt") if eltern else t("Neues Projekt")):
            self.journal.projekte.append(kern.Projekt(name, eltern))
            self.journal.speichere_projekte()
            self._zeige_neu(eltern)

    def _benenne_um(self, p: kern.Projekt) -> None:
        if name := self._projektname(t("Projekt umbenennen"), p.name):
            p.name = name
            self.journal.speichere_projekte()
            self._zeige_liste()
            if self.e:
                self._zeige_info()

    def _loesche_projekt(self, p: kern.Projekt) -> None:
        if not self.journal.ist_leer(p):
            self.melde(t("„{name}“ ist nicht leer. Zuerst die Unterprojekte und Reaktionen verschieben oder löschen.", name=p.name))
            return
        self.journal.projekte.remove(p)
        self.journal.speichere_projekte()
        self._zeige_liste()

    def _verschiebe(self, art: str, kennung: str, ziel: str) -> None:
        if art == "projekt":
            p = next(p for p in self.journal.projekte if p.id == kennung)
            anders = nummern.verschiebe(self.journal, p, ziel)
            if anders is None:
                self.melde(t("Ein Projekt lässt sich nicht in sich selbst verschieben."))
            elif anders:
                self.melde(t("Stoffnummern bitte prüfen: Das Zielprojekt ist schon anders nummeriert. "
                             "Stoffe mit anderer Nummer als bisher: {anders}", anders=anders))
        else:
            e = self.journal.experimente[kennung]
            e.projekt = ziel
            self.journal.speichere(e)
        self._zeige_liste()
        if self.e:
            self._zeige_info()
            self._zeige_schema()  # im anderen Projekt gelten andere Stoffnummern

    def _neu_menue(self, p: kern.Projekt) -> QtWidgets.QMenu:
        m = QtWidgets.QMenu(self)
        m.addAction(t("Reaktion"), lambda: self.neue_reaktion(p.id))
        m.addAction(t("Unterprojekt …"), lambda: self.neues_projekt(p.id))
        return m

    def _baummenue(self, punkt) -> None:
        item = self.liste.itemAt(punkt)
        if item and (nummer := item.data(0, self.liste.EXPERIMENT)):
            m = QtWidgets.QMenu(self)
            m.addAction(t("Duplizieren …"), lambda: self.dupliziere(self.journal.experimente[nummer]))
            m.addAction(t("Versuchsreihe anlegen …"), lambda: self.neue_reihe(self.journal.experimente[nummer]))
            m.addAction(t("Mit ähnlichen Ansätzen vergleichen"), lambda: self.vergleiche_aehnliche(self.journal.experimente[nummer]))
            x = self.journal.experimente[nummer]
            m.addAction(t("Syntheseweg …"), lambda: self.zeige_syntheseweg(x.projekt, x))
            m.addAction(t("Ansatz planen …"), lambda: self.plane_ansatz(x))
            m.exec(self.liste.viewport().mapToGlobal(punkt))
            return
        kennung = item.data(0, self.liste.PROJEKT) if item else None
        if not kennung:
            return
        p = next(p for p in self.journal.projekte if p.id == kennung)
        m = self._neu_menue(p)
        m.addSeparator()
        m.addAction(t("Ergebnistabelle"), lambda: self.zeige_ergebnisse(p))
        m.addAction(t("Syntheseweg …"), lambda: self.zeige_syntheseweg(p.id))
        m.addAction(t("Fertig zum Abgeben? …"), lambda: self.zeige_abgabe(p))
        m.addAction(t("Stoffnummern …"), lambda: self.stoffnummern(p))
        m.addAction(t("Umbenennen …"), lambda: self._benenne_um(p))
        m.addAction(t("Löschen"), lambda: self._loesche_projekt(p))
        m.addSeparator()
        for text, endung in (("Word", "docx"), ("PDF", "pdf"), ("Markdown", "md")):
            m.addAction(t("Projektbericht als {format} …", format=text), lambda _=False, x=endung: self.exportiere(x, p))
        m.addAction(t("Experimentalteil als Word …"), lambda: self.exportiere("docx", p, experimentalteil=True))
        m.addAction(t("Supporting Information (Spektren) als PDF …"), lambda: self.exportiere("pdf", p, spektren_si=True))
        m.exec(self.liste.viewport().mapToGlobal(punkt))

    # -------------------------------------------------------------- Stoffnummern
    def stoffnummern(self, p: kern.Projekt) -> None:
        if not self.speichere():
            return
        oben = self.journal.pfad(p.id)[0]  # nummeriert wird immer die ganze Arbeit
        d = nummern.NummernDialog(self, self.journal, oben, strukturbild)
        if not d.exec():
            return
        vorher, oben.nummern = oben.nummern, d.nummern
        try:
            self.journal.speichere_projekte()
        except OSError as err:
            oben.nummern = vorher
            melde(self, t("Die Stoffnummern wurden nicht gespeichert:\n{err}", err=err))
            return
        self._zeige_liste()
        if self.e:
            self._zeige_schema()

    def _schemabild(self, e: Experiment, groesse: QtCore.QSize) -> QtGui.QPixmap:
        return schemabild(e, groesse, nummern.von(self.journal, e))

    def loesche(self) -> None:
        frage = QtWidgets.QMessageBox.question(self, t("Reaktion löschen"), klartext(t("„{name}“ mit allen Messdaten in den Ordner „Papierkorb“ des "
                                               "Journals verschieben?", name=kern.anzeigename(self.e, self.e.id))))
        if frage == QtWidgets.QMessageBox.StandardButton.Yes:
            if not self.speichere():
                return
            if self.messung:
                self.messung.schliesse()  # gibt eine angezeigte PDF-Datei frei
                self.seiten.setCurrentIndex(1)
            try:
                self.journal.loesche(self.e)
            except OSError as err:
                self.melde(t("Nicht gelöscht, eine Datei ist noch in einem anderen Programm geöffnet:\n{err}", err=err))
                return
            self.e, self.projekt, self._ungespeichert = None, "", False
            self._zeige_liste()
            self._zeige()

    # -------------------------------------------------------------- Experiment
    def _zeige(self) -> None:
        e = self.e
        self._laedt = True
        if self.messung:
            self.messung.schliesse()
        self.seiten.setCurrentIndex(int(e is not None))
        self.seiten.widget(1).verticalScrollBar().setValue(0)
        for w in (self.titel, self.status, *self.braucht_e):
            w.setEnabled(e is not None)
        for w in self._nur_mit_e:
            w.setVisible(e is not None)
        self.kopftitel.setVisible(e is None)
        self.titel.setText(e.name if e else "")
        self.gespeichert.setText("")
        if e:
            if (i := self.status.findData(e.status)) >= 0:
                self.status.setCurrentIndex(i)
            self._zeige_info()
            self.temperatur.setText(e.temperatur)
            self.zeit.setText(e.zeit)
            self._zeige_bedingungen()
            self.text.setPlainText(e.text)
            self.text.moveCursor(QtGui.QTextCursor.MoveOperation.End)  # Textbausteine sonst ganz vorn, ohne Klick ins Feld
            self.text.verticalScrollBar().setValue(0)
            self.bausteine.journal = self.journal
            self.dc.eintraege = e.dc
            self.dc.zeige()
            self.aufreinigung.eintraege = e.aufreinigungen
            self.aufreinigung.zeige()
            self.tabelle.rows = e.rows
            self.tabelle.zeige()
            self.protokoll.schritte = e.schritte
            self.protokoll.zeige()
            self._zeige_dateien()
            self.literatur.eintraege = e.literatur
            self.literatur.zeige()
            self._zeitschritt_offen = False
            self._abschnitte()
            self._zeige_schema()
        else:
            self.protokoll.schritte = []
            self.dc.eintraege = []
            self.aufreinigung.eintraege = []
        self._laedt = False
        self._suche_namen()

    def _neuer_zeitschritt(self) -> None:
        self._zeitschritt_offen = True
        self._abschnitte()
        self.protokoll.auswahl.setFocus()

    def _abschnitte(self) -> None:
        """DC, Zeitschritte und Aufreinigung nur zeigen, wenn es Einträge gibt oder gerade einer angelegt wird."""
        for teil, plus, ziel, an in ((self.dc_teil, self.plus_dc, self._ziel_dc, bool(self.e and self.e.dc)),
                                     (self.zeit_teil, self.plus_zeit, self._ziel_zeit,
                                      bool(self.e and (self.e.schritte or self._zeitschritt_offen))),
                                     (self.rein_teil, self.plus_rein, self._ziel_rein, bool(self.e and self.e.aufreinigungen))):
            teil.setVisible(an)
            ziel.setVisible(an)
            plus.setVisible(not an)

    def _zeige_bedingungen(self) -> None:
        """Leere Felder zeigen grau, was sich aus den Zeitschritten ergibt."""
        temperatur, zeit = kern.aus_schritten(self.e.schritte)
        self.temperatur.setPlaceholderText(kern.dezimal(temperatur) or t("z. B. −78 °C → RT"))
        self.zeit.setPlaceholderText(kern.dezimal(zeit) or t("z. B. 2 h"))

    def _zeige_info(self) -> None:
        self.info.setText(" · ".join([" / ".join(p.name for p in self.journal.pfad(self.e.projekt)) or t("Ohne Projekt"),
                                      self.e.id, t("angelegt {zeit}", zeit=self._datum(datetime.fromisoformat(self.e.angelegt)))]))

    def _neue_literatur(self, eingabe: str) -> None:
        e, z = self.e, kern.Literatur.lies(eingabe)
        e.literatur.append(z)
        self._geaendert()
        self.literatur.zeige()
        if z.doi:
            url = "https://api.crossref.org/works/" + urllib.parse.quote(z.doi, safe="")
            ui.background(self, lambda: kern.zitat(self.fetch(url)), lambda r: self._zitat_da(e, z, r))

    def _zitat_da(self, e: Experiment, z: kern.Literatur, ergebnis) -> None:
        if z.text or not any(x is z for x in e.literatur):  # inzwischen selbst ausgefüllt oder entfernt
            return
        if isinstance(ergebnis, Exception):
            if e is self.e:
                self.melde(t("Zur DOI kamen keine Angaben (offline oder nicht bei Crossref). Der Link ist gespeichert, "
                             "die Quelle lässt sich von Hand eintragen."))
            return
        z.text = ergebnis
        if e is self.e:
            self.literatur.zeige()
            self._geaendert()
        elif self.journal.experimente.get(e.id) is e:  # inzwischen eine andere Reaktion offen
            self.journal.speichere(e)

    def _zeige_schema(self) -> None:
        self.titel.setPlaceholderText(kern.vorschlag(self.e) or t("Name des Experiments"))  # grau: nur Vorschlag
        self.schema.zeige(self.e, nummern.von(self.journal, self.e))
        self.auswerten.stoffe_geaendert()
        c = kern.konzentration(self.e.rows)
        self.konzentration.setText(t("Konzentration: {wert}", wert=c[0]) if c else "")
        self.konzentration.setToolTip(t("{woraus}\nGezählt werden Lösungsmittel und Lösungen, nicht reine flüssige Stoffe.", woraus=c[1]) if c else "")
        self.konzentration.setVisible(bool(c))
        self.warnung.setText(" ".join(map(sprache.i18n.tr, kern.rechne(self.e.rows).warnings)) if any(r.value for r in self.e.rows) else "")

    def _neuer_stoff(self, rolle: str) -> None:
        d = NeuDialog(self, rolle, self.journal.loesungsmittel() if rolle == kern.LOESUNGSMITTEL else self.journal.molekuele)
        if d.exec():
            self.tabelle.setze_ein(d.stoff, rolle)
            self._merke_stoff(d.stoff)
            self._ergaenze(d.stoff)

    def _merke_stoff(self, s: Stoff) -> None:
        """Für das nächste Mal vorschlagen, samt Dichte und Lösung, ohne die Mengen dieses Ansatzes."""
        s = replace(s, given="", value=None, ref=False, nu=1.0, role=kern.EDUKT, aussehen="", schmelzpunkt="")
        gleich = lambda x: (x.name, x.smiles, x.formula, x.conc, x.solvent) == (s.name, s.smiles, s.formula, s.conc, s.solvent)  # noqa: E731
        self.journal.molekuele = [s, *(x for x in self.journal.molekuele if not gleich(x))]
        self._molekuele_ungespeichert = True
        self._merke()
        self._suche_namen()

    def _suche_namen(self) -> None:
        """Gezeichnete oder als SMILES eingegebene Stoffe heißen sonst nur wie ihre Summenformel."""
        for s in self.e.rows if self.e else ():
            url = kern.namensfrage(s)
            if url and url not in self._gefragt:
                self._gefragt.add(url)
                self._zeige_namensstand(s, SUCHT_NAMEN)
                ui.background(self, lambda s=replace(s), url=url, fetch=self.fetch: kern.hole_name(s, url, fetch),
                              lambda r, s=replace(s), url=url: self._name_da(s, url, r))

    def _zeige_namensstand(self, s: Stoff, stand: str) -> None:
        self.tabelle.namensstand[s.smiles, s.formula] = stand
        if self.tabelle.state() == self.tabelle.State.NoState:
            self.tabelle.zeige(self.tabelle.gewaehlt())

    def _name_da(self, gesucht: Stoff, url: str, antwort) -> None:
        if self.tabelle.state() != self.tabelle.State.NoState:  # gerade wird getippt oder gezogen
            QtCore.QTimer.singleShot(500, self, lambda: self._name_da(gesucht, url, antwort))
            return
        if isinstance(antwort, Exception) and not isinstance(antwort, LookupError):  # kein Netz oder überlastet
            self._gefragt.discard(url)
            self._zeige_namensstand(gesucht, KEIN_PUBCHEM)
            QtCore.QTimer.singleShot(60_000, self, self._suche_namen)
            return
        if isinstance(antwort, Exception):
            self._zeige_namensstand(gesucht, UNBEKANNT)
            return
        self._gefragt.discard(url)
        passt = lambda x: not x.name.strip() and (x.smiles, x.formula) == (gesucht.smiles, gesucht.formula)  # noqa: E731
        for x in filter(passt, self.journal.molekuele):
            x.name, x.cid, x.name_auto = antwort
            self._molekuele_ungespeichert = True
        self._merke()
        zeilen = [x for x in (self.e.rows if self.e else ()) if passt(x)]
        for x in zeilen:
            x.name, x.cid, x.name_auto = antwort
        if zeilen:
            self.tabelle._fertig(self.tabelle.gewaehlt())

    def _ergaenze(self, s: Stoff) -> None:
        """Fehlende Dichte eines eben eingesetzten Stoffs im Hintergrund holen. Nur beim Einsetzen, damit alte Reaktionen
        und absichtlich geleerte Felder bleiben, wie sie sind."""
        if s.density is not None or s.conc is not None or not (s.cid or s.smiles):
            return
        from peakwerk.mol.view import cache_dir

        gesucht, fetch, cache = replace(s), self.fetch, cache_dir()

        def frage():
            with self._nachschlagen:
                if time.monotonic() < self._pubchem_pause:
                    raise ConnectionError("Pause")
                try:
                    return stoffdaten.hole(gesucht, fetch, cache)
                except ConnectionError:
                    self._pubchem_pause = time.monotonic() + 300  # überlastet oder offline: nicht weiter anklopfen
                    raise

        journal, e = self.journal, self.e
        ui.background(self, frage, lambda r: self._ergaenzt(journal, e, gesucht, r))

    def _ergaenzt(self, journal: Journal, e: Experiment, gesucht: Stoff, daten) -> None:
        if isinstance(daten, Exception) or self.journal is not journal:
            return  # still: der Knopf „Von PubChem …“ sagt, woran es liegt
        if self.tabelle.state() != self.tabelle.State.NoState:  # gerade wird getippt oder gezogen
            QtCore.QTimer.singleShot(500, self, lambda: self._ergaenzt(journal, e, gesucht, daten))
            return
        stoff = lambda x: (x.smiles or x.cid, x.conc)  # noqa: E731 – der Name kommt evtl. erst noch dazu

        def fuelle(liste) -> bool:
            geaendert = False
            for x in liste:
                if stoff(x) == stoff(gesucht):
                    for feld, wert in stoffdaten.automatisch(x, daten).items():
                        setattr(x, feld, wert)
                        geaendert = True
            return geaendert

        if fuelle(journal.molekuele):
            self._molekuele_ungespeichert = True
            self._merke()
        if journal.experimente.get(e.id) is not e or not fuelle(e.rows):
            return
        if e is self.e:
            self.tabelle._fertig(self.tabelle.gewaehlt())
        else:
            try:
                journal.speichere(e)
            except OSError as err:
                self.melde(t("Speichern hat nicht geklappt: {err}", err=err))

    def _geaendert(self) -> None:
        if self._laedt or self.e is None:
            return
        e = self.e
        e.name, e.status, e.text = self.titel.text().strip(), self.status.currentData(), self.text.toPlainText()
        e.temperatur, e.zeit = self.temperatur.text().strip(), self.zeit.text().strip()
        self._zeige_bedingungen()
        if self.sender() not in (self.text, self.dc, self.aufreinigung):
            self._zeige_schema()
        if self.sender() in (self.dc, self.protokoll, self.aufreinigung):
            self._abschnitte()
        if item := self._eintrag(e):
            self._beschrifte(item, e)
        self._ungespeichert = True
        self._merke()

    def _merke(self) -> None:
        self.gespeichert.setText(t("Speichert …"))
        self.speicheruhr.start()

    def speichere(self) -> bool:
        """Offene Änderungen schreiben, auch die der geöffneten Messung. Schlägt es fehl (Virenscanner, Cloud-Abgleich), folgt gleich der nächste Versuch."""
        self.speicheruhr.stop()
        try:
            if self._ungespeichert:
                self.journal.speichere(self.e)
                self._ungespeichert = False
            if self._molekuele_ungespeichert:
                self.journal.speichere_molekuele()
                self._molekuele_ungespeichert = False
        except OSError as err:
            self.gespeichert.setText(t("Nicht gespeichert"))
            self.melde(t("Speichern hat nicht geklappt, neuer Versuch folgt: {err}", err=err))
            self.speicheruhr.start(5000)
            return False
        if self.messung and not self.messung.speichere():
            return False
        if self.gespeichert.text() == t("Nicht gespeichert"):
            self.melde("")
        self.speicheruhr.setInterval(800)
        if self.e:
            self.gespeichert.setText(t("Gespeichert"))
        return True

    # -------------------------------------------------------------- Analytik
    def _zeige_dateien(self) -> None:
        tab, dateien = self.analytik.tabelle, self.journal.dateien(self.e)
        tab.blockSignals(True)
        tab.setRowCount(len(dateien))
        tab.setColumnWidth(2, 110)
        for i, p in enumerate(dateien):
            knopf = ui.button(p.name.replace("&", "&&"), lambda p=p: self.oeffne_datei(p), t("Öffnen"))
            knopf.setObjectName("datei")
            tab.setCellWidget(i, 0, knopf)
            item = QtWidgets.QTableWidgetItem(self.e.analysen.get(p.name, ""))
            item.setData(Qt.ItemDataRole.UserRole, p.name)
            item.setToolTip(t("z. B. ¹H-NMR, CDCl₃, Rohprodukt"))
            tab.setItem(i, 1, item)
            tab.setCellWidget(i, 2, ui.button(t("Entfernen"), lambda p=p: self._entferne_datei(p)))
            tab.setRowHeight(i, 40)
        tab.blockSignals(False)
        tab.setFixedHeight(tab.horizontalHeader().sizeHint().height() + 40 * len(dateien) + 4)
        tab.setVisible(bool(dateien))
        streifen = self.analytik.bilder
        streifen.clear()
        for p in dateien:
            if p.suffix.lower() in bericht.BILDER and not (bild := vorschau(p)).isNull():
                titel = self.e.analysen.get(p.name) or p.stem
                pixmap = QtGui.QPixmap.fromImage(bild)
                pixmap.setDevicePixelRatio(2)
                item = QtWidgets.QListWidgetItem(QtGui.QIcon(pixmap), titel, streifen)
                item.setData(Qt.ItemDataRole.UserRole, p)
                item.setToolTip(t("{titel} – Klick zeigt das Foto groß", titel=titel))
        self.analytik.passe_an()
        self.analytik.vergleich_knopf.setVisible(any(map(_messbar, dateien)))
        self.auswerten.zeige(self.e, dateien)
        self._suche_fotos()
        self._suche_geraete()

    def _fotoordner(self) -> Path | None:
        text = einstellungen().value("fotoordner", "")
        return Path(text) if text else None

    def _suche_fotos(self) -> None:
        """Im Hintergrund nachsehen, wie viele neue Handyfotos es gibt; steht dann auf dem Knopf."""
        if self.e is None or (ordner := self._fotoordner()) is None:
            return
        if self._fotosuche:
            self._fotosuche_nochmal = True  # inzwischen kann etwas übernommen worden sein
            return
        self._fotosuche, journal = True, self.journal.ordner
        ui.background(self, lambda: fotos.suche(ordner, journal), self._fotos_da)

    def _fotos_da(self, fund) -> None:
        self._fotosuche = False
        neu = 0 if isinstance(fund, Exception) else fund.neu + fund.heic
        self.analytik.handyfotos.setText(t("Handyfotos ({neu} neu) …", neu=neu) if neu else t("Handyfotos …"))
        if self._fotosuche_nochmal:
            self._fotosuche_nochmal = False
            self._suche_fotos()

    def _waehle_fotoordner(self) -> Path | None:
        start = self._fotoordner() or os.environ.get("OneDrive") or Path.home()
        ordner = QtWidgets.QFileDialog.getExistingDirectory(
            self, t("Ordner wählen, in den dein Handy Fotos lädt (z. B. OneDrive → Bilder → Eigene Aufnahmen)"), str(start))
        if ordner:
            einstellungen().setValue("fotoordner", ordner)
        return Path(ordner) if ordner else None

    def zeige_handyfotos(self) -> None:
        ordner = self._fotoordner() or self._waehle_fotoordner()
        if ordner is None:
            return
        e, journal = self.e, self.journal.ordner
        self.analytik.handyfotos.setEnabled(False)
        ui.background(self, lambda: fotos.suche(ordner, journal), lambda fund: self._waehle_fotos(e, ordner, fund))

    def _waehle_fotos(self, e: Experiment, ordner: Path, fund) -> None:
        self.analytik.handyfotos.setEnabled(True)
        if e is not self.e or self.seiten.currentIndex() != 1:  # inzwischen woanders
            return
        if isinstance(fund, Exception):
            self.melde(t("Der Ordner mit den Handyfotos ist nicht erreichbar: {ordner}", ordner=ordner))
            if self._waehle_fotoordner():
                self.melde("")
                self.zeige_handyfotos()
            return
        d = fotos.FotoDialog(self, fund, ordner)
        if d.exec():
            self.haenge_an(d.pfade())
        elif d.anderer_ordner and self._waehle_fotoordner():
            self.zeige_handyfotos()
        d.deleteLater()

    # -------------------------------------------------------------- Messgeräte
    def _geraeteordner(self) -> list[Path]:
        return [Path(x) for x in einstellungen().value("geraeteordner", "").split("\n") if x]

    def _merke_geraeteordner(self, ordner: list[Path]) -> None:
        einstellungen().setValue("geraeteordner", "\n".join(map(str, ordner)))
        self._suche_geraete()

    def _suche_geraete(self) -> None:
        """Im Hintergrund zählen, wie viele neue Messungen es gibt; steht dann auf dem Knopf."""
        ordner = self._geraeteordner()
        if self._geraetesuche:
            self._geraetesuche_nochmal = True
        elif self.e is not None and ordner:
            self._geraetesuche, journal = True, self.journal.ordner
            ui.background(self, lambda: geraete.suche(ordner, journal), self._geraete_da)
        elif not ordner:
            self.analytik.messungen.setText(t("Messungen vom Gerät …"))

    def _geraete_da(self, fund) -> None:
        self._geraetesuche = False
        neu = 0 if isinstance(fund, Exception) else fund.neu
        if self.analytik.messungen.isEnabled():  # sonst sucht gerade der Klick
            self.analytik.messungen.setText(t("Neue Messungen ({neu}) …", neu=neu) if neu else t("Messungen vom Gerät …"))
        if self._geraetesuche_nochmal:
            self._geraetesuche_nochmal = False
            self._suche_geraete()

    def _neuer_geraeteordner(self) -> bool:
        ordner = QtWidgets.QFileDialog.getExistingDirectory(
            self, t("Ordner wählen, in dem ein Messgerät seine Dateien ablegt"), str(Path.home()))
        if not ordner:
            return False
        self._merke_geraeteordner(list(dict.fromkeys([*self._geraeteordner(), Path(ordner)])))
        return True

    def zeige_messungen(self) -> None:
        if not self._geraeteordner() and not self._neuer_geraeteordner():
            return
        e, journal, ordner = self.e, self.journal.ordner, self._geraeteordner()
        self.analytik.messungen.setEnabled(False)
        self.analytik.messungen.setText(t("Messungen werden gesucht …"))
        ui.background(self, lambda: geraete.suche(ordner, journal), lambda fund: self._waehle_messungen(e, ordner, fund))

    def _waehle_messungen(self, e: Experiment, ordner: list[Path], fund) -> None:
        self.analytik.messungen.setEnabled(True)
        self.analytik.messungen.setText(t("Messungen vom Gerät …"))
        self._suche_geraete()
        if e is not self.e or self.seiten.currentIndex() != 1:  # inzwischen woanders
            return
        if isinstance(fund, Exception):
            self.melde(t("Die Messungen ließen sich nicht suchen: {fehler}", fehler=fund))
            return
        d = geraete.Dialog(self, fund, ordner)
        if d.exec():
            gewaehlt = d.gewaehlte()
            fertig = [m for m in gewaehlt if geraete.unveraendert(m)]
            self.haenge_an([m.pfad for m in fertig])
            if len(fertig) < len(gewaehlt):
                self.melde(t("Nicht übernommen, weil sich gerade etwas ändert: {namen}",
                             namen=", ".join(m.pfad.name for m in gewaehlt if m not in fertig)))
        elif d.entfernen:
            self._merke_geraeteordner([p for p in ordner if p != d.entfernen])
        elif d.neuer_ordner and self._neuer_geraeteordner():
            self.zeige_messungen()
        d.deleteLater()

    def zeige_massen(self) -> None:
        d = massen.Dialog(self, self.e.rows)
        d.exec()
        d.deleteLater()

    def fuege_bild_ein(self) -> None:
        bild = QtWidgets.QApplication.clipboard().image()
        if bild.isNull():
            self.melde(t("In der Zwischenablage ist kein Bild. Fotos lassen sich auch als Datei in das Feld „Analytik“ ziehen."))
            return
        with tempfile.TemporaryDirectory() as tmp:
            datei = Path(tmp) / t("Bild {zeit}.png", zeit=f"{datetime.now():%Y-%m-%d %H%M%S}")
            if not bild.save(str(datei), "PNG"):
                self.melde(t("Das Bild ließ sich nicht speichern."))
                return
            self.haenge_an([datei])

    def haenge_an(self, pfade: list[Path]) -> None:
        fehler = []
        QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        for p in pfade:
            try:
                self.journal.haenge_an(self.e, p)
            except (OSError, ValueError) as err:  # shutil.Error ist ein OSError
                fehler.append(f"{p.name}: {err}")
        QtWidgets.QApplication.restoreOverrideCursor()
        self._zeige_dateien()
        self.melde("\n".join(fehler))

    def _bezeichnung(self, item) -> None:
        if item.column() == 1:
            self.e.analysen[item.data(Qt.ItemDataRole.UserRole)] = item.text().strip()
            self._geaendert()
            streifen = self.analytik.bilder
            for foto in (streifen.item(i) for i in range(streifen.count())):
                pfad = foto.data(Qt.ItemDataRole.UserRole)
                foto.setText(self.e.analysen.get(pfad.name) or pfad.stem)

    def _entferne_datei(self, p: Path) -> None:
        if QtWidgets.QMessageBox.question(self, t("Messung entfernen"), t("„{name}“ in den Papierkorb des Journals verschieben?", name=p.name)
                                          ) == QtWidgets.QMessageBox.StandardButton.Yes:
            try:
                self.journal.entferne_datei(self.e, p)
            except OSError as err:
                self.melde(t("„{name}“ nicht entfernt, die Datei ist noch geöffnet:\n{err}", name=p.name, err=err))
                return
            self._geaendert()
            QtCore.QTimer.singleShot(0, self, self._zeige_dateien)

    def lade_vor(self, module=("scipy.stats", "scipy.signal", "nmrglue", "pyqtgraph", "peakwerk.app", "laborjournal.messung", "laborjournal.ueberlagern")) -> None:
        """Bausteine der Spektrenansicht kurz nach dem Start in kleinen Portionen laden, damit auch das erste Spektrum
        schnell aufgeht. Nicht in einem Nebenfaden: dort hing der erste numpy-Import."""
        if QtWidgets.QApplication.activeModalWidget() is None:
            importlib.import_module(module[0])
            module = module[1:]
        if module:
            QtCore.QTimer.singleShot(200, self, lambda: self.lade_vor(module))

    def oeffne_datei(self, p: Path) -> None:
        self.melde("")
        if p.suffix.lower() in EXTERN:
            self._oeffne_extern(p)
            return
        from .messung import KeineMessung

        self.seiten.setCurrentWidget(self._messseite())
        produkt = next((s.smiles for s in self.e.rows if s.role == kern.PRODUKT and s.smiles), "")
        try:
            offen = self.messung.oeffne(p, self.e.analysen, produkt)
        except KeineMessung:
            offen = False
            self._oeffne_extern(p)
        if not offen:
            self.seiten.setCurrentIndex(1)
        self.klicksperre.starte()

    def _messseite(self):
        from .messung import Messung

        if self.messung is None:
            self.messung = Messung()
            self.messung.zurueck.connect(self._zur_reaktion)
            self.seiten.addWidget(self.messung)
        return self.messung

    def vergleiche_messungen(self) -> None:
        from . import ueberlagern

        self.melde("")
        d = ueberlagern.Auswahl(self, self.journal, self.e, _messbar)
        if d.exec():
            seite = self._messseite()
            ueberlagern.zeige(seite, d)
            self.seiten.setCurrentWidget(seite)
            self.klicksperre.starte()
        d.deleteLater()

    def _oeffne_extern(self, p: Path) -> None:
        if not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(p))):
            self.melde(t("„{name}“ ließ sich nicht öffnen.", name=p.name))

    def _zur_reaktion(self) -> None:
        if self.messung.speichere() or QtWidgets.QMessageBox.question(
                self, t("Nicht gespeichert"), t("Die Auswertung konnte nicht gespeichert werden. Trotzdem schließen?")
        ) == QtWidgets.QMessageBox.StandardButton.Yes:
            self.messung.schliesse()
            self.seiten.setCurrentIndex(1)
            self.auswerten.zeige(self.e, self.journal.dateien(self.e))  # eben ausgewertet

    # -------------------------------------------------------------- Wecker
    def _klingle(self) -> None:
        """Wecker aller Reaktionen, auch der gerade nicht geöffneten."""
        neu = [(e, s) for e in self.journal.experimente.values() for s in e.schritte
               if s.soll and (e.id, s.start) not in self._gemeldet and s.abgelaufen()]
        if not neu:
            return
        self._gemeldet |= {(e.id, s.start) for e, s in neu}
        text = "\n".join(f"{s.text} ({kern.uhr(s.soll)}) – {kern.anzeigename(e)}, {e.id}" for e, s in neu)
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Information, t("Zeit abgelaufen"), klartext(text), parent=self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setWindowModality(Qt.WindowModality.NonModal)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        box.show()
        QtWidgets.QApplication.alert(self)
        for ms in range(0, 6000, 1000):
            QtCore.QTimer.singleShot(ms, box, QtWidgets.QApplication.beep)

    # -------------------------------------------------------------- frühere Stände
    def zeige_staende(self) -> None:
        if not self.speichere():
            return
        staende = self.journal.staende(self.e)
        if not staende:
            self.melde(t("Zu dieser Reaktion gibt es noch keinen früheren Stand."))
            return
        d = StandDialog(self, staende)
        if not d.exec():
            return
        try:
            self.e = self.journal.stelle_stand_her(self.e, d.stand)
        except (OSError, ValueError, TypeError) as err:
            melde(self, t("Zurückholen hat nicht geklappt:\n{err}", err=err))
            return
        self._zeige_liste()
        self._zeige()

    # -------------------------------------------------------------- Update
    def suche_update(self, gefragt: bool = False) -> None:
        """Beim Start still; auf Wunsch (``gefragt``) mit Antwort in jedem Fall."""
        fetch = self.fetch
        ui.background(self, lambda: update.suche(fetch, __version__), lambda r: self._update_da(r, gefragt))

    def _update_da(self, ergebnis, gefragt: bool) -> None:
        if isinstance(ergebnis, update.Update):
            self._update = ergebnis
            self.update_knopf.setText(t("Auf Version {version} aktualisieren", version=ergebnis.version))
            self.update_knopf.show()
            if gefragt:
                self.aktualisiere()
        elif gefragt:
            text = (t("Version {version} ist aktuell.", version=__version__) if ergebnis is None
                    else t("Bei GitHub ist keine veröffentlichte Version zu finden.") if isinstance(ergebnis, LookupError)
                    else t("Die Suche nach Updates hat nicht geklappt: {grund}", grund=sprache.i18n.tr(str(ergebnis))))
            QtWidgets.QMessageBox.information(self, "Laborjournal", text)

    def aktualisiere(self) -> None:
        u = self._update
        if not self.update_knopf.isEnabled() or QtWidgets.QMessageBox.question(
                self, t("Update"), t("Version {version} laden und installieren?\n\nDas Programm schließt sich kurz und startet dann neu. "
                                     "Deine Reaktionen bleiben unverändert.", version=u.version)) != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        self.update_knopf.setEnabled(False)
        self.update_knopf.setText(t("Update wird geladen …"))
        ui.background(self, lambda: update.lade(u), self._installiere)

    def _installiere(self, datei) -> None:
        self.update_knopf.setEnabled(True)
        self.update_knopf.setText(t("Auf Version {version} aktualisieren", version=self._update.version))
        if isinstance(datei, Exception):
            melde(self, t("Das Update ließ sich nicht laden:\n{err}", err=sprache.i18n.tr(str(datei))))
            return
        os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"  # sonst hielte sich das neu gestartete Programm für einen Teil des alten
        if self.close() and not QtCore.QProcess.startDetached(str(datei), ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])[0]:
            melde(None, t("Der Installer ließ sich nicht starten. Er liegt hier:\n{datei}", datei=datei))

    # -------------------------------------------------------------- Bericht
    def _zieldatei(self, titel: str, endung: str) -> Path | None:
        name = "".join("_" if c in '<>:"/\\|?*' else c for c in titel.strip())
        start = Path(einstellungen().value("export", "") or Path.home()) / f"{name}.{endung}"
        filter_ = {"docx": "Word (*.docx)", "pdf": "PDF (*.pdf)", "md": "Markdown (*.md)"}[endung]
        text, _ = QtWidgets.QFileDialog.getSaveFileName(self, t("Bericht speichern"), str(start), filter_)
        if not text:
            return None
        ziel = Path(text if text.lower().endswith("." + endung) else f"{text}.{endung}")
        einstellungen().setValue("export", str(ziel.parent))
        return ziel

    def exportiere(self, endung: str, projekt: kern.Projekt | None = None, experimentalteil: bool = False,
                   spektren_si: bool = False) -> None:
        """Bericht oder Experimentalteil der offenen Reaktion bzw. eines ganzen ``projekt``; ``spektren_si``: nur die Spektren
        des Projekts, nach Stoffnummern (Supporting Information)."""
        if not self.speichere():
            return
        j = self.journal
        reihe = bericht.reihenfolge(j, projekt, _natuerlich) if projekt else [("", self.e)]
        weg = []
        ohne_bild = bericht.BILDER | EXTERN | {".pdf"}
        zeile = lambda e, grund: f"{e.id} {kern.anzeigename(e, '')} ({grund})"  # noqa: E731 – für „Ausgelassen“
        hat_spektren = lambda e: any(p.suffix.lower() not in ohne_bild for p in j.dateien(e))  # noqa: E731
        if experimentalteil or spektren_si:
            weg = [zeile(e, t(grund)) for _, e in reihe if (grund := bericht.ausgelassen(e))]
            reihe = [(u, e) for u, e in reihe if not bericht.ausgelassen(e)]
        if spektren_si:
            weg += [zeile(e, t("ohne Spektrum")) for _, e in reihe if not hat_spektren(e)]
            reihe = bericht.nach_stoff(j, [e for _, e in reihe if hat_spektren(e)], _natuerlich)  # (Produkt, Reaktion)
        if not reihe:
            QtWidgets.QMessageBox.information(self, "Laborjournal", t("Es gibt keine Reaktion für den Bericht.")
                                              + (t("\n\nAusgelassen:\n{liste}", liste="\n".join(weg)) if weg else ""))
            return
        mit_spektren = spektren_si
        if not (experimentalteil or spektren_si) and any(hat_spektren(e) for _, e in reihe):
            frage = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, t("Bericht erstellen"), t("Bericht erstellen"),
                                          QtWidgets.QMessageBox.StandardButton.Cancel, self)
            weiter = frage.addButton(t("Weiter"), QtWidgets.QMessageBox.ButtonRole.AcceptRole)
            haken = QtWidgets.QCheckBox(t("Spektren als Bild mit in den Bericht"))
            frage.setCheckBox(haken)
            frage.exec()
            if frage.clickedButton() is not weiter:
                return
            mit_spektren = haken.isChecked()

        def dateiname() -> str:
            titel = f"{projekt.name}" if projekt else f"{self.e.id} {kern.anzeigename(self.e, '')}"
            if spektren_si:
                return t("{titel} Supporting Information", titel=titel)
            return t("{titel} Experimentalteil", titel=titel) if experimentalteil else titel

        if (ziel := self._zieldatei(self._in_berichtssprache(dateiname), endung)) is None:
            return
        hinweise: list[str] = []
        # Spektrenbilder brauchen je etwa 1 s: zeigen, wie weit es ist, und solange keine Klicks ins Fenster lassen
        stand = QtWidgets.QProgressDialog(t("Bericht wird erstellt …"), t("Abbrechen"), 0, len(reihe) + 1, self)
        stand.setWindowTitle("Laborjournal")
        stand.setWindowModality(Qt.WindowModality.WindowModal)
        stand.setMinimumDuration(500)

        def erstelle() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                b = [("titel", projekt.name)] if projekt else []
                if spektren_si:
                    b = [("titel", t("{titel} Supporting Information", titel=projekt.name))]
                vorher, gezeigt = "", None
                for i, (unter, e) in enumerate(reihe):
                    stand.setValue(i)
                    if stand.wasCanceled():
                        return
                    dateien, eigene = j.dateien(e), []
                    if projekt and not (experimentalteil or spektren_si) and e is not reihe[0][1]:
                        b.append(("seite",))
                    if unter != vorher and not spektren_si:
                        b.append(("abschnitt", unter))
                        vorher = unter
                    if experimentalteil:
                        b += bericht.experimentalteil(e, dateien, eigene, nummern.von(j, e))
                    else:
                        bilder = []
                        if mit_spektren:
                            ordner = Path(tmp) / e.id
                            ordner.mkdir()
                            bilder = auswertung.spektrenbilder(dateien, e.analysen, ordner, eigene, ohne_bild)
                        if not spektren_si:
                            b += bericht.bloecke(e, dateien, eigene, bilder, nummern.von(j, e))
                        elif not bilder:
                            weg.append(zeile(e, t("ohne Spektrum")))
                        else:  # ``unter`` ist hier das Produkt: je Stoff eine Überschrift und eine neue Seite
                            if unter != gezeigt:
                                b += [("seite",)] * (gezeigt is not None) + bericht.stoffkopf(e, nummern.von(j, e))
                                gezeigt = unter
                            mehrere = sum(k == unter for k, _ in reihe) > 1
                            b += [("bild", p, f"{titel} · {e.id}" if mehrere else titel, 2000) for p, titel in bilder]
                    hinweise.extend(f"{e.id}: {h}" for h in eigene)
                stand.setValue(len(reihe))
                if spektren_si and gezeigt is None:
                    return True  # nichts abzubilden: keine leere Datei
                if not stand.wasCanceled():
                    bericht.schreibe(b, ziel)

        QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            leer = self._in_berichtssprache(erstelle)
        except OSError as err:
            melde(self, t("Der Bericht wurde nicht gespeichert (ist die Datei noch geöffnet?):\n{err}", err=err))
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            abgebrochen = stand.wasCanceled()
            stand.close()  # gilt für Qt als Abbruch, darum vorher nachsehen
            stand.deleteLater()
        if abgebrochen:
            return
        meldung = ([t("Ausgelassen:\n{liste}", liste="\n".join(weg))] if weg else []) + hinweise
        if leer:
            QtWidgets.QMessageBox.information(self, "Laborjournal", klartext("\n\n".join([t("Kein Spektrum ließ sich abbilden."), *meldung])))
            return
        if meldung:
            QtWidgets.QMessageBox.information(self, t("Bericht gespeichert"), klartext("\n\n".join(meldung)))
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(ziel)))

    def drucke_zettel(self) -> None:
        """Als PDF öffnen und im PDF-Programm drucken."""
        if self.e is None or not self.speichere():
            return
        # jedes Mal ein neuer Ordner: eine noch geöffnete Datei ließe sich unter Windows nicht ersetzen
        ziel = Path(tempfile.mkdtemp(prefix="ansatzzettel-")) / self._in_berichtssprache(lambda: t("Ansatzzettel {nr}.pdf", nr=self.e.id))
        try:
            self._in_berichtssprache(lambda: bericht.schreibe(bericht.ansatzzettel(self.e, nummern.von(self.journal, self.e)), ziel))
        except OSError as err:
            melde(self, t("Der Ansatzzettel wurde nicht erstellt:\n{err}", err=err))
            return
        if not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(ziel))):
            melde(self, t("Kein Programm für PDF-Dateien gefunden. Der Zettel liegt hier:\n{ziel}", ziel=ziel))

    # -------------------------------------------------------------- Backup
    def _backupordner(self) -> Path | None:
        text = einstellungen().value("backup", "")
        return Path(text) if text else None

    def _zeige_backup(self) -> None:
        ziel = self._backupordner()
        if ziel is None:
            self.backup_status.setText(t("Kein Backup eingerichtet (Menü → Backup-Ordner)."))
            return
        try:
            letzte = kern.sicherungen(ziel)
        except OSError:
            self.backup_status.setText(t("Backup-Ordner nicht erreichbar: {ziel}", ziel=ziel))
            return
        self.backup_status.setText(t("Letztes Backup: {zeit}", zeit=self._datum(datetime.strptime(letzte[0].stem[13:], '%Y%m%d-%H%M%S')))
                                   if letzte else t("Noch kein Backup."))

    def waehle_backup(self) -> None:
        start = self._backupordner() or os.environ.get("OneDrive") or Path.home()
        ordner = QtWidgets.QFileDialog.getExistingDirectory(self, t("Ordner in OneDrive, Google Drive, Dropbox, Nextcloud … wählen"),
                                                            str(start))
        if ordner:
            einstellungen().setValue("backup", ordner)
            self.backup()

    def backup_wenn_faellig(self) -> None:
        """Einmal am Tag von selbst, sofern ein Ordner gewählt ist."""
        if (ziel := self._backupordner()) is None:
            return
        try:
            letzte = kern.sicherungen(ziel)
        except OSError:
            self._zeige_backup()
            return
        if not letzte or letzte[0].stem[13:21] != f"{datetime.now():%Y%m%d}":
            self.backup()

    def backup(self) -> None:
        if self._backupordner() is None:
            self.waehle_backup()
            return
        if self._backup_laeuft or not self.speichere():
            return
        self._backup_laeuft = True
        self.backup_status.setText(t("Backup läuft …"))
        quelle, ziel = self.journal.ordner, self._backupordner()
        ui.background(self, lambda: kern.sichere(quelle, ziel), self._backup_fertig)

    def _backup_fertig(self, ergebnis) -> None:
        self._backup_laeuft = False
        if isinstance(ergebnis, Exception):
            self.backup_status.setText(t("Backup fehlgeschlagen: {grund}", grund=ergebnis))
        else:
            self._zeige_backup()

    def stelle_her(self) -> None:
        datei, _ = QtWidgets.QFileDialog.getOpenFileName(self, t("Backup wählen"), str(self._backupordner() or Path.home()),
                                                         "Backup (*.zip)")
        if not datei:
            return
        ziel = QtWidgets.QFileDialog.getExistingDirectory(self, t("Leeren Ordner für das wiederhergestellte Journal wählen"),
                                                          str(self.journal.ordner.parent))
        if not ziel:
            return
        try:
            kern.stelle_her(Path(datei), Path(ziel))
        except (OSError, ValueError, kern.zipfile.BadZipFile) as err:
            melde(self, t("Wiederherstellen hat nicht geklappt:\n{err}", err=err))
            return
        self.oeffne_journal(Path(ziel))

    def closeEvent(self, ev) -> None:
        self.setFocus()  # offene Zelle übernehmen
        if not self.speichere() and QtWidgets.QMessageBox.question(
                self, t("Nicht gespeichert"), t("Die letzten Änderungen konnten nicht gespeichert werden. Trotzdem beenden?")
        ) != QtWidgets.QMessageBox.StandardButton.Yes:
            ev.ignore()
            return
        if self._sperre:
            self._sperre.unlock()
        ev.accept()
