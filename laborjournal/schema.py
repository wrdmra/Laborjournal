"""Reaktionsschema als SVG. Wie ``ansatz.scheme_svg``, bricht aber lange Namen um, damit die Strukturen lesbar groß bleiben."""

from __future__ import annotations

import re

from peakwerk import ansatz
from peakwerk.ansatz import BOND, FONT, _structure, _text

from . import sprache
from .sprache import t

NAME, PFEIL = 190, 260  # Zielbreiten für Namen unter Strukturen und Text am Pfeil
ZEILE = FONT + 5


def _width(text: str, groesse: float = FONT) -> float:
    return 0.53 * groesse * len(text)  # shortcut: geschätzt für Arial, echte Schriftmaße erst, wenn sich Texte überlappen


def eq_text(row, eq: float) -> str:
    """Wie ``ansatz.eq_text``, im Englischen aber „equiv“ wie in ACS-Arbeiten."""
    text = ansatz.eq_text(row, eq, sprache.deutsch())
    return f"{text[:-3]} equiv" if not sprache.deutsch() and text.endswith(" eq") else text


def umbrich(text: str, breite: float, groesse: float) -> list[str]:
    """Umbruch an Leerzeichen, hinter Bindestrichen und schließenden Klammern; ein längeres Stück bleibt ganz."""
    zeilen = [""]
    for stueck in re.findall(r"[^ \-)\]]*(?:[\-)\]]+| +|$)", text):
        if zeilen[-1] and _width((zeilen[-1] + stueck).strip(), groesse) > breite:
            zeilen.append("")
        zeilen[-1] += stueck
    return [z.strip() for z in zeilen]


def svg(rows: list, res: ansatz.Result, temperatur: str = "", zeit: str = "", nummern: list[str] | None = None) -> str:
    """Edukte → Produkte, Reagenzien und Katalysatoren über, Lösungsmittel und Bedingungen unter dem Pfeil.
    ``nummern`` (je Zeile, leer = keine) stehen fett unter der Struktur, bei Stoffen am Pfeil in Klammern."""
    ueber, mittel, seiten = [], [], ([], [])
    for r, o, nr in zip(rows, res.rows, nummern or [""] * len(rows)):
        name = sprache.label(r) + (f" ({nr})" if nr else "")
        if r.role in (ansatz.REAGENZ, ansatz.KATALYSATOR):
            menge = f"({eq_text(r, o.eq)})".replace(" ", "\u00a0") if o.eq is not None else ""
            ueber += umbrich(f"{name} {menge}".strip(), PFEIL, FONT)
        elif r.role == ansatz.LOESUNGSMITTEL:
            mittel.append(name)
        else:
            bild = _structure(r.smiles)
            b, h = (bild[1], bild[2]) if bild else (0, BOND)
            text = umbrich(sprache.label(r), max(NAME, b), FONT - 1)
            text += [nr] if nr else []
            platz = max(b, *(_width(t, FONT - 1) for t in text)) + 12
            seiten[r.role == ansatz.PRODUKT].append((bild, b, h, text, f"{r.nu:g}" if r.nu not in (0, 1) else "", platz, bool(nr)))
    if not any(seiten):
        raise ValueError(t("Für das Schema braucht es mindestens ein Edukt oder Produkt."))
    unter = umbrich(", ".join(mittel), PFEIL, FONT) if mittel else []
    bedingungen = ", ".join(x for x in (temperatur.strip(), zeit.strip()) if x)
    if not sprache.deutsch():
        bedingungen = re.sub(r"(?<=\d),(?=\d)", ".", bedingungen)
    unter += [bedingungen] if bedingungen else []

    alle = seiten[0] + seiten[1]
    oben = max(BOND, *(s[2] for s in alle)) / 2
    pfeil = max([110.0, *(_width(t, FONT) + 30 for t in ueber + unter)])
    mitte = max(oben, len(ueber) * ZEILE + 8) + 10
    hoehe = mitte + max(oben + 8 + ZEILE * max(len(s[3]) for s in alle), len(unter) * ZEILE + 14) + 10
    teile, x = [], 12.0

    def seite(stoffe) -> None:
        nonlocal x
        for k, (bild, b, h, text, nu, platz, fett) in enumerate(stoffe):
            if k:
                teile.append(_text(x + 14, mitte + 6, "+", 22))
                x += 28
            if nu:
                teile.append(_text(x + 8, mitte + 6, nu, 18))
                x += _width(nu, 18) + 8
            if bild:
                teile.append(f"<g transform='translate({x + (platz - b) / 2:.1f},{mitte - h / 2:.1f})'>{bild[0]}</g>")
            y = mitte + oben + ZEILE if bild else mitte + 5 - (len(text) - 1) * ZEILE / 2
            zeilen = [_text(x + platz / 2, y + i * ZEILE, t, FONT - 1) for i, t in enumerate(text)]
            if fett:  # die letzte Zeile ist die Stoffnummer
                zeilen[-1] = zeilen[-1].replace("<text ", "<text font-weight='bold' ")
            teile.extend(zeilen)
            x += platz

    seite(seiten[0])
    x += 14
    teile.append(f"<path d='M {x:.1f},{mitte:.1f} L {x + pfeil - 9:.1f},{mitte:.1f}' stroke='#000000' stroke-width='1.8' fill='none'/>")
    teile.append(f"<path d='M {x + pfeil:.1f},{mitte:.1f} L {x + pfeil - 11:.1f},{mitte - 5:.1f} L {x + pfeil - 11:.1f},{mitte + 5:.1f} Z' "
                 "stroke='none' fill='#000000'/>")
    teile.extend(_text(x + pfeil / 2, mitte - 9 - (len(ueber) - 1 - i) * ZEILE, t) for i, t in enumerate(ueber))
    teile.extend(_text(x + pfeil / 2, mitte + 19 + i * ZEILE, t) for i, t in enumerate(unter))
    x += pfeil + 14
    seite(seiten[1])
    x += 12
    return (f"<?xml version='1.0' encoding='UTF-8'?>\n<svg xmlns='http://www.w3.org/2000/svg' version='1.1' width='{x:.0f}' "
            f"height='{hoehe:.0f}' viewBox='0 0 {x:.0f} {hoehe:.0f}'>\n" + "\n".join(teile) + "\n</svg>\n")
