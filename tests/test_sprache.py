"""Jeder sichtbare Text hat eine englische Fassung mit denselben Platzhaltern, und kein deutscher Text läuft an ``t`` vorbei."""

import ast
import re
import string
from pathlib import Path

import pytest

from laborjournal import sprache
from laborjournal.englisch import EN

ORDNER = Path(sprache.__file__).parent
DEUTSCH = re.compile(r"[äöüßÄÖÜ„“]|\b(der|die|das|dem|den|nicht|und|oder|für|mit|ohne|eine?[nmrs]?|keine?|ist|sind|wird|auf|von|zu|zum|im|"
                     r"bei|aus|nach|neue?|alle|wählen|Stoffe?|Datei|Ordner|Bericht|Reaktion|Projekt|Ansatz|Edukte?|Produkte?|Ausbeute|Menge|"
                     r"Umsatz|Temperatur|Zeit|Masse|Volumen|Suchen|Abbrechen|Fertig|Entfernen|Speichern|Schmelzpunkt)\b")


def texte():
    """(Datei, Zeile, Text, übersetzt?) aller Zeichenketten außer Docstrings."""
    for p in sorted(ORDNER.glob("*.py")):
        zeilen = p.read_text(encoding="utf-8").splitlines()
        baum = ast.parse("\n".join(zeilen))
        drin, weg = set(), set()
        for x in ast.walk(baum):
            if isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant):
                weg.add(id(x.value))
            elif isinstance(x, ast.Call) and x.args and (getattr(x.func, "id", "") or getattr(x.func, "attr", "")) in ("t", "merke"):
                for y in ast.walk(x.args[0]):  # auch t("a" if b else "c")
                    if isinstance(y, ast.Constant) and isinstance(y.value, str):
                        drin.add(id(y))
        for x in ast.walk(baum):
            if isinstance(x, ast.Constant) and isinstance(x.value, str) and id(x) not in weg:
                # „# de“ am Zeilenende: absichtlich deutsch (Suchmuster, Schlüssel, Lesen alter Dateien)
                absicht = any("# de" in zeilen[i - 1] for i in (x.lineno, x.end_lineno))
                yield p.name, x.lineno, x.value, id(x) in drin, absicht


def platzhalter(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.mark.parametrize("datei", sorted(p.name for p in ORDNER.glob("*.py")))
def test_alles_uebersetzt(datei):
    meine = [x for x in texte() if x[0] == datei]
    fehlt = [f"{z}: {text!r}" for _, z, text, drin, _ in meine if drin and re.search(r"[A-Za-zÄÖÜäöü]{2}", text) and text not in EN]
    assert not fehlt, "ohne englische Fassung:\n" + "\n".join(fehlt)
    vorbei = [f"{z}: {text!r}" for _, z, text, drin, absicht in meine if not drin and not absicht and DEUTSCH.search(text)]
    assert not vorbei, "deutscher Text ohne t(…):\n" + "\n".join(vorbei)


def test_platzhalter_gleich():
    assert not [k for k, v in EN.items() if platzhalter(k) != platzhalter(v)]


def test_umschalten():
    assert sprache.deutsch() and sprache.komma("1.5") == "1,5"
    with sprache.fuer_bericht("en"):
        assert not sprache.deutsch() and sprache.komma("1.5") == "1.5"
    assert sprache.deutsch()
