"""„Messungen vergleichen“: mehrere Messungen derselben Art in einem Diagramm, auch aus verschiedenen Reaktionen.

Gezeichnet wird mit Peakwerks Vergleichsansicht, von der nur Diagramm und Hinweiszeile zu sehen sind. Es wird nur gelesen."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from PySide6 import QtCore, QtWidgets
from peakwerk import tabelle_view, ui, vergleich
from peakwerk.abbildung_view import exportieren
from peakwerk.vergleich_view import CompareView

from . import kern, sprache
from .messung import KeineMessung, Messung, ist_nmr, methode
from .sprache import t

PFAD = QtCore.Qt.ItemDataRole.UserRole
AN, AUS = QtCore.Qt.CheckState.Checked, QtCore.Qt.CheckState.Unchecked


def art(pfad: Path, frage=None) -> str | None:
    """Kürzel aus ``vergleich.METHODS``, ``"nmr"`` oder ``None``, wenn sich die Datei nicht vergleichen lässt."""
    try:
        if ist_nmr(pfad):
            return "nmr"
        ansicht = methode(pfad, frage)
        kurz = next((k for k, v in tabelle_view.views().items() if v is ansicht), None)
        if kurz == "thermal":  # TGA und DSC nie auf einer Achse
            kurz = vergleich.thermal.read(pfad)[1].lower()
    except (KeineMessung, OSError, ValueError, IndexError):
        return None
    return kurz if kurz in vergleich.METHODS else None


class Auswahl(QtWidgets.QDialog):
    """Messungen ankreuzen: die der Reaktion stehen da, andere findet die Suche. Nach „Vergleichen“ stehen in ``kurz`` die Art
    und in ``proben`` (Pfad, Name in der Legende)."""

    def __init__(self, parent, journal: kern.Journal, e: kern.Experiment, messbar) -> None:
        super().__init__(parent)
        self.journal, self.e, self.messbar = journal, e, messbar
        self.kurz, self.proben = "", []
        self._andere_da = False
        self.setWindowTitle(t("Messungen vergleichen"))
        self.resize(640, 520)
        self.suche = QtWidgets.QLineEdit(placeholderText=t("Auch aus anderen Reaktionen: Nummer, Name oder Bezeichnung suchen"),
                                         clearButtonEnabled=True)
        self.liste = QtWidgets.QListWidget()
        knoepfe = QtWidgets.QDialogButtonBox()
        self.ok = knoepfe.addButton(t("Vergleichen"), knoepfe.ButtonRole.AcceptRole)
        ab = knoepfe.addButton(t("Abbrechen"), knoepfe.ButtonRole.RejectRole)
        for k in (self.ok, ab):
            k.setAutoDefault(False)  # Enter im Suchfeld soll nicht schon vergleichen
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(ui.muted(t("Mindestens zwei Messungen derselben Art ankreuzen, z. B. zwei IR-Spektren.")))
        lay.addWidget(self.suche)
        lay.addWidget(self.liste, 1)
        lay.addWidget(knoepfe)
        self._fuelle(e)
        self.suche.textChanged.connect(self._filtere)
        self.liste.itemChanged.connect(self._zaehle)
        self._zaehle()

    def _fuelle(self, e: kern.Experiment) -> None:
        for p in filter(self.messbar, self.journal.dateien(e)):
            name = e.analysen.get(p.name) or p.name
            text = f"{name}  ({p.name})" if name != p.name else name
            if e is not self.e:
                name = f"{e.id} · {name}"
                text = f"{e.id} {kern.anzeigename(e)}: {text}"
            it = QtWidgets.QListWidgetItem(text, self.liste)
            it.setData(PFAD, (p, name, e is self.e))
            it.setCheckState(AUS)

    def _filtere(self, text: str) -> None:
        worte = text.lower().split()
        if worte and not self._andere_da:  # erst beim Suchen: nur Dateinamen auflisten, keine Datei lesen
            self._andere_da = True
            self.liste.blockSignals(True)  # sonst zählte jeder neue Eintrag alle durch
            for e in sorted(self.journal.experimente.values(), key=lambda e: e.id, reverse=True):
                if e is not self.e:
                    self._fuelle(e)
            self.liste.blockSignals(False)
        for it in map(self.liste.item, range(self.liste.count())):
            passt = bool(worte) and all(w in it.text().lower() for w in worte)
            it.setHidden(not (it.data(PFAD)[2] or it.checkState() == AN or passt))

    def _gewaehlt(self) -> list[tuple[Path, str]]:
        return [it.data(PFAD)[:2] for it in map(self.liste.item, range(self.liste.count())) if it.checkState() == AN]

    def _zaehle(self, *_) -> None:
        self.ok.setEnabled(len(self._gewaehlt()) >= 2)

    def accept(self) -> None:
        """Erst jetzt werden die angekreuzten Dateien gelesen; passt etwas nicht, bleibt die Auswahl offen."""
        gewaehlt = self._gewaehlt()
        frage = lambda *a: Messung._frage(self, *a)  # noqa: E731 – Tabelle unklarer Art: wie beim Öffnen fragen
        arten = [art(p, frage) for p, _ in gewaehlt]
        namen = {k: sprache.i18n.tr(v) for k, v in vergleich.METHODS.items()} | {"nmr": "NMR", None: t("nicht vergleichbar")}
        if "nmr" in arten:
            meldung = t("NMR-Spektren lassen sich hier nicht vergleichen. Innerhalb einer Reaktion geht es so: ein NMR-Spektrum "
                        "öffnen und in der Liste links mit Strg weitere anklicken.")
        elif None in arten:
            meldung = t("Diese Dateien lassen sich nicht vergleichen: {namen}",
                        namen=", ".join(n for (_, n), a in zip(gewaehlt, arten) if a is None))
        elif len(set(arten)) > 1:
            meldung = t("Bitte nur Messungen derselben Art wählen. Angekreuzt sind: {arten}",
                        arten=", ".join(f"{n} = {namen[a]}" for (_, n), a in zip(gewaehlt, arten)))
        else:
            self.kurz, self.proben = arten[0], gewaehlt
            super().accept()
            return
        QtWidgets.QMessageBox.information(self, self.windowTitle(), meldung)


class Ueberlagerung(QtWidgets.QWidget):
    """Die Seite mit dem Diagramm."""

    def __init__(self, kurz: str, proben: list[tuple[Path, str]]) -> None:
        super().__init__()
        v = self.ansicht = CompareView(SimpleNamespace(add_dialog=None), kurz, {"samples": []})
        v.setParent(self)
        v.hide()  # Probenliste, Einstellungen und Wertetabelle bleiben weg
        v.proposals = dict  # sonst rät die Hinweiszeile zu Knöpfen, die es hier nicht gibt
        for pfad, name in proben:
            # shortcut: bei mehreren Kanälen nur der erste; Kanalwahl, sobald jemand den zweiten Detektor vergleichen will
            try:
                namen = vergleich.spectrum_names(kurz, pfad)
            except (OSError, ValueError):
                namen = []  # ``add`` meldet die unlesbare Datei
            wahl = namen[:1] if kurz == "chrom" else vergleich.preselected(namen)
            da = len(v.samples)
            v.add([pfad], wahl or [""])
            for s in v.samples[da:]:
                voll = f"{name} · {s['spectrum']}" if len(wahl) > 1 else name
                s["name"] = ""  # der eigene vorläufige Name zählt nicht als Dopplung
                s["name"] = v._unique(voll)
        v.rebuild()
        if kurz == "ir":  # Transmission: oben rechts läge die Legende auf der Basislinie
            v.legend.anchor((0, 1), (0, 1), offset=(10, -10))
        self.versetzt = QtWidgets.QCheckBox(t("Versetzt untereinander"))
        self.versetzt.toggled.connect(lambda an: v.offset.setValue(100 if an else 0))
        self.versetzt.setChecked(kurz in ("ir", "raman", "xrd"))  # dort üblich, übereinander verdecken sie sich
        v.info.setWordWrap(True)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(12, 0, 12, 8)
        lay.addWidget(self.versetzt)
        lay.addWidget(v.plot, 1)
        lay.addWidget(v.info)
        lay.addWidget(ui.muted(t("Gezeigt sind die Messdaten selbst, ohne die Bearbeitungen aus der Auswertung. "
                                 "Es wird nichts verändert.")))

    def export_image(self) -> None:
        """Für den Knopf „Bild speichern …“ der Messseite."""
        exportieren(self, self.ansicht.plot.getPlotItem(), t("Vergleich"))


def zeige(seite: Messung, auswahl: Auswahl) -> None:
    """In die Messseite setzen: von dort kommen „Zurück zur Reaktion“, Esc und das Aufräumen."""
    seite.schliesse()
    w = Ueberlagerung(auswahl.kurz, auswahl.proben)
    seite.titel.setText(t("Vergleich: {art}", art=sprache.i18n.tr(vergleich.METHODS[auswahl.kurz])))
    seite.rechts.hide()
    seite.bild.show()
    seite._setze(w)
