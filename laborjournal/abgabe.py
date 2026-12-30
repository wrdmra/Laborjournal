"""„Fertig zum Abgeben?“: je Reaktion eines Projekts, was für die Arbeit noch fehlt (Logik und Leseseite).

Gelesen werden nur die gespeicherten Auswertungen und die Kopfzeilen der Messdateien; Spektren werden nicht geladen."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from PySide6 import QtCore, QtGui, QtSvg, QtWidgets
from peakwerk import ansatz, ui

from . import auswertung, kern
from .sprache import merke, t
from .suche import _mol

Qt = QtCore.Qt

# Zustände einer Zelle; die Anzeigetexte stehen erst bei der Seite
DA, FEHLT, UNKLAR, ROH, UNNOETIG, UNLESBAR = "da", "fehlt", "unklar", "roh", "unnoetig", "unlesbar"
SPALTEN = ("produkt", "ausbeute", "h", "c", "hrms", "ir", "smp", "text")
PFLICHT = tuple(s for s in SPALTEN if s != "ir")  # IR verlangen viele Arbeitskreise nicht

# Messungen, die nicht ausgewertet sind, aber nach Dateiname oder Bezeichnung dazugehören
_HINWEIS = {"h": r"1h[\W_]*nmr|¹h", "c": r"13c[\W_]*nmr|¹³c", "hrms": r"(?<![a-z])(hrms|esi|ms)(?![a-z])|\.mzx?ml$",
            "ir": r"(?<![a-z])(ir|atr)(?![a-z])|\.(spa|dpt)$"}


@dataclass
class Zeile:
    id: str
    unter: str
    name: str
    status: str
    zellen: dict  # Spalte → (Zustand, Wert)
    smiles: list  # Strukturen der Produkte

    @property
    def vollstaendig(self) -> bool:
        return all(self.zellen[s][0] in (DA, UNNOETIG) for s in PFLICHT)


def _kopf(datei: Path, muster: str) -> str:
    with datei.open(errors="replace") as f:
        for _, zeile in zip(range(200), f):  # der Kopf steht vor den Daten
            if m := re.match(muster, zeile):
                return m[1]
    return ""


def kern_des_spektrums(pfad: Path) -> str:
    """„h“, „c“ oder leer (anderer Kern, 2D, DEPT, kein NMR), ohne das Spektrum zu laden."""
    if pfad.is_dir():
        if not (pfad / "acqus").is_file() or (pfad / "acqu2s").exists():
            return ""
        if "dept" in _kopf(pfad / "acqus", r"##\$PULPROG=\s*<([^>]*)>").lower():
            return ""
        kern_ = _kopf(pfad / "acqus", r"##\$NUC1=\s*<([^>]*)>")
    elif pfad.suffix.lower() in (".jdx", ".dx", ".jcamp"):
        kern_ = _kopf(pfad, r"##\.OBSERVE ?NUCLEUS=\s*\^?(\w+)")
    else:
        return ""
    return {"1H": "h", "13C": "c"}.get(kern_, "")


def _rohe_kerne(pfad: Path) -> set[str]:
    if not pfad.is_dir() or (pfad / "acqus").is_file():
        return {kern_des_spektrums(pfad)} - {""}
    ordner = [a.parent for a in [*pfad.glob("*/acqus"), *pfad.glob("*/*/acqus")]]
    return {kern_des_spektrums(o) for o in ordner} - {""}


def _messungen(e: kern.Experiment, dateien: list[Path]) -> dict:
    """Zustand von ¹H, ¹³C, HRMS und IR."""
    da, pdf, roh, kaputt = set(), set(), set(), set()
    hinweise: list[str] = []
    for pfad, _, x in auswertung.nmr_eintraege(dateien, hinweise):
        try:
            k = kern_des_spektrums(pfad)
        except OSError:
            kaputt |= {"h", "c"}
            continue
        # ¹H braucht Multipletts, sonst gibt es keine Zeile für den Experimentalteil
        if k == "h" and x.get("mults") or k == "c" and (x.get("peaks") or x.get("mults")):
            da.add(k)
    if hinweise:
        kaputt |= {"h", "c"}
    for p in dateien:
        try:
            roh |= _rohe_kerne(p)
            titel = f"{e.analysen.get(p.name, '')} {p.name}".lower()
            # ein PDF ist meist der fertige Befund vom Messservice, mehr wird daraus im Programm nicht
            (pdf if p.suffix.lower() == ".pdf" else roh).update(art for art, muster in _HINWEIS.items() if re.search(muster, titel))
        except OSError:
            kaputt |= {"h", "c"}
        datei = p.parents[1] / "Auswertung" / f"{p.name}.aprog"
        if not datei.exists():
            continue
        try:
            a = json.loads(datei.read_text(encoding="utf-8"))
            ms, ir = a.get("ms") or {}, a.get("ir") or {}
            if str(ms.get("found") or "").strip():
                # das m/z übernimmt der MS-Reiter auch von selbst; erst mit Formel und drei Stellen ist es ausgewertet
                fertig = str(ms.get("formula") or "").strip() and re.fullmatch(r"\d+[.,]\d{3,}", str(ms["found"]).strip())
                (da if fertig else roh).add("hrms")
            elif ms.get("path"):
                roh.add("hrms")
            if ir.get("path"):
                (da if ir.get("analysed") else roh).add("ir")
        except (OSError, ValueError, AttributeError):
            kaputt |= {"hrms", "ir"}
    return {art: (DA, "") if art in da else (UNLESBAR, "") if art in kaputt else (DA, "PDF") if art in pdf
            else (ROH if art in roh else FEHLT, "") for art in _HINWEIS}


def _schmelzpunkt(r: kern.Stoff) -> tuple[str, str]:
    if r.schmelzpunkt.strip():
        return DA, r.schmelzpunkt.strip()
    aussehen = r.aussehen.lower()
    if re.search(r"fest|pulver|kristall|nadeln|plättchen|solid|powder|crystal|needle|platelet|flakes", aussehen):  # de
        return FEHLT, ""
    if re.search(r"öl|flüssig|sirup|\boil|liquid|syrup", aussehen):  # de
        return UNNOETIG, ""
    if m := re.match(r"\s*([-−]?\d+(?:,\d+)?)", r.smp_lit):
        return (UNNOETIG, "") if float(m[1].replace("−", "-").replace(",", ".")) <= 25 else (FEHLT, "")
    return UNKLAR, ""


def pruefe(e: kern.Experiment, dateien: list[Path], unter: str = "") -> Zeile:
    # shortcut: NMR, HRMS und IR gelten je Reaktion, nicht je Produkt; trennen, wenn mehrere Produkte vermessen werden
    produkte = [(r, o) for r, o in zip(e.rows, kern.rechne(e.rows).rows) if r.role == kern.PRODUKT]
    zellen = {"produkt": (DA if produkte and all(_mol(r.smiles) is not None for r, _ in produkte) else FEHLT, "")}
    ausbeuten = [o.yield_pct for _, o in produkte]
    zellen["ausbeute"] = ((DA, ", ".join(t("{y} %", y=f"{y:.0f}") for y in ausbeuten))
                          if ausbeuten and None not in ausbeuten else (FEHLT, ""))
    smp = [_schmelzpunkt(r) for r, _ in produkte] or [(UNKLAR, "")]
    schlecht = next((s for z in (FEHLT, UNKLAR) for s in smp if s[0] == z), None)
    werte = ", ".join(w for _, w in smp if w)
    zellen["smp"] = schlecht or ((DA, werte) if werte else (UNNOETIG, ""))
    zellen["text"] = (DA if e.text.strip() else FEHLT, "")
    zellen |= _messungen(e, dateien)
    return Zeile(e.id, unter, kern.anzeigename(e), e.status, zellen, [r.smiles for r, _ in produkte if r.smiles])


def sammle(journal: kern.Journal, reihe: list[tuple[str, kern.Experiment]]) -> tuple[list[Zeile], list[str]]:
    """(Zeilen, fehlgeschlagene Reaktionen). Unlesbares ergibt eine Zeile „nicht lesbar“, nie einen Abbruch."""
    zeilen, fehlgeschlagen = [], []
    for unter, e in reihe:
        if e.status == kern.STATUS[3]:
            fehlgeschlagen.append(e.id)
            continue
        try:
            zeilen.append(pruefe(e, journal.dateien(e), unter))
        except Exception:  # noqa: BLE001 – eine kaputte Reaktion darf die Seite nicht verhindern
            zeilen.append(Zeile(e.id, unter, kern.anzeigename(e), e.status, dict.fromkeys(SPALTEN, (UNLESBAR, "")), []))
    return zeilen, fehlgeschlagen


# ------------------------------------------------------------------ Seite
KOEPFE = (merke("Ansatz"), merke("Produkt"), merke("Ausbeute"), merke("¹H-NMR"), merke("¹³C-NMR"), "HRMS", merke("IR\n(freiwillig)"),
          merke("Schmelz-\npunkt"), merke("Durch-\nführung"))
ANZEIGE = {DA: "✓", FEHLT: merke("✗ fehlt"), UNKLAR: merke("✗ fehlt?"), ROH: merke("✗ nicht\nausgewertet"), UNNOETIG: merke("– flüssig"),
           UNLESBAR: merke("✗ nicht\nlesbar")}
ERKLAERUNG = {
    UNKLAR: merke("Ob das Produkt fest oder flüssig ist, ist nicht bekannt. Bitte Aussehen oder Schmelzpunkt beim Produkt eintragen."),
    ROH: merke("Eine Datei ist da, aber keine gespeicherte Auswertung (NMR: Signale; HRMS: Formel und m/z mit drei Nachkommastellen)."),
    UNLESBAR: merke("Die gespeicherte Datei lässt sich nicht lesen."), UNNOETIG: merke("Flüssiges Produkt, kein Schmelzpunkt nötig.")}
BILD = QtCore.QSize(84, 60)


def molekuelbild(smiles: str) -> QtGui.QPixmap | None:
    teil = ansatz._structure(smiles)
    if teil is None:
        return None
    inhalt, b, h = teil
    r = QtSvg.QSvgRenderer(QtCore.QByteArray(
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{b}' height='{h}' viewBox='0 0 {b} {h}'>{inhalt}</svg>".encode()))
    bild = QtGui.QPixmap(BILD * 2)  # doppelt so fein für hochauflösende Bildschirme
    bild.setDevicePixelRatio(2)
    bild.fill(Qt.GlobalColor.transparent)
    g = QtCore.QSizeF(b, h)
    if b > BILD.width() or h > BILD.height():
        g.scale(QtCore.QSizeF(BILD), Qt.AspectRatioMode.KeepAspectRatio)
    maler = QtGui.QPainter(bild)
    r.render(maler, QtCore.QRectF(QtCore.QPointF((BILD.width() - g.width()) / 2, (BILD.height() - g.height()) / 2), g))
    maler.end()
    return bild


class Seite(QtWidgets.QWidget):
    """Nur zum Lesen; ein Klick auf eine Zeile öffnet die Reaktion."""
    zurueck = QtCore.Signal()
    oeffnen = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.lauf = 0  # nur das Ergebnis des letzten Einsammelns zählt
        self.zeilen: list[Zeile] = []
        self.stand = QtWidgets.QLabel(objectName="abschnitt", wordWrap=True)
        self.ohne = QtWidgets.QLabel(objectName="muted", wordWrap=True, textFormat=QtCore.Qt.TextFormat.PlainText)
        self.nur = QtWidgets.QCheckBox(t("Nur unvollständige zeigen"))
        self.nur.toggled.connect(self._filtere)
        self.tabelle = QtWidgets.QTableWidget(0, len(KOEPFE))
        tab = self.tabelle
        tab.setHorizontalHeaderLabels([t(k) for k in KOEPFE])
        tab.verticalHeader().hide()
        tab.setEditTriggers(tab.EditTrigger.NoEditTriggers)
        tab.setSelectionMode(tab.SelectionMode.NoSelection)
        tab.setVerticalScrollMode(tab.ScrollMode.ScrollPerPixel)
        tab.setIconSize(BILD)
        tab.setCursor(Qt.CursorShape.PointingHandCursor)
        kopf = tab.horizontalHeader()
        kopf.setMinimumSectionSize(62)
        kopf.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        tab.cellClicked.connect(self._klick)
        tab.cellActivated.connect(self._klick)  # Eingabetaste
        lay = QtWidgets.QVBoxLayout(self)
        lay.addLayout(ui.row(ui.button(t("Zurück zur Übersicht"), self.zurueck.emit), self.nur, stretch_last=False))
        lay.addWidget(self.stand)
        lay.addWidget(self.ohne)
        lay.addWidget(tab, 1)

    def lade(self, journal: kern.Journal, reihe: list[tuple[str, kern.Experiment]]) -> None:
        self.lauf += 1
        lauf = self.lauf
        self.zeilen = []
        self.tabelle.setRowCount(0)
        self.ohne.hide()
        self.stand.setText(t("Wird zusammengestellt …"))

        def fertig(ergebnis) -> None:
            if lauf != self.lauf:
                return
            if isinstance(ergebnis, Exception):
                self.stand.setText(t("Die Übersicht ließ sich nicht erstellen: {err}", err=ergebnis))
            else:
                self.zeige(*ergebnis)

        ui.background(self, lambda: sammle(journal, reihe), fertig)

    def zeige(self, zeilen: list[Zeile], fehlgeschlagen: list[str]) -> None:
        self.zeilen = zeilen
        n, voll = len(zeilen), sum(z.vollstaendig for z in zeilen)
        self.stand.setText(t("In diesem Projekt gibt es keine Reaktion zum Abgeben.") if not n
                           else t("{voll} von 1 Reaktion ist vollständig.", voll=voll) if n == 1
                           else t("{voll} von {n} Reaktionen ist vollständig.", voll=voll, n=n) if voll == 1
                           else t("{voll} von {n} Reaktionen sind vollständig.", voll=voll, n=n))
        self.ohne.setText(t("Fehlgeschlagene Reaktionen zählen nicht mit: {liste}.", liste=", ".join(fehlgeschlagen)))
        self.ohne.setVisible(bool(fehlgeschlagen))
        self.tabelle.setRowCount(n)
        for i, z in enumerate(zeilen):
            ansatz_text = "\n".join(filter(None, (z.id, "" if z.status == kern.STATUS[2] else t("Status: {status}", status=t(z.status)), z.name, z.unter)))
            self._zelle(i, 0, ansatz_text).setToolTip(t("{ansatz}\nKlick öffnet die Reaktion", ansatz=ansatz_text))
            for spalte, art in enumerate(SPALTEN, 1):
                zustand, wert = z.zellen[art]
                text = f"✓\n{wert}" if wert else t(ANZEIGE[zustand])
                if art == "ir" and zustand == FEHLT:
                    text = t("– fehlt")
                item = self._zelle(i, spalte, text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setToolTip(t(ERKLAERUNG[zustand]) if zustand in ERKLAERUNG else wert)
                if zustand not in (DA, UNNOETIG) and art != "ir":
                    schrift = item.font()
                    schrift.setBold(True)
                    item.setFont(schrift)
                    item.setBackground(QtGui.QColor("#fbe3c8"))
                    item.setForeground(QtGui.QColor("#000000"))
                if art == "produkt" and z.smiles and (bild := molekuelbild(z.smiles[0])):
                    item.setData(Qt.ItemDataRole.DecorationRole, bild)
                    mehr = len(z.smiles) - 1
                    item.setText(("✓" if zustand == DA else "✗") + (f" +{mehr}" if mehr else ""))
        self.tabelle.resizeRowsToContents()
        self._filtere()

    def _zelle(self, zeile: int, spalte: int, text: str) -> QtWidgets.QTableWidgetItem:
        item = QtWidgets.QTableWidgetItem(text)
        self.tabelle.setItem(zeile, spalte, item)
        return item

    def _filtere(self) -> None:
        for i, z in enumerate(self.zeilen):
            self.tabelle.setRowHidden(i, self.nur.isChecked() and z.vollstaendig)

    def _klick(self, zeile: int, _spalte: int) -> None:
        self.oeffnen.emit(self.zeilen[zeile].id)
