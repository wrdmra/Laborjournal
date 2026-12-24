"""Umsatz und NMR-Ausbeute aus den gespeicherten ¹H-Integralen (ohne Oberfläche)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from peakwerk import ansatz

from . import auswertung, kern, sprache


def zahl(wert: float, stellen: int = 2) -> str:
    return f"{wert:.{stellen}f}".replace(".", ",")


@dataclass(frozen=True)
class Signal:
    name: str  # „δ 7,21 (d)“
    integral: float  # Verhältnis zu den anderen Signalen desselben Spektrums


@dataclass
class Spektrum:
    name: str
    signale: list[Signal]


@lru_cache(maxsize=None)  # der Kern eines Rohspektrums ändert sich nicht, das Laden dauert
def nukleus(pfad: Path, from_fid: bool, lb: float | None) -> str:
    return auswertung.lade_spektrum(pfad, {"from_fid": from_fid, "lb": lb}).nucleus


def signale(eintrag: dict) -> list[Signal]:
    """Wie im Spektrum angezeigt: die Integrale, ohne Integrale die Multipletts. Von links (hohe ppm) nach rechts."""
    mults, integrale, bezug = eintrag.get("mults") or [], eintrag.get("integrals") or [], eintrag.get("int_ref")
    out = []
    if integrale:
        bezug = bezug or integrale[0][2]
        for lo, hi, roh in integrale:
            lo, hi = sorted((lo, hi))
            drin = [m for m in mults if lo <= m["center"] <= hi]
            name = (f"δ {zahl(drin[0]['center'])} ({drin[0]['kind']})" if len(drin) == 1 else f"δ {zahl(hi)}–{zahl(lo)}")
            out.append(((lo + hi) / 2, Signal(name, roh / bezug if bezug else 0.0)))
    else:
        for m in mults:
            wert = m["nh"] if m.get("nh") is not None else (m["integral"] / bezug if bezug else m.get("integral", 0.0))
            out.append((m["center"], Signal(f"δ {zahl(m['center'])} ({m['kind']})", wert)))
    return [s for _, s in sorted(out, key=lambda x: -x[0])]


def spektren(dateien: list[Path], analysen: dict[str, str]) -> list[Spektrum]:
    """Ausgewertete ¹H-Spektren der Reaktion mit mindestens zwei Signalen (eines vom Edukt, eines vom Produkt)."""
    out = []
    for pfad, messung, eintrag in auswertung.nmr_eintraege(dateien, []):
        try:
            s = signale(eintrag)
            if len(s) < 2 or nukleus(pfad, eintrag.get("from_fid", False), eintrag.get("lb")) != "1H":
                continue
        except Exception:  # noqa: BLE001 – ein nicht lesbares Spektrum wird nicht angeboten
            continue
        name = analysen.get(messung) or messung
        out.append(Spektrum(name if pfad.name == messung else f"{name} / {pfad.name}", s))
    return out


def vorschlag_h(integral: float) -> str:
    """H-Zahl aus dem Integral, nur wenn es fast genau eine ganze Zahl ist."""
    return str(round(integral)) if round(integral) >= 1 and abs(integral - round(integral)) <= 0.1 else ""


def _h(text: str, wessen: str) -> int:
    if not text.strip().isdecimal() or not int(text):
        raise ValueError(f"Anzahl H {wessen}: eine ganze Zahl ab 1 eintragen.")
    return int(text)


def theoretisch(e: kern.Experiment) -> list[tuple[str, float]]:
    """(Produkt, theoretische Stoffmenge in mmol), soweit berechenbar."""
    return [(sprache.label(r), o.theo_mass / o.m) for r, o in zip(e.rows, kern.rechne(e.rows).rows)
            if r.role == kern.PRODUKT and o.theo_mass and o.m]


def berechne(spektrum: Spektrum, edukt: int, edukt_h: str, produkt: int, produkt_h: str,
             standard: int | None = None, standard_h: str = "", standard_mmol: str = "",
             produktname: str = "", theo_mmol: float | None = None) -> kern.NmrUmsatz:
    """``edukt``, ``produkt``, ``standard``: Nummern in ``spektrum.signale``. ``ValueError`` bei unmöglichen Eingaben."""
    from peakwerk.reaction import against_standard, conversion

    gewaehlt = [edukt, produkt] + ([] if standard is None else [standard])
    if len(set(gewaehlt)) < len(gewaehlt):
        raise ValueError("Für Edukt, Produkt und Standard je ein eigenes Signal wählen.")
    e, p = spektrum.signale[edukt], spektrum.signale[produkt]
    for s in (spektrum.signale[i] for i in gewaehlt):
        if not s.integral > 0:
            raise ValueError(f"Das Integral von {s.name} ist nicht größer als 0. Bitte im Spektrum prüfen.")
    eh, ph = _h(edukt_h, "beim Edukt"), _h(produkt_h, "beim Produkt")
    u = kern.NmrUmsatz(spektrum.name, e.name, e.integral, eh, p.name, p.integral, ph,
                       100 * float(conversion(e.integral, p.integral, eh, ph)))
    if standard is None:
        return u
    s, sh = spektrum.signale[standard], _h(standard_h, "beim Standard")
    try:
        mmol = float(standard_mmol.replace(",", "."))
    except ValueError:
        mmol = 0.0
    if not 0 < mmol < float("inf"):
        raise ValueError("Menge des Standards in mmol eintragen, z. B. 0,5.")
    if not theo_mmol:
        raise ValueError("Für die NMR-Ausbeute fehlt die theoretische Stoffmenge. Bitte erst beim Produkt eine Struktur oder "
                         "Formel und beim ersten Edukt die eingesetzte Menge eintragen.")
    u.standard, u.standard_integral, u.standard_h, u.standard_mmol = s.name, s.integral, sh, mmol
    u.theo_mmol, u.produktname = theo_mmol, produktname
    u.ausbeute = 100 * float(against_standard(p.integral, s.integral, ph, sh)) * mmol / theo_mmol
    return u


def ergebnis(u: kern.NmrUmsatz) -> str:
    """Kurzfassung für die Reaktion."""
    teile = [f"Umsatz laut ¹H-NMR: {u.umsatz:.0f} %"]
    if u.ausbeute is not None:
        teile.append(f"NMR-Ausbeute {u.produktname}: {u.ausbeute:.0f} % (nicht isoliert)"
                     + (" – über 100 %, bitte Signale und Mengen prüfen" if u.ausbeute > 100.5 else ""))
    return " · ".join(teile)


def text(u: kern.NmrUmsatz) -> str:
    """Mit den gewählten Signalen, für die Anzeige beim Zeigen und für den Bericht."""
    def signal(rolle, name, integral, h):
        return f"{rolle} {name}, Integral {zahl(integral)}, {h} H"

    s = (f"Umsatz laut ¹H-NMR: {u.umsatz:.0f} % (Spektrum {u.spektrum}; {signal('Edukt', u.edukt, u.edukt_integral, u.edukt_h)}; "
         f"{signal('Produkt', u.produkt, u.produkt_integral, u.produkt_h)}).")
    if u.ausbeute is not None:
        s += (f" NMR-Ausbeute {u.produktname}: {u.ausbeute:.0f} % (nicht isoliert; "
              f"{signal('interner Standard', u.standard, u.standard_integral, u.standard_h)}, "
              f"{ansatz.sig(u.standard_mmol, 3, sprache.deutsch())} mmol; theoretisch {ansatz.sig(u.theo_mmol, 3, sprache.deutsch())} mmol Produkt).")
    return s
