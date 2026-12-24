"""Stoffdaten von PubChem: Dichte, Schmelzpunkt, Siedepunkt, CAS-Nummer.

``hole`` fragt ab (höchstens fünf Anfragen je Stoff, danach 30 Tage aus dem Zwischenspeicher), ``automatisch``
sagt, was ohne Rückfrage eingetragen werden darf, ``Uebernahme`` lässt den Menschen wählen. Gesendet werden nur
InChIKey, CID, CAS-Nummer oder Stoffname."""

from __future__ import annotations

import hashlib
import json
import re
import statistics
import time
import urllib.parse
from dataclasses import asdict
from pathlib import Path

from PySide6 import QtWidgets

from peakwerk.mol import core as mol
from peakwerk.mol import pubchem

from . import kern, sprache
from .sprache import t

ABSCHNITTE = ("density", "melting_point", "boiling_point")
_FAKTOR = {"g/cucm": 1, "g/ml": 1, "g/cm³": 1, "g/cm3": 1, "g/cc": 1,
           "kg/m³": .001, "kg/m3": .001, "kg/cum": .001, "g/l": .001, "kg/l": 1}


class Unbekannt(LookupError):
    """PubChem kennt den Stoff nicht eindeutig; die Meldung ist für die Oberfläche."""


# ------------------------------------------------------------------ Abruf
def _frage(s: kern.Stoff) -> tuple[str, str]:
    """Womit gesucht wird. Eine Struktur geht vor CAS und Name, sonst kämen Daten eines anderen Stoffs zurück."""
    if s.cid:
        return "cid", str(s.cid)
    if s.smiles.strip():
        try:
            return "inchikey", mol.parse_local(s.smiles, "smiles").inchikey
        except ValueError:
            raise Unbekannt(t("Die Struktur (SMILES) ist nicht lesbar.")) from None
    if mol.cas_valid(s.cas.strip()):
        return "cas", s.cas.strip()
    if s.name.strip():
        return "name", s.name.strip()
    raise Unbekannt(t("Dafür braucht es eine Struktur, eine CAS-Nummer oder einen Namen."))


def _cid(art: str, frage: str, fetch) -> int:
    if art == "cid":
        return int(frage)
    try:
        url = mol.PUG.format(ns="inchikey" if art == "inchikey" else "name", q=urllib.parse.quote(frage, safe=""))
        treffer = mol._properties(fetch(url))
    except LookupError:
        treffer = []
    if treffer and (art == "inchikey" or len(treffer) == 1):
        return int(treffer[0]["CID"])
    if not treffer and art == "name":
        try:  # PubChem kennt „Essigsäure“ nicht
            if cid := kern.deutsch_cid(frage, fetch):
                return cid
        except (LookupError, ValueError, KeyError, TypeError):
            pass
    raise Unbekannt(t("PubChem kennt diesen Stoff nicht eindeutig. Mit Struktur oder CAS-Nummer klappt es eher."))


def _cactus_cas(s: kern.Stoff, fetch) -> list[str]:
    try:
        return [x for x in kern.cactus(s, "cas", fetch) if mol.cas_valid(x)]
    except ConnectionError:
        return []  # nur eine Ergänzung


def _nirgends(s: kern.Stoff, fetch) -> str:
    """Meldung, wenn PubChem die Struktur nicht führt und CACTUS keine CAS-Nummer lieferte."""
    try:
        if kern.cactus(s, "iupac_name", fetch):
            return t("PubChem und CACTUS wurden durchsucht: PubChem führt diese Struktur nicht, CACTUS kennt sie, nennt aber keine "
                     "CAS-Nummer. Die Stoffdaten bitte selbst eintragen.")
    except ConnectionError:
        return t("PubChem führt diese Struktur nicht, und CACTUS antwortet gerade nicht. Bitte später noch einmal versuchen.")
    return t("PubChem und CACTUS wurden durchsucht: Diese Struktur steht in keinem der beiden Verzeichnisse. Name und Stoffdaten "
             "bitte selbst eintragen; Summenformel und Molmasse kommen aus der Struktur.")


def hole(s: kern.Stoff, fetch, cache: Path | None = None) -> dict:
    """``{"cid", "cas": [...], "density": [Entry], "melting_point": …, "boiling_point": …}``.
    Fehlt die CAS-Nummer bei PubChem, kommt sie von CACTUS (dann ``"cactus": True``). ``Unbekannt``: nicht gefunden; ``ConnectionError``: kein Netz."""
    art, frage = _frage(s)
    datei = cache / (hashlib.sha1(f"lj:{art}:{frage}".encode()).hexdigest()[:16] + ".json") if cache else None
    if datei and datei.is_file() and time.time() - datei.stat().st_mtime < pubchem.MAX_AGE_DAYS * 86400:
        try:
            d = json.loads(datei.read_text(encoding="utf-8"))
            return {**d, **{k: [pubchem.Entry(**e) for e in d[k]] for k in ABSCHNITTE}}
        except (OSError, ValueError, TypeError, KeyError):
            pass  # beschädigt: neu abrufen
    try:
        cid = _cid(art, frage, fetch)
    except Unbekannt:
        if cas := _cactus_cas(s, fetch):
            return {"cid": None, "cas": cas, "cactus": True, **{k: [] for k in ABSCHNITTE}}
        if art == "inchikey":
            raise Unbekannt(_nirgends(s, fetch)) from None
        raise
    d = {"cid": cid, "cas": []}
    try:
        infos = json.loads(fetch(mol.SYNONYMS.format(cids=cid)))["InformationList"]["Information"]
        d["cas"] = list(dict.fromkeys(x for i in infos for x in i.get("Synonym", []) if mol.cas_valid(x)))
    except (LookupError, ValueError, KeyError, TypeError):
        pass
    if not d["cas"] and (cas := _cactus_cas(s, fetch)):
        d["cas"], d["cactus"] = cas, True
    for k in ABSCHNITTE:
        rec = pubchem._get(fetch, cid, pubchem.HEADINGS[k])
        d[k] = pubchem._entries(rec, k) if rec else []
    if datei:
        try:
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_text(json.dumps({**d, **{k: [asdict(e) for e in d[k]] for k in ABSCHNITTE}}), encoding="utf-8")
        except OSError:
            pass  # ohne Zwischenspeicher weiter
    return d


# ------------------------------------------------------------------ Auswerten
def _zahl(x: float) -> str:
    return f"{x:.4g}".replace(".", ",")


def lies_dichte(text: str) -> tuple[float, float | None] | None:
    """PubChem-Freitext → (g/mL, Temperatur in °C oder ``None``). Viele Quellen lassen die Einheit weg (relative Dichte)."""
    t = re.sub(r"(?<=\d),(?=\d)", ".", text.replace("−", "-").replace("\u00a0", " "))
    if re.search(r"vapou?r|\bair\b|bulk|solution|aqueous|boiling|melting|b\.p\.|%", t, re.I):
        return None
    if m := re.search(r"(?<![\w.])(\d+(?:\.\d+)?)\s*((?:g|kg)\s*/\s*(?:cu\s*cm|cu\s*m|ml|cm³|cm3|cc|l|m³|m3))(?![a-z])", t, re.I):
        wert = float(m[1]) * _FAKTOR.get(m[2].lower().replace(" ", ""), 0)
    else:
        m = re.match(r"\s*(?:(?:relative density|specific gravity|density)[^:]*:\s*|d\s*\d+(?:\.\d+)?\s*/\s*\d+\s+)?(\d\.\d+)(?=\s*(?:$|at\b|@|\(|,|;|- [A-Z]))", t, re.I)
        wert = float(m[1]) if m and 0.4 <= float(m[1]) <= 3.6 else 0
    if not wert:
        return None
    temperatur = None
    if k := re.search(r"(\d\d(?:\.\d+)?)\s*(?:[°º˚]\s*[CF])?\s*/\s*(?:4|15|20|25)(?:\.0)?(?!\d)", t):  # „20/4“: Stoff bei 20 °C
        temperatur = float(k[1])
    elif k := re.search(r"(?<![\w.])(-?\d+(?:\.\d+)?)\s*(?:[°º˚]\s*|deg\.?\s*)?([CFK])\b", t):
        v = float(k[1])
        temperatur = {"C": v, "F": (v - 32) * 5 / 9, "K": v - 273.15}[k[2]]
    return wert, temperatur


def dichten(d: dict) -> list[tuple[float, float | None, pubchem.Entry]]:
    return [(*w, e) for e in d["density"] if (w := lies_dichte(e.text))]


def _mitte(liste: list, wert):
    """Der Eintrag, der dem Median am nächsten liegt: ein echter Wert mit Quelle."""
    median = statistics.median(wert(x) for x in liste)
    return min(liste, key=lambda x: abs(wert(x) - median))


def _raumdichte(d: dict):
    """Dichte bei Raumtemperatur, sonst ohne Temperaturangabe; ``None``, wenn die Angaben sich widersprechen."""
    alle = dichten(d)
    wahl = [x for x in alle if x[1] is not None and 15 <= x[1] <= 30] or [x for x in alle if x[1] is None]
    if not wahl or max(x[0] for x in wahl) - min(x[0] for x in wahl) > 0.02:
        return None
    return _mitte(wahl, lambda x: x[0])


def _temperaturwert(d: dict, k: str) -> float | None:
    """Median in °C, möglichst aus Angaben bei Normaldruck."""
    es = [e for e in d[k] if e.value is not None]
    es = [e for e in es if e.normal] or es
    return statistics.median(e.value for e in es) if es else None


def fluessig(d: dict) -> bool:
    """Nur mit beiden Angaben sicher: kein Feststoff (Smp. bis 25 °C) und kein Gas (Sdp. ab 20 °C)."""
    smp, sdp = _temperaturwert(d, "melting_point"), _temperaturwert(d, "boiling_point")
    return (smp is not None and sdp is not None and smp <= 25 and sdp >= 20
            and not any(e.sublimes for e in d["melting_point"] + d["boiling_point"]))


def temperaturtext(e: pubchem.Entry) -> str:
    """So wird gespeichert, in jeder Programmsprache deutsch; fürs Fenster ``_anzeige``."""
    lo, hi = _zahl(round(e.low, 1)), _zahl(round(e.high, 1))
    text = f"{lo} °C" if lo == hi else f"{lo}{' bis ' if e.low < 0 else '–'}{hi} °C"
    if e.reduced:
        text += f" ({_zahl(round(e.pressure_mmhg * 1.33322, 1))} mbar)"
    return text + (" (Zers.)" if e.decomposes else "")  # de


def _anzeige(text: str) -> str:
    """Gespeicherter Temperaturtext für die Auswahlliste: englisch „-114.8 to -114 °C (dec.)“."""
    if not sprache.deutsch():
        text = text.replace(" bis ", " to ").replace("(Zers.)", "(dec.)")  # de
    return kern.dezimal(text)


def _herkunft(wert: float, temperatur: float | None, e: pubchem.Entry) -> str:
    bei = "Temperatur nicht genannt" if temperatur is None else f"bei {_zahl(round(temperatur, 1))} °C"  # de, gespeichert
    return f"PubChem: {_zahl(wert)} g/mL, {bei} – {e.text} ({e.source})"


def _bester(d: dict, k: str) -> pubchem.Entry | None:
    es = [e for e in d[k] if e.normal]
    return _mitte(es, lambda e: e.value) if es else None


def automatisch(s: kern.Stoff, d: dict) -> dict:
    """Was ohne Rückfrage in leere Felder darf. ``schmelzpunkt`` (eigene Messung am Produkt) gehört nie dazu."""
    neu = {}
    if not s.cas and len(d["cas"]) == 1:
        neu["cas"] = d["cas"][0]
    for feld, k in (("smp_lit", "melting_point"), ("siedepunkt", "boiling_point")):
        if not getattr(s, feld) and (e := _bester(d, k)):
            neu[feld] = temperaturtext(e)
    # bei Lösungen wäre ``density`` die Dichte der Lösung
    if s.density is None and s.conc is None and fluessig(d) and (w := _raumdichte(d)):
        neu["density"], neu["density_source"] = w[0], _herkunft(*w)
    return neu


# ------------------------------------------------------------------ Auswahl durch den Menschen
class Uebernahme(QtWidgets.QDialog):
    """Je Angabe eine Auswahlliste. Ist schon etwas eingetragen, steht sie auf „behalten“."""

    def __init__(self, parent, d: dict, jetzt: dict[str, str], loesung: bool) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Angaben von PubChem"))
        self.felder: dict[str, QtWidgets.QComboBox] = {}
        self.herkunft = {}  # Dichtewert → Quellenangabe
        form = QtWidgets.QFormLayout()
        dichte = []
        if not loesung:
            raum = _raumdichte(d) if fluessig(d) else None
            for w, grad, e in dichten(d):
                bei = t("Temperatur nicht genannt") if grad is None else kern.dezimal(f"{_zahl(round(grad, 1))} °C")
                dichte.append((f"{kern.dezimal(_zahl(w))} g/mL ({bei}) – {e.text} ({e.source})", (w, _herkunft(w, grad, e)),
                               bool(raum) and e is raum[2]))
        self._zeile(form, "density", t("Dichte"), dichte, jetzt)
        for feld, k, titel in (("smp_lit", "melting_point", t("Schmelzpunkt")), ("siedepunkt", "boiling_point", t("Siedepunkt"))):
            beste = _bester(d, k)
            self._zeile(form, feld, titel, [(f"{_anzeige(temperaturtext(e))} – {e.text} ({e.source})", temperaturtext(e), e is beste)
                                            for e in d[k] if e.value is not None], jetzt)
        self._zeile(form, "cas", t("CAS-Nummer (von CACTUS)") if d.get("cactus") else t("CAS-Nummer"), [(c, c, i == 0) for i, c in enumerate(d["cas"])], jetzt)
        self.leer = not self.felder
        box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                         | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText(t("Übernehmen"))
        box.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText(t("Abbrechen"))
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay = QtWidgets.QVBoxLayout(self)
        hinweis = QtWidgets.QLabel(t("Literaturwerte aus PubChem. Bei der Dichte die Temperatur beachten."), objectName="muted")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        if loesung:
            l2 = QtWidgets.QLabel(t("Lösung: Hier zählt die Dichte der Lösung, die PubChem nicht kennt."), objectName="muted")
            l2.setWordWrap(True)
            lay.addWidget(l2)
        lay.addLayout(form)
        lay.addWidget(box)
        self.setMinimumWidth(620)

    def _zeile(self, form, feld: str, titel: str, angebote: list, jetzt: dict) -> None:
        if not angebote:
            return
        liste = QtWidgets.QComboBox()
        liste.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        liste.setMinimumContentsLength(40)
        liste.addItem(t("behalten: {wert}", wert=_anzeige(jetzt[feld])) if jetzt.get(feld) else t("nicht übernehmen"), None)
        for text, wert, vorschlag in angebote:
            liste.addItem(text, wert)
            liste.setItemData(liste.count() - 1, text, 3)  # ganzer Text beim Zeigen mit der Maus (ToolTipRole)
            if vorschlag and not jetzt.get(feld) and not liste.currentIndex():
                liste.setCurrentIndex(liste.count() - 1)
        self.felder[feld] = liste
        form.addRow(titel, liste)

    def wahl(self) -> dict:
        """Nur was übernommen werden soll."""
        return {f: c.currentData() for f, c in self.felder.items() if c.currentData() is not None}
