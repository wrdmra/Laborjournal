"""Mehrstufige Synthesen (ohne Oberfläche): Das Produkt einer Reaktion ist Edukt der nächsten. Verglichen wird die Struktur
(InChIKey), nie der Name; Stoffe ohne Struktur verbinden nichts."""

from __future__ import annotations

from . import kern, sprache
from .kern import Experiment
from .sprache import t
from .suche import _inchikey, _mol


# shortcut: Stereochemie muss übereinstimmen (ein Stoff mit und ohne Angabe gilt als zwei), lockern, wenn Wege deshalb reißen
def stoffe(e: Experiment, rolle: str) -> dict[str, str]:
    """``{Schlüssel: Name}`` der Stoffe einer Rolle, die eine lesbare Struktur haben."""
    return {_inchikey(s.smiles): sprache.label(s) for s in e.rows if s.role == rolle and _mol(s.smiles) is not None}


def baum(journal: kern.Journal, projekt: str) -> list[Experiment]:
    """Alle Reaktionen unter demselben obersten Projekt."""
    def wurzel(p: str) -> str:
        return weg[0].id if (weg := journal.pfad(p)) else ""

    return [e for e in journal.experimente.values() if wurzel(e.projekt) == wurzel(projekt)]


def ausbeute(e: Experiment, schluessel: str) -> float | None:
    """Isolierte Ausbeute des Produkts in %."""
    return next((o.yield_pct for r, o in zip(e.rows, kern.rechne(e.rows).rows)
                 if r.role == kern.PRODUKT and _mol(r.smiles) is not None and _inchikey(r.smiles) == schluessel
                 and o.yield_pct is not None), None)


class Netz:
    def __init__(self, experimente: list[Experiment]) -> None:
        self.herstellung: dict[str, list[Experiment]] = {}  # Produkt → Ansätze
        self.namen: dict[str, str] = {}
        for e in sorted(experimente, key=lambda e: (len(e.id), e.id)):
            for k, name in stoffe(e, kern.PRODUKT).items():
                self.herstellung.setdefault(k, []).append(e)
                self.namen.setdefault(k, name)
        self._weg: dict[str, list[str]] = {}

    def vorstufen(self, k: str) -> list[str]:
        """Edukte der Ansätze zu ``k``, die selbst hergestellt wurden."""
        return list(dict.fromkeys(v for e in self.herstellung[k] for v in stoffe(e, kern.EDUKT)
                                  if v != k and v in self.herstellung))

    def weg(self, ziel: str) -> list[str]:
        """Längste lineare Folge, die bei ``ziel`` endet (Produkte der Stufen, erste zuerst)."""
        # shortcut: bei konvergenten Wegen nur der längste Zweig (bei Gleichstand der erste). Kreise werden nicht zweimal
        # durchlaufen. Alle Pfade werden probiert; merken der Teilwege erst, wenn große verzweigte Netze spürbar bremsen
        if ziel not in self._weg:
            def suche(k: str, benutzt: frozenset) -> list[str]:
                benutzt |= {k}
                return max((suche(v, benutzt) for v in self.vorstufen(k) if v not in benutzt), key=len, default=[]) + [k]

            self._weg[ziel] = suche(ziel, frozenset())
        return self._weg[ziel]

    def ziele(self, experimente: list[Experiment]) -> list[str]:
        """Endprodukte unter den Produkten dieser Reaktionen, der längste Weg zuerst."""
        alle = [k for k, es in self.herstellung.items() if any(e in experimente for e in es)]
        verbraucht = {v for k in self.herstellung for v in self.vorstufen(k)}
        end = [k for k in alle if k not in verbraucht] or alle  # nur Kreise: dann eben jedes Produkt
        return sorted(end, key=lambda k: -len(self.weg(k)))

    def stufen(self, ziel: str) -> list[tuple[str, list[Experiment]]]:
        """Je Stufe ``(Produkt, Ansätze)``; ab der zweiten nur Ansätze, die das Produkt der vorigen einsetzen."""
        weg = self.weg(ziel)
        return [(k, [e for e in self.herstellung[k] if not i or weg[i - 1] in stoffe(e, kern.EDUKT)]) for i, k in enumerate(weg)]


def vorschlag(ansaetze: list[Experiment], schluessel: str) -> Experiment:
    """Beste Ausbeute unter den nicht fehlgeschlagenen; ohne Ausbeute der neueste."""
    def rang(e: Experiment):
        y = ausbeute(e, schluessel)
        return e.status != kern.STATUS[3], y is not None, y or 0.0, len(e.id), e.id

    return max(ansaetze, key=rang)


def gesamt(wahl: list[tuple[str, Experiment]]) -> str:
    """Gesamtausbeute der linearen Folge; wenn etwas fehlt, stattdessen was."""
    wert, fehlt = 1.0, []
    for i, (k, e) in enumerate(wahl, 1):
        y = ausbeute(e, k)
        if e.status == kern.STATUS[3]:
            fehlt.append(t("Stufe {i} ({id}) ist als fehlgeschlagen markiert", i=i, id=e.id))
        elif y is None:
            fehlt.append(t("bei Stufe {i} ({id}) fehlt die Ausbeute", i=i, id=e.id))
        else:
            wert *= y / 100
    if fehlt:
        return t("Keine Gesamtausbeute: {gruende}.", gruende="; ".join(fehlt))
    prozent = kern.prozent(wert * 100, 1 if wert < 0.1 else 0)
    return t("Gesamtausbeute über {n} Stufe: {prozent}" if len(wahl) == 1 else "Gesamtausbeute über {n} Stufen: {prozent}",
             n=len(wahl), prozent=prozent)
