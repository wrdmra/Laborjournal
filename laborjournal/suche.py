"""Wiederfinden und vergleichen (ohne Oberfläche): Struktursuche, Ausbeuten, Ansätze nebeneinander."""

from __future__ import annotations

from functools import lru_cache

from peakwerk import ansatz
from rdkit import Chem

from . import kern, sprache
from .kern import Experiment, Stoff


# Zwischenspeicher nach dem SMILES selbst: eine geänderte Reaktion kann nie veraltete Moleküle zeigen
@lru_cache(maxsize=None)
def _mol(smiles: str):
    """RDKit-Molekül oder ``None``, wenn leer oder nicht lesbar."""
    return Chem.MolFromSmiles(smiles.strip()) if smiles.strip() else None


@lru_cache(maxsize=None)
def _kanon(smiles: str, stereo: bool) -> str:
    m = _mol(smiles)
    return "" if m is None else Chem.MolToSmiles(m, isomericSmiles=stereo)


@lru_cache(maxsize=None)
def _inchikey(smiles: str) -> str:
    return Chem.MolToInchiKey(_mol(smiles)) or _kanon(smiles, True)  # manche Komplexe kennt InChI nicht


def finde(muster: str, e: Experiment) -> tuple[bool, str] | None:
    """Kommt die gezeichnete (Teil-)Struktur in der Reaktion vor? ``(genau dieses Molekül, Angabe mit Rolle)`` oder ``None``.
    Stereochemie zählt nicht."""
    q = _mol(muster)
    if q is None:
        return None
    # shortcut: Stoffe ohne Struktur (nur Summenformel) werden nicht gefunden; bei Bedarf Formel zu SMILES nachschlagen
    treffer = [(_kanon(s.smiles, False) == _kanon(muster, False), f"{s.role} {sprache.label(s)}")
               for s in e.rows if (m := _mol(s.smiles)) is not None and m.HasSubstructMatch(q)]
    if not treffer:
        return None
    genau = any(x for x, _ in treffer)
    return genau, ("Genau dieses Molekül: " if genau else "Enthält die Struktur: ") + ", ".join(t for x, t in treffer if x == genau)


def _prozent(wert: float) -> str:
    return f"{wert:.0f} %"


def ausbeuten(e: Experiment) -> str:
    """„Ausbeute 85 %“, bei mehreren Produkten mit Namen; ohne isolierte Masse leer."""
    paare = [(s, o.yield_pct) for s, o in zip(e.rows, kern.rechne(e.rows).rows) if s.role == kern.PRODUKT]
    teile = [(f"{sprache.label(s)} " if len(paare) > 1 else "") + _prozent(y) for s, y in paare if y is not None]
    return "Ausbeute " + ", ".join(teile) if teile else ""


def aehnliche(e: Experiment, alle) -> list[Experiment]:
    """Andere Reaktionen mit mindestens einem gleichen Produkt (kanonisches SMILES, mit Stereochemie)."""
    def produkte(x: Experiment) -> set[str]:
        return {_kanon(s.smiles, True) for s in x.rows if s.role == kern.PRODUKT} - {""}

    meine = produkte(e)
    return [x for x in alle if x is not e and meine & produkte(x)]


def _schluessel(s: Stoff) -> str:
    """Gleicher Stoff trotz anderen Namens; ohne Struktur bleiben nur Formel und Name."""
    return _inchikey(s.smiles) if _mol(s.smiles) is not None else f"{s.formula}|{s.name}".strip().lower()


def _menge(s: Stoff, o: ansatz.Out) -> str:
    if s.role == kern.LOESUNGSMITTEL:
        teile = [ansatz.volume_text(o.volume, sprache.deutsch())] if o.volume is not None else []
    else:
        teile = [ansatz.eq_text(s, o.eq, sprache.deutsch())] if o.eq is not None else []
    return ", ".join(filter(None, [*teile, kern.loesung(s)])) or "ja"


def vergleich(experimente: list[Experiment]) -> list[tuple[str, list[str], bool]]:
    """Zeilen ``(Größe, Wert je Reaktion, unterschiedlich)``; je Stoff eine Zeile."""
    rechnungen = [list(zip(e.rows, kern.rechne(e.rows).rows)) for e in experimente]

    def stoffe(rolle: str, wert) -> list[tuple[str, list[str]]]:
        namen: dict[str, str] = {}
        for paare in rechnungen:
            for s, _ in paare:
                if s.role == rolle:
                    namen.setdefault(_schluessel(s), sprache.label(s))
        return [(name, [" + ".join(wert(s, o) for s, o in paare if s.role == rolle and _schluessel(s) == k) or "–"
                        for paare in rechnungen]) for k, name in namen.items()]

    zeilen = [(f"{rolle}: {name}", werte) for rolle in (kern.EDUKT, kern.REAGENZ, kern.KATALYSATOR, kern.LOESUNGSMITTEL)
              for name, werte in stoffe(rolle, _menge)]
    zeilen += [(titel, [getattr(e, feld) or "–" for e in experimente])
               for titel, feld in (("Temperatur", "temperatur"), ("Zeit", "zeit"), ("Status", "status"))]
    produkte = stoffe(kern.PRODUKT, lambda s, o: "keine Angabe" if o.yield_pct is None else _prozent(o.yield_pct))
    zeilen += [(f"Ausbeute: {name}", werte) for name, werte in produkte] or [("Ausbeute", ["–"] * len(experimente))]
    return [(titel, werte, len(set(werte)) > 1) for titel, werte in zeilen]
