"""Seite „Messung“ im Hauptfenster: Spektren mit Auswertung, PDF und Bilder, ohne das Laborjournal zu verlassen.

Die Spektrenansichten sind Bausteine aus dem Peakwerk-Quelltext; ein installiertes Peakwerk wird nicht gebraucht."""

from __future__ import annotations

import functools
import gc
import json
import shutil
from contextlib import contextmanager
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets
from peakwerk import app as peakwerk_app
from peakwerk import ordner, session, tabelle, ui
from peakwerk.app import MODULES, MainWindow, NmrView, sniffed
from peakwerk.nmr import core

from . import auswertung, sprache
from .bericht import BILDER, lade_bild
from .kern import NMR_AUSWERTUNG
from .sprache import t


# Im Laborjournal überflüssig: Dateien öffnet die Reaktion, verglichen wird im großen Programm, andere Reiter gibt es nicht
ABSCHNITTE = {"Vergleich & Bibliothek", "Referenzvergleich", "Überlagerung", "Mit anderer Struktur vergleichen"}  # de
KNOEPFE = {  # de
    "Datei …", "Öffnen …", "IR-Spektrum öffnen …", "Aus Zwischenablage einfügen (Strg+V)", "Massenspektrum öffnen …",  # de
    "UV/Vis-Spektrum öffnen …", "Chromatogramm öffnen …", "TGA/DSC-Messung öffnen …", "Diffraktogramm öffnen …",  # de
    "Emissionsspektrum öffnen …", "Voltammogramm öffnen …", "Abklingkurve öffnen …", "EPR-Spektrum öffnen …",  # de
    "Raman-Spektrum öffnen …", "CD-Spektrum öffnen …", "Struktur öffnen …", "DLS-Messung öffnen …",  # de
    "Referenz abziehen (Differenz)", "Referenz laden …", "MassBank aus Molekül-Reiter", "Referenz entfernen",  # de
    "Zur Kalibriergeraden hinzufügen", "λabs und A(λex) aus UV/Vis-Reiter", "Aus Fluoreszenz übernehmen",  # de
    "Als PXRD-Referenz verwenden"}  # de


def ist_nmr(p: Path) -> bool:
    if p.is_file():
        return core.is_nmr_jcamp(p) or sniffed(p) is NmrView
    # Ordner, in dem auch andere Messungen stecken, zeigt weiterhin die Fundliste
    return (p / "acqus").is_file() or sniffed(p) is NmrView or bool(core.experiments(p)) and ordner.only_nmr(ordner.scan(p))


@functools.cache
def _platzhalter(methode: type) -> type:
    """Leerer Reiter anstelle einer Methode, die diese Messung nicht braucht; alle 17 aufzubauen dauert Sekunden.
    Was eine gespeicherte Auswertung für den Reiter enthält, bleibt beim nächsten Speichern erhalten."""
    class Platzhalter(methode):
        plot = curve = cycle_curve = undo_stack = baseline_undo = res = path = None
        x = ()  # UV/Vis: kein Spektrum da

        def __init__(self) -> None:
            QtWidgets.QWidget.__init__(self)
            self.stand: dict = {}

        def state(self) -> dict:
            return self.stand

        def restore(self, s: dict, *_) -> None:
            self.stand = s

        def _formula(self) -> None:
            """MS: keine Summenformel eingetragen."""

    return Platzhalter


# Tastenkürzel, die hier gelten; die übrigen gehören zu Peakwerks ausgeblendetem Menü und bräuchten alle Reiter
KUERZEL = {"Ctrl+Z", "Ctrl+Y", "Ctrl+Shift+Z", "Ctrl+E", "Ctrl+Shift+B"}


class Auswertung(MainWindow):
    """Messmethoden als eingebettetes Feld, ohne eigene Seitenleiste und Kopfzeile. ``methoden``: nur diese Reiter
    (und NMR, das die übrigen voraussetzen) wirklich aufbauen; ``None`` = alle."""

    def __init__(self, methoden: set[type] | None = None) -> None:
        if methoden is not None:
            peakwerk_app.MODULES = [m if m is NmrView or m in methoden else _platzhalter(m) for m in MODULES]
        # Peakwerk stellte hier sonst die in seinen Einstellungen gemerkte Sprache ein; es gilt die des Laborjournals
        i18n, waehle = sprache.i18n, sprache.i18n.set_language
        i18n.set_language = lambda _: None
        try:
            super().__init__()
        finally:
            peakwerk_app.MODULES, i18n.set_language = MODULES, waehle
        for a in self.actions():
            a.setEnabled(all(k.toString() in KUERZEL for k in a.shortcuts()))
        self.setWindowFlags(QtCore.Qt.WindowType.Widget)
        self.side.hide()
        self.findChild(QtWidgets.QWidget, "header").hide()

    def _connect_views(self) -> None:
        super()._connect_views()
        for v in self.views:  # die Ansichten suchen hierüber ihr Programmfenster; eingebettet wäre das das Journal
            v.window = lambda: self
            self._verschlanke(v)

    @contextmanager
    def session_views(self, index: int):
        """Geladen wird immer in ein frisches Fenster; Peakwerk baute hier alle Reiter ein zweites Mal."""
        yield
        self.tabs.setCurrentIndex(index)
        self.history.reset()

    @staticmethod
    def _verschlanke(v: QtWidgets.QWidget) -> None:
        # Peakwerk zeigt seine Texte im Englischen übersetzt an, teils erst nach dem Aufbau
        abschnitte, knoepfe = (namen | {sprache.i18n.tr(x) for x in namen} for namen in (ABSCHNITTE, KNOEPFE))
        for abschnitt in v.findChildren(ui.Section):
            abschnitt.setHidden(abschnitt.head.text().replace("&&", "&") in abschnitte)
        for knopf in v.findChildren(QtWidgets.QAbstractButton):
            if knopf.text() in knoepfe:
                knopf.hide()
        if hasattr(v, "diff_k"):  # IR: Faktor der abgezogenen Referenz samt Beschriftung
            v.diff_k.hide()
            v.diff_k.parentWidget().layout().labelForField(v.diff_k).hide()
        for kurz in v.findChildren(QtGui.QShortcut):
            if kurz.key().toString() == "Ctrl+V":  # ersetzte die geöffnete Messung durch die Zwischenablage
                kurz.setEnabled(False)

    def _inspector_buttons(self) -> None:
        """Die rechte Leiste schaltet der Knopf über der Messung."""

    def zeige_rechts(self, an: bool) -> None:
        self.right_action.setChecked(an)
        self._show_right(an)

    def eventFilter(self, obj, e) -> bool:
        if e.type() in (QtCore.QEvent.Type.DragEnter, QtCore.QEvent.Type.DragMove, QtCore.QEvent.Type.Drop):
            return False  # Messungen kommen über die Reaktion dazu, sonst lägen sie außerhalb des Journals
        return self.isVisible() and super().eventFilter(obj, e)  # gilt programmweit, soll auf anderen Seiten ruhen


class Messung(QtWidgets.QWidget):
    zurueck = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.inhalt: QtWidgets.QWidget | None = None
        self.datei: Path | None = None  # gespeicherte Auswertung, nur bei Spektren
        self.titel = QtWidgets.QLabel(objectName="paneTitle")
        self.fehler = QtWidgets.QLabel(objectName="notice", wordWrap=True, visible=False)
        self.bild = ui.button(t("Bild speichern …"), lambda: self.inhalt.export_image())
        self.rechts = ui.button(t("Seitenleiste"), lambda: self.inhalt.zeige_rechts(not self.inhalt.right_action.isChecked()),
                                t("Rechte Leiste ein- oder ausblenden: Verarbeitung, Text für den Experimentalteil, Einstellungen"))
        leiste = QtWidgets.QHBoxLayout()
        leiste.setContentsMargins(12, 8, 12, 8)
        leiste.setSpacing(12)
        leiste.addWidget(ui.button(t("← Zurück zur Reaktion"), self.zurueck.emit, primary=True))
        leiste.addWidget(self.titel, 1)
        leiste.addWidget(self.rechts)
        leiste.addWidget(self.bild)
        self.lay = QtWidgets.QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        self.lay.addLayout(leiste)
        self.lay.addWidget(self.fehler)
        self.uhr = QtCore.QTimer(self, interval=5000)
        self.uhr.timeout.connect(self.speichere)

    def oeffne(self, pfad: Path, bezeichnungen: dict[str, str], smiles: str = "") -> bool:
        """``False``, wenn die Zuordnung einer Tabelle abgebrochen wurde. NMR-Messungen der Reaktion öffnen sich gemeinsam;
        ``smiles``: Struktur des Produkts für den Vergleich mit dem Spektrum."""
        self.schliesse()
        self.bezeichnungen = bezeichnungen
        self.titel.setText(" – ".join(x for x in (bezeichnungen.get(pfad.name), pfad.name) if x))
        endung = pfad.suffix.lower()
        for knopf in (self.bild, self.rechts):
            knopf.setVisible(endung not in BILDER | {".pdf"})
        if endung == ".pdf":
            self._setze(self._pdf(pfad))
        elif endung in BILDER:
            self._setze(self._bild(pfad))
        else:
            return self._spektrum(pfad.resolve(), smiles)
        return True

    def _setze(self, w: QtWidgets.QWidget) -> None:
        self.inhalt = w
        self.lay.addWidget(w, 1)
        w.show()

    def _pdf(self, pfad: Path) -> QtWidgets.QWidget:
        from PySide6 import QtPdf, QtPdfWidgets

        w = QtPdfWidgets.QPdfView()
        doc = QtPdf.QPdfDocument(w)
        # aus dem Speicher laden: Qt hielte die Datei sonst offen, und Löschen scheiterte unter Windows
        puffer = QtCore.QBuffer(doc)
        puffer.setData(pfad.read_bytes())
        puffer.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
        doc.load(puffer)
        if doc.error() != QtPdf.QPdfDocument.Error.None_:
            self._melde(t("„{name}“ lässt sich nicht anzeigen (keine lesbare PDF-Datei).", name=pfad.name))
        w.setDocument(doc)
        w.setPageMode(w.PageMode.MultiPage)
        w.setZoomMode(w.ZoomMode.FitToWidth)
        return w

    def _bild(self, pfad: Path) -> QtWidgets.QWidget:
        w = QtWidgets.QScrollArea(alignment=QtCore.Qt.AlignmentFlag.AlignCenter)
        bild = QtWidgets.QLabel()
        foto = lade_bild(pfad, 1600, 1600)
        if foto.isNull():
            self._melde(t("„{name}“ lässt sich nicht anzeigen (keine lesbare Bilddatei).", name=pfad.name))
        bild.setPixmap(QtGui.QPixmap.fromImage(foto))
        w.setWidget(bild)
        return w

    @staticmethod
    def _methoden(pfad: Path, nmr: bool, datei: Path) -> set[type] | None:
        """Reiter, die diese Messung braucht; ``None``, wenn das vorher nicht feststeht (Tabellen, gemischte Ordner)."""
        if not nmr and (pfad.is_dir() or pfad.suffix.lower() in tabelle.SUFFIXES):
            return None
        methoden = {NmrView if nmr else MainWindow._target(None, pfad, None)}
        try:
            d = json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else {}
            return methoden | {MODULES[i] for i, k in session.KEYS.items() if i and (d.get(k) or {}).get("path")}
        except (OSError, ValueError, AttributeError):  # beschädigt, wird gleich gemeldet
            return methoden

    def _spektrum(self, pfad: Path, smiles: str) -> bool:
        experiment = pfad.parents[1]  # …/LJ-001/Daten/<Messung>
        ablage = experiment / "Auswertung"
        nmr = [p for p in sorted(pfad.parent.iterdir()) if ist_nmr(p)] if ist_nmr(pfad) else []
        datei = ablage / (NMR_AUSWERTUNG if nmr else f"{pfad.name}.aprog")
        if nmr and not datei.exists():
            self._fasse_zusammen([ablage / f"{p.name}.aprog" for p in nmr], datei)
        methoden = self._methoden(pfad, bool(nmr), datei)
        w = Auswertung(methoden)
        self._setze(w)
        geladen, fehler = False, []
        if datei.exists():
            try:
                fehler = self._lade(w, datei, experiment)
                geladen = not fehler or bool(w.views[0].sets)
            except Exception as e:  # noqa: BLE001 – beschädigte Auswertung darf die Messung nicht verdecken
                fehler = [str(e)]
            if fehler:
                shutil.copy2(datei, datei.with_suffix(".alt"))
                self._melde(t("Die gespeicherte Auswertung ließ sich nicht ganz laden: {fehler}" if geladen else
                              "Die gespeicherte Auswertung ließ sich nicht ganz laden, die Messung ist neu geöffnet: {fehler}",
                              fehler="; ".join(map(sprache.i18n.tr, fehler))))
            if not geladen:
                datei.unlink()
                w.deleteLater()
                w = Auswertung(methoden)
                self._setze(w)
        if nmr:
            self._zeige_nmr(w, nmr, pfad)
            feld = w.views[0].smiles
            if smiles and not feld.text().strip():  # eine selbst eingetragene Struktur bleibt
                feld.setText(smiles)
                w.views[0]._struct_changed()
        elif not geladen and w.open_path(pfad) is False:
            self.schliesse()
            return False
        w.zeige_rechts(not nmr)
        self.datei = w.session_path = datei
        w.statusBar().clearMessage()  # Hinweis auf Knöpfe, die es hier nicht gibt
        w._saved = w._state()  # erst eine Änderung wird gespeichert
        self.nachtragen = geladen and not fehler and auswertung.fehlt(datei)  # Zeile für den Bericht
        self.uhr.start()
        return True

    def _zeige_nmr(self, w: Auswertung, nmr: list[Path], gewaehlt: Path) -> None:
        """Alle NMR-Messungen der Reaktion in die Liste links, die angeklickte ist ausgewählt."""
        v = w._show(NmrView)
        gehoert = lambda ds, p: ds.spec.path.resolve().is_relative_to(p)  # noqa: E731
        for p in nmr:
            if not any(gehoert(ds, p) for ds in v.sets):
                v.open_path(p)
        auswahl = None
        for i, ds in enumerate(v.sets):
            p = next((p for p in nmr if gehoert(ds, p)), None)
            if p is None or getattr(ds.spec, "derived", False):  # Differenz behält ihren Namen
                continue
            teile = [getattr(ds.spec, "nucleus", None) or ds.spec.kind, self.bezeichnungen.get(p.name) or p.name]
            if ds.spec.path.resolve() != p:  # Probenordner mit mehreren Experimenten
                teile.append(ds.spec.path.name)
            v.list.item(i).setText("  ".join(teile))
            v.list.item(i).setToolTip(str(ds.spec.path))
            if auswahl is None and p == gewaehlt:
                auswahl = i
        if auswahl is not None:
            v.list.setCurrentRow(auswahl, QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        titel = lambda i: i >= 0 and self.titel.setText(v.list.item(i).text())  # noqa: E731
        v.list.currentRowChanged.connect(titel)
        titel(v.list.currentRow())

    @staticmethod
    def _fasse_zusammen(einzeln: list[Path], ziel: Path) -> None:
        """Bis 0.4 hatte jedes NMR-Spektrum seine eigene Auswertung; die alten Dateien bleiben liegen."""
        alle = []
        for f in einzeln:
            try:
                alle.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):  # fehlt oder beschädigt
                continue
        if alle:
            alle[0].update(nmr=[x for d in alle for x in d["nmr"]], nmr_diff=[])
            ziel.write_text(json.dumps(alle[0], ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def _lade(w: Auswertung, datei: Path, experiment: Path) -> list[str]:
        """Auswertung laden. Ist das Journal umgezogen (Backup, anderer Rechner), zeigen ihre Pfade sonst ins Leere;
        inzwischen entfernte NMR-Messungen fallen weg."""
        text = datei.read_text(encoding="utf-8")
        alt = str(Path(json.loads(text)["base"]).parent)
        kern = lambda p: json.dumps(p, ensure_ascii=False)[1:-1]  # noqa: E731 – Schreibweise wie in der Datei
        d = json.loads(text.replace(kern(alt), kern(str(experiment))))
        da = [i for i, x in enumerate(d["nmr"]) if Path(x["path"]).exists()]
        d["nmr"] = [d["nmr"][i] for i in da]
        d["nmr_diff"] = [{**x, "a": da.index(x["a"]), "b": da.index(x["b"])} for x in d.get("nmr_diff") or []
                         if x["a"] in da and x["b"] in da]
        neu = json.dumps(d, ensure_ascii=False, indent=1)
        if neu != text:
            datei.write_text(neu, encoding="utf-8")
        return session.load(w, datei)

    def _melde(self, text: str) -> None:
        self.fehler.setText(text)
        self.fehler.setVisible(bool(text))

    def speichere(self) -> bool:
        """Peaks, Integrale, Zuordnungen … neben den Messdaten ablegen; die Rohdaten bleiben unverändert."""
        if self.datei is None or not (self.inhalt.changed() or self.nachtragen):
            return True
        try:
            self.datei.parent.mkdir(exist_ok=True)
            session.save(self.inhalt, self.datei)
            auswertung.ablegen(self.inhalt, self.datei)
        except (OSError, ValueError, TypeError) as e:
            self._melde(t("Die Auswertung ist noch nicht gespeichert: {fehler}", fehler=e))
            return False
        self.inhalt._saved = self.inhalt._state()
        self.nachtragen = False
        self._melde("")
        return True

    def schliesse(self) -> None:
        self.uhr.stop()
        self._melde("")
        self.datei = None
        if self.inhalt is not None:
            QtWidgets.QApplication.instance().removeEventFilter(self.inhalt)  # sieht sonst bis zum Löschen jedes Ereignis
            self.inhalt.hide()
            self.inhalt.setParent(None)
            self.inhalt.deleteLater()
            self.inhalt = None
            # Reste gleich hier wegräumen: täte Python es irgendwann im programmweiten Ereignisfilter des nächsten Spektrums,
            # könnte der Empfänger des Ereignisses verschwinden (Absturz)
            QtCore.QTimer.singleShot(0, gc.collect)
