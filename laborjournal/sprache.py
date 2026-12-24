"""Oberfläche und Berichte auf Deutsch oder Englisch.

Der deutsche Text im Programm ist zugleich der Schlüssel: ``t("Projekt „{name}“ löschen?", name=p.name)``. Die Übersetzungen
stehen in ``englisch/``. Gespeichert wird immer der deutsche Schlüssel (Status, Rollen, Arten), übersetzt erst beim Anzeigen.
Texte der Nutzer:in gehen nie durch ``t``, nur als eingesetzter Wert."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

from peakwerk import ansatz, i18n

from .englisch import EN
from .englisch.stoffe import NAMEN

SPRACHEN = {"de": "Deutsch", "en": "English"}
_programm = "de"
# nur während ein Bericht entsteht; gilt nicht in anderen Threads, damit die Oberfläche nie mittendrin umschaltet
_bericht: ContextVar[str | None] = ContextVar("bericht", default=None)


def setze(code: str) -> None:
    """Einmal beim Programmstart, vor dem ersten Fenster; Peakwerks Spektrenansicht zieht mit."""
    global _programm
    _programm = code if code in SPRACHEN else "de"
    i18n.set_language(_programm)


@contextmanager
def fuer_bericht(code: str):
    marke = _bericht.set(code if code in SPRACHEN else None)
    try:
        yield
    finally:
        _bericht.reset(marke)


def deutsch() -> bool:
    """Auch für Peakwerks ``german``-Argumente: ``ansatz.mass_text(mg, deutsch())``."""
    return (_bericht.get() or _programm) == "de"


def t(text: str, **werte) -> str:
    if not deutsch():
        text = EN.get(text, text)
    return text.format(**werte) if werte else text


def merke(text: str) -> str:
    """Kennzeichnet einen Text, der erst später mit ``t`` angezeigt wird (Konstanten, gespeicherte Schlüssel)."""
    return text


def komma(zahl: str) -> str:
    """„1.5“ → „1,5“ im Deutschen; im Englischen bleibt der Punkt."""
    return zahl.replace(".", ",") if deutsch() else zahl


def stoffname(name: str) -> str:
    """Häufige Stoffe wie „Dichlormethan“ auf Englisch; jeder andere Name bleibt, wie er eingetragen ist."""
    return name if deutsch() else NAMEN.get(name.strip(), name)


def label(s) -> str:
    """Anzeigename eines Stoffs, überall statt ``ansatz.label``."""
    return stoffname(ansatz.label(s))
