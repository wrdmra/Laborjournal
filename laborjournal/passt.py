"""Passen die gespeicherten Auswertungen (NMR, IR, HRMS) zur Struktur des Produkts? Verglichen wird mit
``peakwerk.crosscheck``; hier werden die Daten eingesammelt und die Befunde in ganze Sätze übersetzt. Ohne Oberfläche."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from peakwerk import ansatz, crosscheck, i18n

from . import auswertung, sprache, umsatz
from .sprache import merke, t

PASST, HINWEIS, WIDERSPRUCH = merke("Passt"), merke("Hinweis"), merke("Widerspruch")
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
            d.hinweise.append(t("„{name}“ ließ sich nicht lesen ({err}).", name=name, err=err))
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
            d.hinweise.append(t("„{name}“ ließ sich nicht prüfen ({err}).", name=name, err=err))
    return d


def _komma(wert: float, stellen: int) -> str:
    return sprache.komma(f"{wert:.{stellen}f}")


def _satz(f: crosscheck.Finding, mol, mults, ms_daten, smiles: str) -> str:
    """Peakwerks Befunde sind Stichworte für Fachleute am Gerät; hier je ein verständlicher Satz."""
    from peakwerk import chem
    from peakwerk.ms import core as msc
    from peakwerk.nmr import structure

    ok, schlecht, thema = f.status == crosscheck.OK, f.status == crosscheck.BAD, f.topic
    # Peakwerk liefert Themen und Texte in der Programmsprache: immer mit ``i18n.tr`` des deutschen Textes vergleichen
    if thema == i18n.tr("H-Bilanz"):  # de
        r = structure.match_h(mol, mults)
        aus = r.h_expected - r.h_visible
        satz = t("Die ¹H-Integrale ergeben {gemessen} H, nach der Struktur sind {sichtbar} zu erwarten",
                 gemessen=_komma(r.h_measured, 1), sichtbar=r.h_visible)
        if aus:
            satz = t("{satz} (dazu {aus} an O oder N, die fehlen können)", satz=satz, aus=aus)
        if not schlecht:
            return satz + "."
        if r.h_measured > r.h_expected:
            return t("{satz} – das passt nicht (Reste von Edukt oder Lösungsmittel mitgezählt?).", satz=satz)
        return t("{satz} – das passt nicht (Signale nicht integriert oder ein anderer Stoff?).", satz=satz)
    if thema == "O–H/N–H":
        return (t("IR und ¹H-NMR sprechen beide für eine O–H- oder N–H-Gruppe.") if ok else
                t("Das IR zeigt eine O–H- oder N–H-Bande, im ¹H-NMR fehlt ein passendes breites Signal (es kann im Lösungsmittel "
                  "verschwinden)."))
    if thema == i18n.tr("Aromat"):  # de
        return (t("IR und ¹H-NMR zeigen beide einen Aromaten.") if ok else
                t("Das IR zeigt einen Aromaten, im ¹H-NMR liegt aber nichts bei 6,5–8,5 ppm.") if schlecht else
                t("Das ¹H-NMR hat Signale bei 6,5–8,5 ppm, im IR ist kein Aromat erkennbar (die Banden können schwach sein)."))
    if thema in ("C=O", "C≡N"):
        bereich = "160–220" if thema == "C=O" else "115–125"
        if ok:
            return t("IR und ¹³C-NMR zeigen beide eine {gruppe}-Gruppe.", gruppe=thema)
        if f.text == i18n.tr(f"IR zeigt {thema}, aber 13C hat nichts bei {bereich} ppm"):  # de
            return t("Das IR zeigt eine {gruppe}-Bande, im ¹³C-NMR fehlt aber ein Signal bei {bereich} ppm.", gruppe=thema, bereich=bereich)
        return t("Im ¹³C-NMR liegt ein Signal bei {bereich} ppm, im IR fehlt aber die {gruppe}-Bande.", gruppe=thema, bereich=bereich)
    if thema.startswith("IR "):
        gruppe = thema[3:]
        if i18n.tr("unerwartet") in f.text:  # de
            return t("Das IR deutet auf „{gruppe}“ hin, die Struktur des Produkts hat diese Gruppe nicht.", gruppe=gruppe)
        if i18n.tr("erwartet, nicht entscheidbar") in f.text:  # de
            return t("Ob die erwartete Gruppe „{gruppe}“ im IR zu sehen ist, lässt sich nicht sicher sagen.", gruppe=gruppe)
        return t("Die Gruppe „{gruppe}“ der Struktur wurde im IR nicht erkannt (ihre Bande kann schwach oder verdeckt sein).", gruppe=gruppe)
    if thema in ("HRMS", i18n.tr("HRMS-Formel")):  # de
        formel, ion, gefunden, toleranz = ms_daten
        soll = msc.parse_formula(chem.formula(chem.parse_smiles(smiles)))
        if thema == i18n.tr("HRMS-Formel"):  # de
            return t("Im MS-Reiter steht die Formel {formel}, die Struktur des Produkts hat {soll}.",
                     formel=formel.strip(), soll=msc.hill(soll))
        f_ms = msc.parse_formula(formel) if formel.strip() else soll
        d = msc.ppm(gefunden, msc.mz(f_ms, ion))
        werte = dict(masse=_komma(gefunden, 4), ion=ion, formel=msc.hill(f_ms), ppm=_komma(d, 1), toleranz=sprache.komma(f"{toleranz:g}"))
        if ok:
            return t("Die gemessene Masse {masse} passt zu {ion} von {formel} (Abweichung {ppm} ppm, erlaubt ±{toleranz} ppm).", **werte)
        return t("Die gemessene Masse {masse} passt nicht zu {ion} von {formel} (Abweichung {ppm} ppm, erlaubt ±{toleranz} ppm).", **werte)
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
            bilanz = f.topic == i18n.tr("H-Bilanz")  # de
            if f.topic in (i18n.tr("Formel"), "SMILES") or bilanz and all(m.nh is None for m in mults):  # de
                continue
            satz = _satz(f, mol, mults, ms, smiles)
            if bilanz and len(d.h) > 1:
                satz = f"{name}: {satz}"
            if (eintrag := (_STATUS[f.status], satz)) not in out:
                out.append(eintrag)
    if ir is not None:  # crosscheck meldet beim IR nur Abweichungen
        if da := [i18n.tr(r["group"]) for r in irs.compare(smiles, ir) if r["status"] == "erwartet + gefunden"]:  # de
            out.append((PASST, t("Das IR zeigt, was nach der Struktur zu erwarten ist: {gruppen}.", gruppen=", ".join(da))))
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
        kopf = t("Die geprüften Punkte passen") if status == PASST else t(status)
        zeilen = [t("{kopf} – Vergleich mit {name}:", kopf=kopf, name=name), *(f"•  {t(s)}: {satz}" for s, satz in befunde)]
    else:
        zeilen = [t("Für {name} gibt es noch nichts zu vergleichen.", name=name)]
    h, c = t("¹H-NMR"), t("¹³C-NMR")
    benutzt = [t("{art} „{name}“", art=art, name=liste[0][0]) for art, liste in ((c, d.c), ("IR", d.ir), ("HRMS", d.ms)) if liste]
    benutzt = [t("{art} „{name}“", art=h, name=n) for n, _ in d.h] + benutzt
    fehlt = [art for art, liste in ((h, d.h), ("IR", d.ir), ("HRMS", d.ms)) if not liste]
    if benutzt:
        zeilen.append(t("Verwendet: {liste}.", liste=", ".join(benutzt)))
    if d.c and not d.ir:
        zeilen.append(t("¹³C-NMR wird nur zusammen mit einem IR verglichen."))
    if fehlt:
        zeilen.append(t("Keine Auswertung, also nicht geprüft: {liste}.", liste=", ".join(fehlt)))
    zeilen += d.hinweise
    zeilen.append(t("Automatischer Vergleich mit groben Regeln: ein Hinweis, kein Beweis."))
    return "\n".join(zeilen)
