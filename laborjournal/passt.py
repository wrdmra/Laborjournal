"""Passen die gespeicherten Auswertungen (NMR, IR, HRMS) zur Struktur des Produkts? Verglichen wird mit
``peakwerk.crosscheck``; hier werden die Daten eingesammelt und die Befunde in ganze Sätze übersetzt. Ohne Oberfläche."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from peakwerk import ansatz, crosscheck

from . import auswertung, sprache, umsatz

PASST, HINWEIS, WIDERSPRUCH = "Passt", "Hinweis", "Widerspruch"
_STATUS = {crosscheck.OK: PASST, crosscheck.HINT: HINWEIS, crosscheck.BAD: WIDERSPRUCH}


@dataclass
class Daten:
    """Was an Auswertungen da ist; je Messung ``(Name, Werte)``."""
    h: list = field(default_factory=list)  # ¹H: Multipletts
    c: list = field(default_factory=list)  # ¹³C: Verschiebungen
    ir: list = field(default_factory=list)  # erkannte Gruppen
    ms: list = field(default_factory=list)  # (Formel im MS-Reiter, Ion, m/z, Toleranz)
    hinweise: list[str] = field(default_factory=list)


def sammle(dateien: list[Path], analysen: dict[str, str]) -> Daten:
    from peakwerk.ir import analyze
    from peakwerk.nmr import core

    d = Daten()
    for pfad, messung, x in auswertung.nmr_eintraege(dateien, d.hinweise):
        name = analysen.get(messung) or messung
        try:
            if x.get("mults") and umsatz.nukleus(pfad, x.get("from_fid", False), x.get("lb")) == "1H":
                d.h.append((name, [core.Multiplet(**m) for m in x["mults"]]))
            elif x.get("peaks"):
                spec = auswertung.lade_spektrum(pfad, x)
                if spec.nucleus == "13C":
                    d.c.append((name, [p.ppm for p in core.drop_solvent(spec, [core.Peak(*p) for p in x["peaks"]])]))
        except Exception as err:  # noqa: BLE001
            d.hinweise.append(f"„{name}“ ließ sich nicht lesen ({err}).")
    for p in dateien:
        datei = p.parents[1] / "Auswertung" / f"{p.name}.aprog"
        if not datei.exists():
            continue
        name = analysen.get(p.name) or p.name
        try:
            a = json.loads(datei.read_text(encoding="utf-8"))
            ir, ms = a.get("ir") or {}, a.get("ms") or {}
            if ir.get("path") and ir.get("analysed"):
                # shortcut: eine von Hand gesetzte Grundlinie wirkt hier nicht, nachrüsten, wenn Gruppen dadurch abweichen
                res = analyze(str(p), ir.get("prom", 0.05), ir.get("formula", "").strip() or None,
                              baseline=ir.get("baseline", False), atr=ir.get("atr", False))
                d.ir.append((name, res["groups"]))
            if found := str(ms.get("found") or "").strip().replace(",", "."):
                if re.fullmatch(r"\d+\.\d{3,}", found):  # nur hochaufgelöst: sonst wäre jede Abweichung ein „Widerspruch“
                    d.ms.append((name, (ms.get("formula", ""), ms.get("adduct", "[M+Na]+"), float(found), ms.get("tol", 5.0))))
        except (Exception, SystemExit) as err:  # noqa: BLE001 – die IR-Analyse beendet sich bei manchen Dateien selbst
            d.hinweise.append(f"„{name}“ ließ sich nicht prüfen ({err}).")
    return d


def _komma(wert: float, stellen: int) -> str:
    return f"{wert:.{stellen}f}".replace(".", ",")


def _satz(f: crosscheck.Finding, mol, mults, ms_daten, smiles: str) -> str:
    """Peakwerks Befunde sind Stichworte für Fachleute am Gerät; hier je ein verständlicher Satz."""
    from peakwerk import chem
    from peakwerk.ms import core as msc
    from peakwerk.nmr import structure

    ok, schlecht, thema = f.status == crosscheck.OK, f.status == crosscheck.BAD, f.topic
    if thema == "H-Bilanz":
        r = structure.match_h(mol, mults)
        aus = r.h_expected - r.h_visible
        return (f"Die ¹H-Integrale ergeben {_komma(r.h_measured, 1)} H, nach der Struktur sind {r.h_visible} zu erwarten"
                + (f" (dazu {aus} an O oder N, die fehlen können)" if aus else "")
                + ("." if not schlecht else " – das passt nicht (Reste von Edukt oder Lösungsmittel mitgezählt?)."
                   if r.h_measured > r.h_expected else " – das passt nicht (Signale nicht integriert oder ein anderer Stoff?)."))
    if thema == "O–H/N–H":
        return ("IR und ¹H-NMR sprechen beide für eine O–H- oder N–H-Gruppe." if ok else
                "Das IR zeigt eine O–H- oder N–H-Bande, im ¹H-NMR fehlt ein passendes breites Signal (es kann im Lösungsmittel "
                "verschwinden).")
    if thema == "Aromat":
        return ("IR und ¹H-NMR zeigen beide einen Aromaten." if ok else
                "Das IR zeigt einen Aromaten, im ¹H-NMR liegt aber nichts bei 6,5–8,5 ppm." if schlecht else
                "Das ¹H-NMR hat Signale bei 6,5–8,5 ppm, im IR ist kein Aromat erkennbar (die Banden können schwach sein).")
    if thema in ("C=O", "C≡N"):
        bereich = "160–220" if thema == "C=O" else "115–125"
        if ok:
            return f"IR und ¹³C-NMR zeigen beide eine {thema}-Gruppe."
        if f.text.startswith("IR zeigt"):
            return f"Das IR zeigt eine {thema}-Bande, im ¹³C-NMR fehlt aber ein Signal bei {bereich} ppm."
        return f"Im ¹³C-NMR liegt ein Signal bei {bereich} ppm, im IR fehlt aber die {thema}-Bande."
    if thema.startswith("IR "):
        gruppe = thema[3:]
        if "unerwartet" in f.text:
            return f"Das IR deutet auf „{gruppe}“ hin, die Struktur des Produkts hat diese Gruppe nicht."
        if "nicht entscheidbar" in f.text:
            return f"Ob die erwartete Gruppe „{gruppe}“ im IR zu sehen ist, lässt sich nicht sicher sagen."
        return f"Die Gruppe „{gruppe}“ der Struktur wurde im IR nicht erkannt (ihre Bande kann schwach oder verdeckt sein)."
    if thema in ("HRMS", "HRMS-Formel"):
        formel, ion, gefunden, toleranz = ms_daten
        soll = msc.parse_formula(chem.formula(chem.parse_smiles(smiles)))
        if thema == "HRMS-Formel":
            return f"Im MS-Reiter steht die Formel {formel.strip()}, die Struktur des Produkts hat {msc.hill(soll)}."
        f_ms = msc.parse_formula(formel) if formel.strip() else soll
        d = msc.ppm(gefunden, msc.mz(f_ms, ion))
        return (f"Die gemessene Masse {_komma(gefunden, 4)} passt {'' if ok else 'nicht '}zu {ion} von {msc.hill(f_ms)} "
                f"(Abweichung {_komma(d, 1)} ppm, erlaubt ±{toleranz:g} ppm).")
    return f.text


def pruefe(d: Daten, smiles: str) -> list[tuple[str, str]]:
    """``(Passt | Hinweis | Widerspruch, Satz)``; leer, wenn nichts Vergleichbares da ist."""
    from peakwerk import chem
    from peakwerk.ir import structure as irs

    mol = chem.parse_smiles(smiles)
    c = d.c[0][1] if d.c else None
    ir = d.ir[0][1] if d.ir else None
    ms = d.ms[0][1] if d.ms else None
    out: list[tuple[str, str]] = []
    for name, mults in d.h or [("", None)]:
        befunde = crosscheck.check(mults, c, ir, smiles, hrms=ms[:3] if ms else None, hrms_tol=ms[3] if ms else 5.0)
        for f in befunde:
            if f.topic in ("Formel", "SMILES") or f.topic == "H-Bilanz" and all(m.nh is None for m in mults):
                continue
            satz = _satz(f, mol, mults, ms, smiles)
            if f.topic == "H-Bilanz" and len(d.h) > 1:
                satz = f"{name}: {satz}"
            if (eintrag := (_STATUS[f.status], satz)) not in out:
                out.append(eintrag)
    if ir is not None:  # crosscheck meldet beim IR nur Abweichungen
        if da := [r["group"] for r in irs.compare(smiles, ir) if r["status"] == "erwartet + gefunden"]:
            out.append((PASST, f"Das IR zeigt, was nach der Struktur zu erwarten ist: {', '.join(da)}."))
    return sorted(out, key=lambda x: (WIDERSPRUCH, HINWEIS, PASST).index(x[0]))


def produkt(rows: list) -> tuple[str, str] | None:
    """(Name, SMILES) des ersten Produkts mit lesbarer Struktur."""
    from .suche import _mol

    # shortcut: bei mehreren Produkten nur das erste, Auswahl nachrüsten, wenn Spektren von Nebenprodukten dazukommen
    return next(((sprache.label(r), r.smiles) for r in rows if r.role == ansatz.PRODUKT and _mol(r.smiles) is not None), None)


def bericht(rows: list, dateien: list[Path], analysen: dict[str, str]) -> str:
    """Text für die Anzeige bei der Analytik (nicht für den Bericht zur Reaktion)."""
    name, smiles = produkt(rows)
    d = sammle(dateien, analysen)
    befunde = pruefe(d, smiles)
    if befunde:
        status = next(s for s in (WIDERSPRUCH, HINWEIS, PASST) if any(x == s for x, _ in befunde))
        kopf = {PASST: "Die geprüften Punkte passen", HINWEIS: "Hinweis", WIDERSPRUCH: "Widerspruch"}[status]
        zeilen = [f"{kopf} – Vergleich mit {name}:", *(f"•  {s}: {satz}" for s, satz in befunde)]
    else:
        zeilen = [f"Für {name} gibt es noch nichts zu vergleichen."]
    benutzt = [f"{art} „{liste[0][0]}“" for art, liste in (("¹³C-NMR", d.c), ("IR", d.ir), ("HRMS", d.ms)) if liste]
    benutzt = [f"¹H-NMR „{n}“" for n, _ in d.h] + benutzt
    fehlt = [art for art, liste in (("¹H-NMR", d.h), ("IR", d.ir), ("HRMS", d.ms)) if not liste]
    if benutzt:
        zeilen.append("Verwendet: " + ", ".join(benutzt) + ".")
    if d.c and not d.ir:
        zeilen.append("¹³C-NMR wird nur zusammen mit einem IR verglichen.")
    if fehlt:
        zeilen.append("Keine Auswertung, also nicht geprüft: " + ", ".join(fehlt) + ".")
    zeilen += d.hinweise
    zeilen.append("Automatischer Vergleich mit groben Regeln: ein Hinweis, kein Beweis.")
    return "\n".join(zeilen)
