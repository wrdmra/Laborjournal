"""Suche nach Eigenschaften (ohne Oberfläche): Ausbeute, Umsatz, Stoff, Element, Temperatur, Datum. Dialog: ``filterdialog.py``."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache

from peakwerk.elemente import SYMBOLS
from peakwerk.ms.core import parse_formula

from . import kern, suche
from .kern import Experiment, Stoff


@dataclass
class Kriterien:
    """Alle Angaben freiwillig und mit UND verknüpft; ``rolle`` leer = egal."""
    ausbeute_von: float | None = None
    ausbeute_bis: float | None = None
    umsatz_von: float | None = None
    umsatz_bis: float | None = None
    stoff: str = ""
    stoff_rolle: str = ""
    element: str = ""
    element_rolle: str = ""
    temp_von: float | None = None
    temp_bis: float | None = None
    datum_von: date | None = None
    datum_bis: date | None = None


def lies_zahl(text: str) -> float | None:
    """„70“, „70,5 %“, „-78 °C“ → Zahl; leer = ``None``."""
    t = text.strip().replace("−", "-").removesuffix("%").removesuffix("°C").strip()
    if not t:
        return None
    if not re.fullmatch(r"[+-]?(\d+([.,]\d*)?|[.,]\d+)", t):
        raise ValueError(f"„{text.strip()}“ ist keine Zahl.")
    return float(t.replace(",", "."))


def lies_datum(text: str) -> date | None:
    t = text.strip()
    if not t:
        return None
    for muster in ("%d.%m.%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(t, muster).date()
        except ValueError:
            pass
    raise ValueError(f"„{t}“ ist kein Datum (TT.MM.JJJJ).")


def lies_element(text: str) -> str:
    t = text.strip().capitalize()
    if t and t not in SYMBOLS:
        raise ValueError(f"„{text.strip()}“ ist kein Elementsymbol (z. B. Pd, B, F).")
    return t


# ------------------------------------------------------------------ Temperatur aus Freitext
_TEMP = re.compile(r"(?P<rt>\b(?:RT\b|r\.\s?t\.|Raumtemp(?:eratur|\.)?))"
                   r"|(?<![\w.,])(?P<zahl>[+-]?\d+(?:[.,]\d+)?)(?P<einheit>\s*(?:°\s*C?|C\b))?", re.IGNORECASE)
_BIS = r"\s*(?:-|–|—|bis|to|…|\.\.\.?)\s*"
_DANN = r"\s*(?:→|⇒|->|=>|auf)\s*"


@lru_cache(maxsize=None)
def temperaturen(text: str) -> tuple[tuple[float, float], ...]:
    """Alle genannten Temperaturen in °C als Bereiche: „-78 °C → RT“ → ``((-78, -78), (20, 25))``. Zahlen ohne °C zählen
    nur, wenn sie allein stehen oder mit einer Temperatur verbunden sind („-78 → RT“, nicht „2 h“). Unlesbares ergibt nichts."""
    t = text.replace("−", "-").replace("℃", "°C").replace("º", "°").replace("˚", "°")
    funde = []  # [lo, hi, sicher eine Temperatur, Text davor]
    ende = 0
    for m in _TEMP.finditer(t):
        davor = t[ende:m.start()]
        ende = m.end()
        if m["rt"]:
            funde.append([20.0, 25.0, True, davor])
            continue
        zahl = m["zahl"]
        if funde and not davor.strip() and zahl.startswith("-"):  # „60-70“: Bindestrich, kein Minus
            davor, zahl = "-", zahl[1:]
        wert = float(zahl.replace(",", "."))
        funde.append([wert, wert, m["einheit"] is not None, davor])
    for reihe in (funde, funde[::-1]):  # Sicherheit auf verbundene Nachbarn übertragen, in beide Richtungen
        for a, b in zip(reihe, reihe[1:]):
            verbindung = (b if reihe is funde else a)[3]
            if a[2] and (re.fullmatch(_BIS, verbindung) or re.fullmatch(_DANN, verbindung)):
                b[2] = True
    if len(funde) == 1 and not funde[0][3].strip() and not t[ende:].strip():
        funde[0][2] = True  # nur eine Zahl im Feld
    elif len(funde) == 2 and not funde[0][3].strip() and not t[ende:].strip() and re.fullmatch(_BIS, funde[1][3]):
        funde[0][2] = funde[1][2] = True  # „60-70“
    out = []
    for lo, hi, sicher, davor in funde:
        if not sicher:
            continue
        if out and re.fullmatch(_BIS, davor):
            out[-1] = (min(out[-1][0], lo, hi), max(out[-1][1], lo, hi))
        else:
            out.append((lo, hi))
    return tuple(out)


# ------------------------------------------------------------------ Stoffe und Elemente
@lru_cache(maxsize=None)
def _zaehle(formel: str) -> dict[str, int] | None:
    try:
        return parse_formula(formel)
    except ValueError:
        return None


@lru_cache(maxsize=None)
def _elemente(formel: str, smiles: str) -> frozenset[str]:
    # shortcut: Stoffe ohne Formel und Struktur haben keine Elemente, das Lösungsmittel einer Lösung zählt nicht mit;
    # Kürzel wie „OAc“ liefern ohne Struktur kein C und H
    if formel.strip():
        return frozenset(re.findall(r"[A-Z][a-z]?", formel))  # „Pd“ und „Cl“ bleiben ganze Zeichen
    if (m := suche._mol(smiles)) is None:
        return frozenset()
    return frozenset(a.GetSymbol() for a in m.GetAtoms()) | ({"H"} if any(a.GetTotalNumHs() for a in m.GetAtoms()) else set())


def _stoffpruefung(frage: str) -> Callable[[Stoff], bool]:
    """Bekannte Lösungsmittel („DCM“, „Ethanol“) nur als genau dieser Stoff – sonst fände „Ethanol“ auch Methanol;
    alles andere als Teil des Namens, als CAS-Nummer oder Summenformel. Die zweite Prüfung gilt dem Lösungsmittel einer Lösung."""
    q = frage.strip().casefold()
    for v in kern.VORAUSWAHL:
        namen = {n.strip().casefold() for n in (v.name, *kern.WEITERE_NAMEN[v.smiles or v.name].split(",")) if n.strip()}
        if q in namen:
            kanon = suche._kanon(v.smiles, False)
            return lambda s: (s.name.strip().casefold() in namen or bool(v.cas) and s.cas == v.cas
                              or bool(kanon) and suche._kanon(s.smiles, False) == kanon or s.solvent.strip().casefold() in namen)
    formel = _zaehle(frage.strip())
    return lambda s: (q in s.name.casefold() or q == s.cas or q == s.formula.replace(" ", "").casefold() or q in s.solvent.casefold()
                      or formel is not None and _zaehle(s.formula) == formel)


# ------------------------------------------------------------------ Prüfen
def _im_bereich(wert: float, von: float | None, bis: float | None) -> bool:
    return (von is None or wert >= von) and (bis is None or wert <= bis)


def pruefung(k: Kriterien) -> Callable[[Experiment], bool]:
    """Die Prüfung für eine Reaktion; billige Kriterien zuerst, die Ansatzrechnung nur bei einer Ausbeutegrenze."""
    tests: list[Callable[[Experiment], bool]] = []
    if k.datum_von or k.datum_bis:
        von, bis = (k.datum_von or date.min).isoformat(), (k.datum_bis or date.max).isoformat()
        tests.append(lambda e: von <= e.angelegt[:10] <= bis)
    if k.umsatz_von is not None or k.umsatz_bis is not None:
        # gerundet wie angezeigt: was als „70 %“ dasteht, gehört zu „ab 70“
        tests.append(lambda e: e.nmr_umsatz is not None and _im_bereich(round(e.nmr_umsatz.umsatz), k.umsatz_von, k.umsatz_bis))
    if k.temp_von is not None or k.temp_bis is not None:
        # shortcut: nur das Feld „Temperatur“, nicht die Zeitschritte
        tests.append(lambda e: any((k.temp_von is None or hi >= k.temp_von) and (k.temp_bis is None or lo <= k.temp_bis)
                                   for lo, hi in temperaturen(e.temperatur)))
    if k.element:
        tests.append(lambda e: any(k.element in _elemente(s.formula, s.smiles)
                                   for s in e.rows if k.element_rolle in ("", s.role)))
    if k.stoff.strip():
        stoff = _stoffpruefung(k.stoff)
        # bei „Lösungsmittel“ zählt auch das, worin eine Lösung angesetzt ist
        tests.append(lambda e: any(stoff(s) for s in e.rows if k.stoff_rolle in ("", s.role)) or (
            k.stoff_rolle == kern.LOESUNGSMITTEL
            and any(s.solvent and stoff(Stoff(role=kern.LOESUNGSMITTEL, name=s.solvent)) for s in e.rows)))
    if k.ausbeute_von is not None or k.ausbeute_bis is not None:
        tests.append(lambda e: any(s.role == kern.PRODUKT and s.value is not None for s in e.rows) and any(
            s.role == kern.PRODUKT and o.yield_pct is not None and _im_bereich(round(o.yield_pct), k.ausbeute_von, k.ausbeute_bis)
            for s, o in zip(e.rows, kern.rechne(e.rows).rows)))
    return lambda e: all(t(e) for t in tests)


# ------------------------------------------------------------------ in Worten
def zahltext(wert: float | None) -> str:
    return "" if wert is None else f"{wert:g}".replace(".", ",")


def _bereich(was: str, von: str, bis: str, einheit: str = "") -> str:
    if von and bis:
        return f"{was} {von} bis {bis}{einheit}"
    return f"{was} ab {von}{einheit}" if von else f"{was} bis {bis}{einheit}"


def worte(k: Kriterien) -> list[str]:
    """Je gesetztem Kriterium ein Stück Text für den Filterhinweis."""
    out = []
    for was, von, bis, einheit in (("Ausbeute", k.ausbeute_von, k.ausbeute_bis, "\u00a0%"), ("NMR-Umsatz", k.umsatz_von, k.umsatz_bis, "\u00a0%"),
                                   ("Temperatur", k.temp_von, k.temp_bis, "\u00a0°C")):
        if von is not None or bis is not None:
            out.append(_bereich(was, zahltext(von), zahltext(bis), einheit))
    for was, wert, rolle in (("Stoff", k.stoff.strip(), k.stoff_rolle), ("Element", k.element, k.element_rolle)):
        if wert:
            out.append(f"{was} „{wert}“ ({rolle})" if rolle else f"{was} „{wert}“")
    if k.datum_von or k.datum_bis:
        out.append(_bereich("angelegt", *(f"{d:%d.%m.%Y}" if d else "" for d in (k.datum_von, k.datum_bis))))
    return out
