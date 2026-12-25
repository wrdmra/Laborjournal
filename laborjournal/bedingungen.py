"""Messbedingungen: Was Peakwerk nur voreinstellt, steht erst als Tatsache im Text, wenn die Messdatei es nennt oder der Mensch es
eingetragen bzw. bestätigt hat. Unbekanntes fällt aus der Zeile; hängt ein Zahlenwert daran, gibt es noch keine Zeile."""

from __future__ import annotations

import html
import re
from typing import Callable, NamedTuple

from PySide6 import QtCore, QtWidgets
from peakwerk import tabelle, ui

from .sprache import komma, merke, t


class Feld(NamedTuple):
    name: str  # Eingabefeld der Ansicht und Schlüssel in der gespeicherten Auswertung
    text: str
    vorgabe: object  # Peakwerks Voreinstellung; jeder andere Wert kommt vom Menschen oder aus der Datei
    teil: Callable | None = None  # so steht der Wert in der Zeile
    rechnet: Callable = lambda v: False  # geht in Zahlen der Zeile ein
    gefragt: Callable = lambda v: True


LOESUNGSMITTEL = merke("Lösungsmittel")
_solvent = lambda v: v.solvent.currentText().strip()  # noqa: E731
_von_hand = lambda v: not v.solvent.currentData()  # DLS ohne gewähltes Dispersionsmittel  # noqa: E731
_roh = lambda v: v.data.tau is not None  # DLS: aus der Korrelationsfunktion gerechnet  # noqa: E731

FELDER = {
    "UvView": [Feld("solvent", LOESUNGSMITTEL, "MeCN", _solvent, gefragt=lambda v: not v.km.isChecked()),
               Feld("d", merke("Schichtdicke (cm)"), 1.0, rechnet=lambda v: True,
                    gefragt=lambda v: bool(v.conc.value() or v.conc_m.value()))],
    "PlView": [Feld("solvent", LOESUNGSMITTEL, "MeCN", _solvent, rechnet=lambda v: v.phi is not None)],
    "CdView": [Feld("solvent", LOESUNGSMITTEL, "MeCN", _solvent),
               Feld("d", merke("Schichtdicke (cm)"), 1.0, rechnet=lambda v: True, gefragt=lambda v: bool(v.conc.value()))],
    "ThermalView": [Feld("atmosphere", merke("Atmosphäre"), "N2", lambda v: v.atmosphere.currentText().strip(),
                         gefragt=lambda v: v.exp_text().startswith("TGA")),
                    Feld("rate", merke("Heizrate (K/min)"), 10.0, lambda v: f"{v.rate.value():g} K/min",
                         rechnet=lambda v: "ΔH" in v.exp_text())],
    "RamanView": [Feld("laser", merke("Laser (nm)"), "532", lambda v: f"λexc = {v._laser():.0f} nm",
                       rechnet=lambda v: v._from_nm)],
    "DlsView": [Feld("t", merke("Temperatur (°C)"), 25.0, lambda v: f"{v.t.value():.0f} °C", _roh),
                Feld("theta", merke("Streuwinkel (°)"), 173.0, lambda v: f"{v.theta.value():.0f}°", _roh),
                Feld("lam", merke("Wellenlänge (nm)"), 633.0, lambda v: f"{v.lam.value():.0f} nm", _roh),
                Feld("eta", merke("Viskosität (mPa·s)"), 0.8872, rechnet=_roh, gefragt=lambda v: _roh(v) and _von_hand(v)),
                Feld("n", merke("Brechungsindex"), 1.33, rechnet=_roh, gefragt=lambda v: _roh(v) and _von_hand(v))],
    "EprView": [Feld("nu", merke("Mikrowellenfrequenz (GHz)"), 9.4, rechnet=lambda v: True)],
    "XrdView": [Feld("anode", merke("Strahlung"), "Cu Kα", lambda v: v.anode.currentText(), lambda v: v._lam_assumed)],
    "CvView": [Feld("ref_name", merke("Bezugselektrode"), "Fc/Fc⁺", lambda v: f"vs {v.ref_name.currentText().strip()}",
                    gefragt=lambda v: not v.ref.value()),  # eingetragenes E1/2(Fc): der Bezug ist gesetzt
               Feld("rate", merke("Vorschub (mV/s)"), 100.0, lambda v: f"{v.rate.value():g} mV s⁻¹")],
    "ChromView": [Feld("method", merke("Methode"), "HPLC", lambda v: v.method.currentText().strip() or "HPLC")],
    "DecayView": [Feld("unit", merke("Zeiteinheit"), "ns", rechnet=lambda v: True)],
    "MsView": [Feld("method", merke("Ionisation"), "ESI", lambda v: v.method.currentText()),
               Feld("adduct", merke("Ion"), "[M+Na]+", rechnet=lambda v: True)],
}

# Zeilen aus Auswertungen bis 0.14 (ohne Bestätigungsangabe): Schlüssel in der Datei und Voreinstellungen
ALT = {"uv": "UvView", "pl": "PlView", "cd": "CdView", "thermal": "ThermalView", "raman": "RamanView", "dls": "DlsView",
       "epr": "EprView", "xrd": "XrdView", "cv": "CvView", "chrom": "ChromView", "decay": "DecayView", "ms": "MsView"}


def alte_zeile_unsicher(d: dict) -> bool:
    """Ob in den abgelegten Zeilen einer früheren Version eine bloße Voreinstellung stecken kann."""
    return any(st.get("path") and any(st.get(f.name) == f.vorgabe for f in FELDER[art]
                                      if not (art == "DlsView" and f.name in ("eta", "n")) and f.name != "d")
               for key, art in ALT.items() if (st := d.get(key)))


def wert(v, name: str):
    w = getattr(v, name)
    return w.currentText() if isinstance(w, QtWidgets.QComboBox) else w.value()


def _aus_datei(v) -> dict:
    """Was die Messdatei selbst nennt."""
    art, out = type(v).__name__, {}
    try:
        if art == "RamanView":
            from peakwerk.raman import core

            if nm := core.file_laser(v.path):
                out["laser"] = f"{nm:g}"
        elif art == "EprView" and not v._nu_assumed:
            out["nu"] = v.nu.value()
        elif art == "XrdView":
            from peakwerk.xrd import core

            if anode := core.read(v.path, core.ANODES[v.anode.currentText()], v.spectrum or None)[2].get("anode"):
                out["anode"] = anode
        elif art == "DecayView":
            from peakwerk.decay import core

            if einheit := core.file_unit(v.path):
                out["unit"] = einheit
        elif art == "CvView":
            kopf = "\n".join(tabelle.lines(v.path)[:60])
            if m := re.search(r"\bvs\.? *(Fc|Ag/AgCl|SCE|Ag/Ag|NHE)", kopf):
                out["ref_name"] = {"Fc": "Fc/Fc⁺", "Ag/Ag": "Ag/Ag⁺"}.get(m[1], m[1])
    except (OSError, ValueError, KeyError):
        pass  # nicht lesbar heißt unbekannt
    return out


def offen(v) -> list[Feld]:
    """Unbestätigte Bedingungen der Ansicht; leer, solange sie keine Zeile hergibt."""
    if not getattr(v, "path", None) or not v.exp_text():
        return []
    if v.gelesen != v.path:
        v.gelesen, v.datei_werte = v.path, _aus_datei(v)
        for name, x in v.datei_werte.items():  # steht es in der Datei, gehört es auch ins Feld
            f = next(f for f in FELDER[type(v).__name__] if f.name == name)
            if wert(v, name) == f.vorgabe and x != f.vorgabe:
                getattr(v, name).setCurrentText(x)
    return [f for f in FELDER[type(v).__name__]
            if f.gefragt(v) and (x := wert(v, f.name)) == f.vorgabe
            and x != v.datei_werte.get(f.name) and x != v.bestaetigt.get(f.name)]


def berichtszeile(v) -> tuple[str, list[str]]:
    """(Zeile ohne Unbestätigtes, []) oder ("", Bedingungen, ohne die die Zahlen nicht gelten)."""
    fehlt = offen(v)
    if brauche := [f.text for f in fehlt if f.rechnet(v)]:
        return "", brauche
    zeile = v.exp_text()
    for f in fehlt:
        zeile = _ohne(zeile, f.teil(v), type(v).__name__ == "ChromView")
    return zeile, []


def _ohne(zeile: str, teil: str, methode: bool) -> str:
    """Eine Angabe aus der Klammer am Zeilenanfang nehmen (beim Chromatogramm ist die Methode der Zeilenanfang selbst)."""
    if methode:
        return "Chromatogram" + zeile.removeprefix(teil)
    if not (m := re.search(r" \((.*?)\):", zeile)):
        return zeile
    stuecke = re.split(r"(; |, )", m[1])  # Angabe, Trenner, Angabe …
    rest = [(stuecke[i - 1] if i else "", x) for i, x in enumerate(stuecke) if not i % 2 and x != teil]
    klammer = "".join((tr if i else "") + x for i, (tr, x) in enumerate(rest))
    return zeile[:m.start()] + (f" ({klammer})" if klammer else "") + zeile[m.end() - 1:]


def einbauen(v, gemerkt: dict, geaendert: Callable[[], None]) -> None:
    """Die Zeile der Ansicht zeigt nur noch Bekanntes, auch beim Kopieren und im PDF. ``gemerkt``: früher Bestätigtes;
    ``geaendert``: der Mensch hat eine Bedingung angefasst."""
    art = type(v).__name__
    if art not in FELDER:
        return
    name = "line" if art == "MsView" else "exp_line"
    v.exp_text, v.bestaetigt, v.gelesen, v.datei_werte = getattr(v, name), dict(gemerkt), None, {}

    def zeile() -> str:
        text, brauche = berichtszeile(v)
        return t("Noch keine Zeile: bitte Messbedingungen bestätigen ({was}).", was=", ".join(map(t, brauche))) if brauche else text

    setattr(v, name, zeile)

    def angefasst(n: str) -> None:
        v.bestaetigt[n] = wert(v, n)
        neu_rechnen(v)
        geaendert()

    for f in FELDER[art]:
        w = getattr(v, f.name)
        spaeter = lambda *_, n=f.name, w=w: QtCore.QTimer.singleShot(0, w, lambda: angefasst(n))  # noqa: E731
        if isinstance(w, QtWidgets.QComboBox):
            w.activated.connect(spaeter)  # nur durch den Menschen, auch bei Wahl desselben Werts
        if edit := (w.lineEdit() if not isinstance(w, QtWidgets.QComboBox) or w.isEditable() else None):
            edit.textEdited.connect(spaeter)

    if pdf := getattr(v, "write_pdf", None):
        v.write_pdf = lambda pfad: _pdf(v, pdf, pfad)


def _pdf(v, schreibe: Callable, pfad) -> None:
    """Peakwerks PDF listet die Felder auf: Voreinstellungen darin als solche kennzeichnen."""
    if not (fehlt := offen(v)):
        return schreibe(pfad)
    hinweis = t("Nicht bestätigte Voreinstellungen: {was}",
                was=", ".join(f"{t(f.text)} {wert(v, f.name)}" for f in fehlt))
    echt = ui.write_pdf
    ui.write_pdf = lambda p, plot, body, titel: echt(p, plot, f"<p><b>{html.escape(hinweis)}</b></p>{body}", titel)
    try:
        schreibe(pfad)
    finally:
        ui.write_pdf = echt


def neu_rechnen(v) -> None:
    if getattr(v, "path", None):
        (v.calculate if type(v).__name__ == "MsView" else v.analyse)()


class Leiste(QtWidgets.QWidget):
    """Schmale Zeile über der Messung, nur solange etwas unbestätigt ist."""

    uebernommen = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setVisible(False)
        self.ansicht = None
        self.felder: dict[str, QtWidgets.QWidget] = {}
        self.gitter = QtWidgets.QGridLayout(self)
        self.gitter.setContentsMargins(12, 0, 12, 8)
        self.gitter.setHorizontalSpacing(8)

    def zeige(self, v) -> None:
        """Passt die Leiste an die Ansicht an; Eingaben bleiben stehen, solange dieselben Bedingungen offen sind."""
        fehlt = offen(v) if hasattr(v, "exp_text") else []
        if v is self.ansicht and [f.name for f in fehlt] == list(self.felder):
            return
        self.ansicht, self.felder = v, {}
        while self.gitter.count():
            w = self.gitter.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        for spalte in range(self.gitter.columnCount()):
            self.gitter.setColumnStretch(spalte, 0)
        self.setVisible(bool(fehlt))
        if not fehlt:
            return
        self.gitter.addWidget(QtWidgets.QLabel(t("Messbedingungen:"), objectName="paneTitle"), 0, 0)
        for i, f in enumerate(fehlt):  # drei je Zeile, passt auch ins schmale Fenster
            quelle, x = getattr(v, f.name), wert(v, f.name)
            if isinstance(quelle, QtWidgets.QComboBox):
                w = QtWidgets.QComboBox(editable=quelle.isEditable())
                w.addItems([quelle.itemText(j) for j in range(quelle.count())])
                w.setCurrentText(x)
            else:
                w = QtWidgets.QLineEdit(komma(f"{x:g}"))
                w.setMaximumWidth(90)
            self.felder[f.name] = w
            paar = QtWidgets.QWidget()
            lay = QtWidgets.QHBoxLayout(paar)
            lay.setContentsMargins(0, 0, 0, 0)
            name = QtWidgets.QLabel(t(f.text), objectName="muted")
            name.setBuddy(w)
            w.setAccessibleName(t(f.text))
            lay.addWidget(name)
            lay.addWidget(w)
            lay.addStretch()
            self.gitter.addWidget(paar, i // 3, 1 + i % 3)
        self.gitter.addWidget(ui.button(t("Übernehmen"), self.uebernehmen), (len(fehlt) - 1) // 3, 4)
        self.gitter.setColumnStretch(5, 1)

    def uebernehmen(self) -> None:
        v = self.ansicht
        for name, w in self.felder.items():
            text = (w.currentText() if isinstance(w, QtWidgets.QComboBox) else w.text()).strip()
            ziel = getattr(v, name)
            if not text:
                continue  # geleert: bleibt unbekannt
            if isinstance(ziel, QtWidgets.QComboBox):
                ziel.setCurrentText(text)
            else:
                try:
                    ziel.setValue(float(text.replace(",", ".")))
                except ValueError:
                    continue  # keine Zahl
            v.bestaetigt[name] = wert(v, name)
        neu_rechnen(v)
        self.uebernommen.emit()
