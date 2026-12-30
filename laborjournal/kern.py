"""Datenmodell und Ablage des Journals (ohne Oberfläche). Gerechnet wird mit ``peakwerk.ansatz``.

Ablage: ``<Journal>/molekuele.json``, ``<Journal>/projekte.json`` (Ordnerbaum), ``<Journal>/bausteine.json``, ``<Journal>/Experimente/LJ-001/reaktion.json`` und daneben ``Daten/`` mit den
Messdateien, ``Auswertung/`` mit Peaks, Integralen usw. und ``Verlauf/`` mit früheren Ständen. Gelöschtes wandert nach ``<Journal>/Papierkorb``."""

from __future__ import annotations

import filecmp
import json
import os
import re
import shutil
import urllib.parse
import uuid
import zipfile
from contextlib import suppress
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime, timedelta
from pathlib import Path

from peakwerk import ansatz
from peakwerk.ansatz import EDUKT, KATALYSATOR, LOESUNGSMITTEL, PRODUKT, REAGENZ
from peakwerk.fileio import write_text
from peakwerk.mol import core as mol

from . import schema, sprache
from .sprache import merke, t

GRUPPEN = {EDUKT: merke("Edukte"), REAGENZ: merke("Reagenzien"), KATALYSATOR: merke("Katalysatoren"),
           LOESUNGSMITTEL: merke("Lösungsmittel"), PRODUKT: merke("Produkte")}
STATUS = (merke("Geplant"), merke("Läuft"), merke("Abgeschlossen"), merke("Fehlgeschlagen"))
BACKUPS = 14  # so viele Sicherungen bleiben im Backup-Ordner


# ------------------------------------------------------------------ Stoffe
@dataclass
class Stoff(ansatz.Row):
    """Zeile der Reaktion; ohne Mengen auch Vorschlag für die nächste (``molekuele.json``). ``conc``/``solvent``: Lösung, z. B. 2,5 M in Hexan."""
    cas: str = ""
    solvent: str = ""
    name_auto: str = ""  # aus der Struktur gebildeter Name; gekennzeichnet, solange ``name`` noch so lautet
    ref: bool = False  # Bezug (1,00 Äq.)
    herkunft: str = ""  # Hersteller, Charge
    aussehen: str = ""  # Produkt
    schmelzpunkt: str = ""  # Produkt, eigene Messung für den Bericht
    smp_lit: str = ""  # Literatur; getrennt, damit sie nie als eigene Messung im Bericht landet
    siedepunkt: str = ""  # Literatur
    signal: str = ""  # „Gefahr“, „Achtung“ oder leer
    piktogramme: str = ""  # „GHS02 GHS07“
    h: str = ""  # „H225 H319“
    p: str = ""
    gefahr_quelle: str = ""  # leer = noch nicht abgerufen


eq_text = schema.eq_text  # „1,00 Äq.“ bzw. „1.00 equiv“


def prozent(wert: float, stellen: int = 0) -> str:
    """„85 %“, englisch „85%“."""
    return sprache.komma(f"{wert:.{stellen}f}") + (" %" if sprache.deutsch() else "%")


def dezimal(text: str) -> str:
    """Gespeicherte Zahlen mit Komma („E 0,62“, „75,5 °C“) im Englischen mit Punkt; nur für Messwerte, nicht für Namen."""
    return text if sprache.deutsch() else re.sub(r"(?<=\d),(?=\d)", ".", text)


def loesung(s: Stoff) -> str:
    if s.conc is None:
        return ""
    return sprache.komma(f"{s.conc:g} M") + (f" in {sprache.stoffname(s.solvent)}" if s.solvent else "")


# Name, weitere Namen (für die Suche), Formel, SMILES, CAS, Dichte bei etwa 20 °C in g/mL
_LOESUNGSMITTEL = (
    ("2-Butanon", "MEK, Ethylmethylketon", "C4H8O", "CCC(C)=O", "78-93-3", 0.805),  # de
    ("2-MeTHF", "2-Methyltetrahydrofuran", "C5H10O", "CC1CCCO1", "96-47-9", 0.854),
    ("Aceton", "", "C3H6O", "CC(C)=O", "67-64-1", 0.790),
    ("Acetonitril", "MeCN", "C2H3N", "CC#N", "75-05-8", 0.786),
    ("Benzol", "", "C6H6", "c1ccccc1", "71-43-2", 0.879),
    ("n-Butanol", "1-Butanol", "C4H10O", "CCCCO", "71-36-3", 0.810),
    ("tert-Butanol", "t-BuOH", "C4H10O", "CC(C)(C)O", "75-65-0", 0.781),
    ("Chlorbenzol", "", "C6H5Cl", "Clc1ccccc1", "108-90-7", 1.106),
    ("Chloroform", "Trichlormethan", "CHCl3", "ClC(Cl)Cl", "67-66-3", 1.489),
    ("Cyclohexan", "", "C6H12", "C1CCCCC1", "110-82-7", 0.779),
    ("1,2-Dichlorethan", "DCE", "C2H4Cl2", "ClCCCl", "107-06-2", 1.253),
    ("Dichlormethan", "DCM, Methylenchlorid", "CH2Cl2", "ClCCl", "75-09-2", 1.326),
    ("Diethylether", "Et2O, Ether", "C4H10O", "CCOCC", "60-29-7", 0.714),
    ("1,4-Dioxan", "", "C4H8O2", "C1COCCO1", "123-91-1", 1.033),
    ("DMAc", "N,N-Dimethylacetamid", "C4H9NO", "CC(=O)N(C)C", "127-19-5", 0.937),
    ("DME", "1,2-Dimethoxyethan", "C4H10O2", "COCCOC", "110-71-4", 0.868),
    ("DMF", "N,N-Dimethylformamid", "C3H7NO", "CN(C)C=O", "68-12-2", 0.944),
    ("DMSO", "Dimethylsulfoxid", "C2H6OS", "CS(C)=O", "67-68-5", 1.100),
    ("Essigsäure", "Eisessig, AcOH", "C2H4O2", "CC(=O)O", "64-19-7", 1.049),  # de
    ("Ethanol", "EtOH", "C2H6O", "CCO", "64-17-5", 0.789),
    ("Ethylacetat", "Essigsäureethylester, EtOAc, EE", "C4H8O2", "CCOC(C)=O", "141-78-6", 0.902),  # de
    ("n-Heptan", "", "C7H16", "CCCCCCC", "142-82-5", 0.684),
    ("n-Hexan", "", "C6H14", "CCCCCC", "110-54-3", 0.659),
    ("Isopropanol", "2-Propanol, iPrOH", "C3H8O", "CC(C)O", "67-63-0", 0.785),
    ("Methanol", "MeOH", "CH4O", "CO", "67-56-1", 0.791),
    ("MTBE", "Methyl-tert-butylether", "C5H12O", "COC(C)(C)C", "1634-04-4", 0.740),  # de
    ("NMP", "N-Methyl-2-pyrrolidon", "C5H9NO", "CN1CCCC1=O", "872-50-4", 1.028),
    ("n-Pentan", "", "C5H12", "CCCCC", "109-66-0", 0.626),
    ("Petrolether", "PE", "", "", "", None),
    ("Pyridin", "", "C5H5N", "c1ccncc1", "110-86-1", 0.982),
    ("THF", "Tetrahydrofuran", "C4H8O", "C1CCOC1", "109-99-9", 0.889),
    ("Toluol", "", "C7H8", "Cc1ccccc1", "108-88-3", 0.867),
    ("Wasser", "H2O", "H2O", "O", "7732-18-5", 0.998),
    ("Xylol", "Isomerengemisch", "C8H10", "", "1330-20-7", 0.864),  # de
)
VORAUSWAHL = [Stoff(role=LOESUNGSMITTEL, name=n, formula=f, smiles=s, cas=c, density=d,
                    density_source=merke("Tabellenwert, etwa 20 °C") if d else "") for n, _, f, s, c, d in _LOESUNGSMITTEL]
WEITERE_NAMEN = {s or n: weitere for n, weitere, _, s, _, _ in _LOESUNGSMITTEL}  # nach SMILES, ohne Struktur nach Name


# Abkürzungen, die sich auch als SMILES oder Summenformel lesen lassen („NBS“ wäre H2N–BH–SH).
# shortcut: feste Liste; fehlt eine, die auch SMILES ist, zeigt der Dialog die falsche Struktur, dann hier ergänzen
KUERZEL = {
    "NBS": "O=C1CCC(=O)N1Br", "NCS": "O=C1CCC(=O)N1Cl", "NIS": "O=C1CCC(=O)N1I", "PCC": "c1cc[nH+]cc1.[O-][Cr](=O)(=O)Cl",
    "BOC": "CC(C)(C)OC(=O)OC(=O)OC(C)(C)C", "CDI": "O=C(n1ccnc1)n1ccnc1", "DCC": "C(=NC1CCCCC1)=NC1CCCCC1",
    "DIC": "CC(C)N=C=NC(C)C", "DBU": "C1CCC2=NCCCN2CC1", "BPO": "O=C(OOC(=O)c1ccccc1)c1ccccc1", "CSI": "O=C=NS(=O)(=O)Cl",
    "BOP": "CN(C)[P+](On1nnc2ccccc21)(N(C)C)N(C)C.F[P-](F)(F)(F)(F)F", "COD": "C1=CCCC=CCC1", "HFIP": "OC(C(F)(F)F)C(F)(F)F"}


def namensfrage(s: Stoff) -> str:
    """PubChem-Adresse, die den Namen zu einem Stoff ohne Namen liefert; leer, wenn es nichts Eindeutiges zu fragen gibt."""
    if s.name.strip():
        return ""
    if s.smiles.strip():
        try:
            art, frage = "inchikey", mol.parse_local(s.smiles, "smiles").inchikey
        except ValueError:
            return ""
    else:  # „KOH“ ist eindeutig, hinter C2H6O stecken mehrere Stoffe
        art, frage = "name", "" if re.search(r"C\d*[HD]", s.formula) else s.formula.strip()
    return mol.PUG.format(ns=art, q=urllib.parse.quote(frage, safe="")) if frage else ""


def lies_name(antwort: str, s: Stoff) -> tuple[str, int] | None:
    """Name und PubChem-Nummer aus der Antwort auf ``namensfrage``."""
    treffer = mol._properties(antwort)
    if not treffer:
        return None
    if not s.smiles.strip():  # nach der Formel gesucht: genau ein Treffer mit derselben Molmasse
        masse = mol.parse_local(treffer[0].get("SMILES") or treffer[0]["ConnectivitySMILES"], "smiles").mass
        if len(treffer) > 1 or abs(masse - ansatz.formula_mass(s.formula)) > 0.1:
            return None
    titel, iupac = treffer[0].get("Title") or "", treffer[0].get("IUPACName") or ""
    if re.fullmatch(r"(CID )?\d+|[A-Z]{3,}[-_ ]?\d{4,}\S*", titel):  # Katalognummer wie „SCHEMBL12345“
        titel = ""
    return (titel or iupac, int(treffer[0]["CID"])) if titel or iupac else None


CACTUS = "https://cactus.nci.nih.gov/chemical/structure/InChIKey={key}/{was}"


def cactus(s: Stoff, was: str, fetch) -> list[str]:
    """Zweite Quelle neben PubChem (US-Krebsinstitut): ``was`` ist „iupac_name“ oder „cas“. Leer, wenn der Stoff dort fehlt oder
    keine Struktur hat; ``ConnectionError`` ohne Netz. Gesendet wird nur der InChIKey."""
    if not s.smiles.strip():
        return []
    try:
        antwort = fetch(CACTUS.format(key=mol.parse_local(s.smiles, "smiles").inchikey, was=was))
    except (LookupError, ValueError):
        return []
    except ConnectionError as e:
        if str(e) == "HTTP 500":  # so antwortet CACTUS auf unbekannte Stoffe
            return []
        raise
    return [] if "<" in antwort else list(dict.fromkeys(z.strip() for z in antwort.splitlines() if z.strip()))


def bilde_name(s: Stoff) -> str:
    """Englischer Name nach den IUPAC-Regeln, ohne Netz aus der Struktur gebildet (NISPO); leer, wenn das nicht geht."""
    # shortcut: über 70 Atome (ohne H) kein Name, weil die Rechnung hier nicht abzubrechen ist
    if not s.smiles.strip() or mol.mol(mol.parse_local(s.smiles, "smiles")).GetNumHeavyAtoms() > 70:
        return ""
    try:
        from nispo import smiles_to_iupac
    except ImportError:
        return ""
    # ohne Zeitgrenze: sonst startet NISPO sys.executable neu, im gebauten Programm also ein zweites Laborjournal
    return smiles_to_iupac(s.smiles, timeout_seconds=None)


def hole_name(s: Stoff, url: str, fetch) -> tuple[str, int | None, str]:
    """(``name``, ``cid``, ``name_auto``): erst von PubChem (``url`` aus ``namensfrage``), dann von CACTUS (ohne Nummer), sonst
    aus der Struktur gebildet. ``LookupError``: nichts davon ging; ``ConnectionError``: eine Quelle antwortet nicht, später noch einmal."""
    fund = stoerung = None
    try:
        fund = lies_name(fetch(url), s)
    except ConnectionError as e:
        stoerung = e
    except (LookupError, ValueError):
        pass
    if fund:
        return *fund, ""
    if namen := cactus(s, "iupac_name", fetch):
        return namen[0], None, ""
    if stoerung:
        raise stoerung
    if name := bilde_name(s):
        return name, None, name
    raise LookupError(url)


_EINHEITEN = {
    "masse": {"": ("mg", 1), "mg": ("mg", 1), "g": ("g", 1), "kg": ("g", 1000), "µg": ("mg", 0.001)},
    "volumen": {"": ("ml", 1), "ml": ("ml", 1), "µl": ("ul", 1), "l": ("ml", 1000)},
    "n": {"": ("n", 1), "mmol": ("n", 1), "mol": ("n", 1000), "µmol": ("n", 0.001)},
    "eq": {"": ("eq", 1), "äq": ("eq", 1), "äq.": ("eq", 1), "eq": ("eq", 1), "eq.": ("eq", 1), "equiv": ("eq", 1),  # de
           "equiv.": ("eq", 1), "mol-%": ("molpct", 1), "mol%": ("molpct", 1), "mol %": ("molpct", 1), "%": ("molpct", 1)},
}


def lies_menge(text: str, groesse: str) -> tuple[str, float | None]:
    """„1,2 g“ → ``("g", 1.2)``; ohne Einheit gelten mg, mL, mmol bzw. Äquivalente. Leer löscht die Vorgabe."""
    text = text.strip()
    if not text:
        return "", None
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?|[.,]\d+)\s*(\D*)", text)
    einheit = None
    if m:
        name = m[2].lower().replace("μ", "µ").strip()
        einheit = _EINHEITEN[groesse].get(name) or _EINHEITEN[groesse].get(name.replace("u", "µ"))  # „uL“, aber „equiv“
    if einheit is None or not (wert := float(m[1].replace(",", "."))):
        beispiel = sprache.komma(dict(masse="1.2 g", volumen="250 µL", n="5 mmol", eq="1.1")[groesse])
        raise ValueError(t("Nicht lesbar: „{eingabe}“ (Beispiel: {beispiel})", eingabe=text, beispiel=beispiel))
    return einheit[0], wert * einheit[1]


def rechne(rows: list[Stoff]) -> ansatz.Result:
    return ansatz.calculate(rows, next((i for i, r in enumerate(rows) if r.ref), None))


def konzentration(rows: list[Stoff]) -> tuple[str, str] | None:
    """Konzentration des Ansatzes („0,50 mol/L“) und die Rechnung dazu: Stoffmenge des Bezugs durch die Volumen der Lösungsmittel
    und der Lösungen (deren Lösungsmittel ist mit im Kolben). Reine flüssige Stoffe zählen nicht. ``None``, solange der Bezug
    keine Menge hat oder ein Volumen fehlt, denn dann käme eine zu hohe Zahl heraus."""
    res = rechne(rows)
    teile = [(r, o.volume) for r, o in zip(rows, res.rows) if r.role != PRODUKT and (r.role == LOESUNGSMITTEL or r.conc is not None)]
    if not res.n_ref or any(v is None for _, v in teile) or not (gesamt := sum(v for _, v in teile)):
        return None
    wert = f"{ansatz.sig(res.n_ref / gesamt, 2, sprache.deutsch())} mol/L"  # mmol durch mL
    name = sprache.label(next(r for r in rows if r.ref))
    summe = " + ".join(f"{sprache.label(r)}{f' ({loesung(r)})' if r.conc is not None else ''} {ansatz.volume_text(v, sprache.deutsch())}"
                       for r, v in teile)
    return wert, t("{n} mmol {name} (1 Äq.) in {volumen}: {summe}", n=ansatz.sig(res.n_ref, 3, sprache.deutsch()), name=name,
                   volumen=ansatz.volume_text(gesamt, sprache.deutsch()), summe=summe)


def setze_bezug(rows: list[Stoff], neu: Stoff | None) -> None:
    """Bezug wechseln, ohne eine Menge zu ändern: der neue Bezug bekommt seine Stoffmenge als Vorgabe, die
    Äquivalente der übrigen Zeilen werden umgerechnet."""
    res = rechne(rows)
    eq = None
    if neu is not None:
        out = next(o for r, o in zip(rows, res.rows) if r is neu)
        eq = out.eq
        if neu.given in ("eq", "molpct"):
            if neu.value and eq is None:  # noch keine Mengen eingetragen
                eq = neu.value * (0.01 if neu.given == "molpct" else 1)
            neu.given, neu.value = ("n", out.n) if out.n else ("", None)
    for r in rows:
        r.ref = r is neu
        if eq and r.given in ("eq", "molpct") and r.value is not None:
            r.value /= eq


def _ersatzbezug(rows: list[Stoff], weg: Stoff) -> None:
    if weg.ref:
        setze_bezug(rows, next((r for r in rows if r is not weg and r.role == EDUKT), None))


def skaliere(rows: list[Stoff], faktor: float) -> None:
    """Alle eingetragenen Mengen mal ``faktor``; Äquivalente und die isolierte Ausbeute bleiben."""
    for r in rows:
        if r.role != PRODUKT and r.value is not None and r.given not in ("eq", "molpct"):
            r.value = float(f"{r.value * faktor:.10g}")


def entferne(rows: list[Stoff], s: Stoff) -> None:
    _ersatzbezug(rows, s)
    rows[:] = [r for r in rows if r is not s]


def setze_ein(rows: list[Stoff], s: Stoff, rolle: str, platz: int | None = None) -> None:
    """Neuen Stoff in eine Gruppe setzen oder einen vorhandenen dorthin verschieben (``platz`` innerhalb der Gruppe)."""
    vorhanden = any(r is s for r in rows)
    if vorhanden:
        if rolle in (LOESUNGSMITTEL, PRODUKT):
            _ersatzbezug(rows, s)
        if platz is not None and s.role == rolle:
            platz -= next(i for i, r in enumerate(r for r in rows if r.role == rolle) if r is s) < platz
        rows[:] = [r for r in rows if r is not s]
        if PRODUKT in (rolle, s.role) and rolle != s.role:
            s.given, s.value = "", None  # isolierte Ausbeute ist keine Einwaage und umgekehrt
    if rolle == EDUKT and s.value is None and not (s.role == EDUKT and vorhanden):
        s.given, s.value = "eq", 1.0  # Edukte zählen 1 Äquivalent, bis etwas anderes eingetragen wird
    s.role = rolle
    gruppen = {g: [r for r in rows if r.role == g] for g in GRUPPEN}
    gruppen[rolle].insert(len(rows) if platz is None else platz, s)
    rows[:] = [r for g in gruppen.values() for r in g]
    if rolle == EDUKT and not any(r.ref for r in rows):
        setze_bezug(rows, s)


# ------------------------------------------------------------------ Experiment
def jetzt() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# nur Schritte, deren Dauer zählt
SCHRITTE = (merke("Rühren"), merke("Refluxieren"), merke("Erhitzen"), merke("Abkühlen lassen"), merke("Kühlen im Eisbad"),
            merke("Auftauen lassen"), merke("Zutropfen"), merke("Entgasen"), merke("Kristallisieren lassen"), merke("Destillieren"),
            merke("Trocknen im Vakuum"))
NICHT_REAKTION = {"Entgasen", "Kristallisieren lassen", "Destillieren", "Trocknen im Vakuum"}  # de: davor oder Aufarbeitung


@dataclass
class Schritt:
    text: str = ""
    temperatur: str = ""
    start: str = ""  # leer = noch nicht begonnen (aus einer duplizierten Reaktion)
    ende: str = ""  # leer = läuft noch
    soll: int = 0  # Wecker nach so vielen Sekunden, 0 = keiner

    def dauer(self) -> str:
        if not self.start:
            return ""
        ende = datetime.fromisoformat(self.ende) if self.ende else datetime.now().astimezone()
        return uhr(max(0, int((ende - datetime.fromisoformat(self.start)).total_seconds())))

    def abgelaufen(self) -> bool:
        return bool(self.soll and self.start and not self.ende
                    and (datetime.now().astimezone() - datetime.fromisoformat(self.start)).total_seconds() >= self.soll)


def grad(text: str) -> str:
    """„-78“ oder „0 Grad“ → „−78 °C“, „0 °C“; alles andere bleibt, wie es ist."""
    if m := re.fullmatch(r"([-−–]?)\s*(\d+(?:[.,]\d+)?)\s*(?:°\s*C?|C|Grad)?", text.strip(), re.I):
        return f"{'−' if m[1] else ''}{m[2]} °C"
    return text.strip()


def aus_schritten(schritte: list[Schritt]) -> tuple[str, str]:
    """Temperatur („−78 °C → 0 °C“) und Zeit (Summe der beendeten Schritte) der Reaktion. Solange ein Schritt läuft, steht
    die Zeit noch nicht fest und bleibt leer."""
    schritte = [s for s in schritte if s.text not in NICHT_REAKTION]
    temperaturen: list[str] = []
    for x in filter(None, (grad(s.temperatur) for s in schritte)):
        if not temperaturen or temperaturen[-1].split("→")[-1].strip() != x:
            temperaturen.append(x)
    s = sum((datetime.fromisoformat(x.ende) - datetime.fromisoformat(x.start)).total_seconds()
            for x in schritte if x.start and x.ende)
    if not s or any(x.start and not x.ende for x in schritte):
        zeit = ""
    elif s < 60:
        zeit = f"{s:.0f} s"
    else:
        h, m = divmod(round(s / 60), 60)
        zeit = " ".join(filter(None, (f"{h} h" if h else "", f"{m} min" if m else "")))
    return " → ".join(temperaturen), zeit


def uhr(s: int) -> str:
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def lies_dauer(text: str) -> int:
    """„30 min“, „1,5 Stunden“, „1 h 30 min“, „1h30“, „1:30“ (h:min) → Sekunden; eine bloße Zahl sind Minuten, leer ist 0."""
    dauer = text.strip().lower().replace(",", ".")
    if m := re.fullmatch(r"(\d+):(\d\d)", dauer):
        return int(m[1]) * 3600 + int(m[2]) * 60
    dauer = re.sub(r"(h|std\.?|stunden?)\s*(\d\d?)$", r"\1 \2min", dauer)  # „1h30“
    if re.fullmatch(r"[\d.]+", dauer):
        dauer += "min"
    faktor = {"s": 1, "sek": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1, "min": 60, "mins": 60, "minute": 60,
              "minutes": 60, "h": 3600, "std": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600, "d": 86400,
              "day": 86400, "days": 86400, "sekunde": 1, "sekunden": 1, "minuten": 60, "stunde": 3600, "stunden": 3600,
              "tag": 86400, "tage": 86400}
    teil = rf"(\d+(?:\.\d+)?)\s*({'|'.join(sorted(faktor, key=len, reverse=True))})(?![^\W\d_])\.?\s*"
    if dauer and not re.fullmatch(f"(?:{teil})+", dauer):
        raise ValueError(t("Dauer nicht lesbar: „{eingabe}“ (Beispiele: 30 min, 1,5 h, 1 h 30 min)", eingabe=text))
    sekunden = sum(float(z) * faktor[e] for z, e in re.findall(teil, dauer))
    if sekunden > 30 * 86400:  # Vertipper wie „9999999 d“
        raise ValueError(t("Wecker höchstens 30 Tage: „{eingabe}“", eingabe=text))
    return round(sekunden)


@dataclass
class DC:
    """Dünnschichtchromatogramm; Fotos liegen bei den Messdaten."""
    zeit: str = ""
    laufmittel: str = ""
    detektion: str = ""
    rf: str = ""
    ergebnis: str = ""
    # gezeichnete Platte (dcplatte.py), alles als Verhältnisse; leer = keine
    bahnen: list[str] = field(default_factory=list)
    flecken: list[list] = field(default_factory=list)  # [Bahn, Rf, x]
    foto: str = ""  # Dateiname in Daten/, leer = gezeichnet
    linien: list[float] = field(default_factory=list)  # [Front, Start] auf dem Foto
    bahn_x: list[float] = field(default_factory=list)


# Art → zugehörige Angaben (Feld, Beschriftung); eine Bemerkung gibt es bei jeder Art
AUFREINIGUNGEN = {
    merke("Säulenchromatographie"): (("kieselgel", merke("Kieselgel")), ("loesungsmittel", merke("Laufmittel"))),
    merke("Umkristallisation"): (("loesungsmittel", merke("Lösungsmittel")), ("temperatur", merke("Temperatur"))),
    merke("Destillation"): (("temperatur", merke("Siedepunkt")), ("druck", merke("Druck"))),
    merke("Extraktion"): (("loesungsmittel", merke("Lösungsmittel")), ("anzahl", merke("Wie oft")), ("volumen", merke("Volumen"))),
    merke("Filtration"): (),
    merke("Sublimation"): (),
    merke("Sonstige"): (),
}


SAEULE = next(iter(AUFREINIGUNGEN))


def _titel(text: str, im_satz: bool) -> str:
    """Englisch mitten im Satz klein („silica gel: 25 g“); deutsche Hauptwörter bleiben groß."""
    text = t(text)
    return text[:1].lower() + text[1:] if im_satz and not sprache.deutsch() else text


@dataclass
class Aufreinigung:
    """Angaben als freier Text; die zu einer anderen Art gehörenden bleiben beim Wechsel erhalten."""
    art: str = SAEULE
    kieselgel: str = ""
    loesungsmittel: str = ""  # auch Laufmittel
    temperatur: str = ""  # auch Siedepunkt
    druck: str = ""
    anzahl: str = ""
    volumen: str = ""
    bemerkung: str = ""
    # nur Säule (saeule.py)
    rohmasse: str = ""
    durchmesser: str = ""
    fraktion: str = ""  # Volumen je Fraktion
    fraktionen: list[list[str]] = field(default_factory=list)  # [Nummern, Inhalt, Masse]

    def saeule(self, im_satz: bool = False) -> str:
        """Was im Fenster „Säule“ steht, ohne die einzelnen Fraktionen."""
        return "; ".join(f"{_titel(titel, im_satz)} {dezimal(wert)}" for titel, wert in (
            (merke("Rohprodukt"), self.rohmasse), (merke("Säule Ø"), self.durchmesser), (merke("Fraktionen zu"), self.fraktion)) if wert)

    def angaben(self, im_satz: bool = False) -> str:
        teile = [f"{_titel(titel, im_satz)}: {wert if feld == 'loesungsmittel' else dezimal(wert)}"  # „1,4-Dioxan“ bleibt
                 for feld, titel in AUFREINIGUNGEN.get(self.art, ()) if (wert := getattr(self, feld))]
        return "; ".join(filter(None, [*teile, self.saeule(im_satz) if self.art == SAEULE else ""]))


@dataclass
class Baustein:
    """Textbaustein für die Durchführung; „…“ markiert, was noch einzutragen ist."""
    name: str = ""
    text: str = ""


# gelten, bis im Journal zum ersten Mal ein Baustein gespeichert, umbenannt oder gelöscht wird
BAUSTEINE = (
    Baustein(merke("Vorlegen unter Schutzgas"),
             merke("Im ausgeheizten Kolben wurde … unter …-Atmosphäre in trockenem … (… mL) vorgelegt.")),
    Baustein(merke("Zutropfen unter Eiskühlung"), merke("Unter Eiskühlung (0 °C) wurde … über … min zugetropft.")),
    Baustein(merke("Rühren"), merke("Die Reaktionsmischung wurde … h bei … gerührt.")),
    Baustein(merke("Quenchen mit NH₄Cl"),
             merke("Die Reaktion wurde vorsichtig durch Zugabe von ges. wässriger NH₄Cl-Lösung (… mL) beendet.")),
    Baustein(merke("Extrahieren"), merke("Die Phasen wurden getrennt und die wässrige Phase …-mal mit … (je … mL) extrahiert.")),
    Baustein(merke("Trocknen und Einengen"), merke("Die vereinigten organischen Phasen wurden über Na₂SO₄ getrocknet, filtriert und "
                                                   "unter vermindertem Druck eingeengt.")),
    Baustein(merke("Säule"), merke("Das Rohprodukt wurde säulenchromatographisch an Kieselgel (Laufmittel …) gereinigt.")),
    Baustein(merke("Absaugen und Trocknen"), merke("Der Feststoff wurde abfiltriert, mit … gewaschen und im Vakuum getrocknet.")),
)


@dataclass
class Projekt:
    """Ordner in der Seitenleiste; ``eltern`` leer = oberste Ebene."""
    name: str
    eltern: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    nummern: dict[str, str] = field(default_factory=dict)  # Stoffnummern der Arbeit (nummern.py), zählen nur ganz oben


@dataclass
class Literatur:
    link: str = ""  # vollständige Adresse, bei DOI https://doi.org/…
    text: str = ""

    @classmethod
    def lies(cls, eingabe: str) -> "Literatur":
        """DOI (auch als „doi:…“ oder Verlagsadresse), Internetadresse oder freie Angabe wie „Organikum, S. 500“."""
        t = eingabe.strip()
        if not re.search(r"\s", t) or t.lower().startswith("doi"):
            if m := re.search(r"10\.\d{4,9}/[^\s?#]+", t):
                doi = m[0].rstrip(".,;")
                return cls("https://doi.org/" + re.sub(r"/(full|pdf|abstract|epdf)$", "", doi))
            if re.match(r"https?://", t):
                return cls(t)
        return cls(text=t)

    @property
    def doi(self) -> str:
        return self.link.removeprefix("https://doi.org/") if self.link.startswith("https://doi.org/") else ""


WIKIDATA = "https://www.wikidata.org/w/api.php?format=json&action="


def deutsch_cid(name: str, fetch) -> int | None:
    """PubChem-Nummer zu einem deutschen Stoffnamen über Wikidata; PubChem selbst kennt „Essigsäure“ nicht.
    Nur genau passende Namen oder Zweitnamen zählen: lieber nichts als der falsche Stoff."""
    antwort = json.loads(fetch(WIKIDATA + "wbsearchentities&language=de&uselang=de&type=item&limit=7&search="
                               + urllib.parse.quote(name, safe="")))
    ids = [t["id"] for t in antwort["search"] if t.get("match", {}).get("text", "").casefold() == name.casefold()]
    if not ids:
        return None
    eintraege = json.loads(fetch(WIKIDATA + "wbgetentities&props=claims&ids=" + "%7C".join(ids)))["entities"]
    for i in ids:  # Reihenfolge der Suche: bester Treffer zuerst
        cids = [int(a["mainsnak"]["datavalue"]["value"]) for a in eintraege[i].get("claims", {}).get("P662", [])
                if a.get("rank") != "deprecated" and "datavalue" in a["mainsnak"]]
        if cids:
            return min(cids)  # die kleinste Nummer ist der Stammeintrag, nicht Isotope oder Sonderformen
    return None


def zitat(antwort: str) -> str:
    """Crossref-Antwort → „Autoren, Titel, Zeitschrift Jahr, Band, Seiten“."""
    d = json.loads(antwort)["message"]
    autoren = [" ".join(x for x in (a.get("given"), a.get("family") or a.get("name")) if x) for a in d.get("author", [])]
    if len(autoren) > 3:
        autoren = [autoren[0] + " et al."]
    jahr = str(((d.get("issued") or {}).get("date-parts") or [[None]])[0][0] or "")
    zeitschrift = ((d.get("short-container-title") or d.get("container-title") or [""])[0] + " " + jahr).strip()
    titel = re.sub(r"<[^>]+>", "", (d.get("title") or [""])[0])
    return ", ".join(x for x in ("; ".join(autoren), titel, zeitschrift, d.get("volume"), d.get("page")) if x)


def _bekannt(cls, d: dict) -> dict:
    return {f.name: d[f.name] for f in fields(cls) if f.name in d}


@dataclass
class NmrUmsatz:
    """Umsatz (und mit internem Standard die NMR-Ausbeute) samt den gewählten Signalen; Integrale relativ zueinander."""
    spektrum: str = ""
    edukt: str = ""  # z. B. „δ 4,68 (s)“
    edukt_integral: float = 0.0
    edukt_h: int = 0
    produkt: str = ""
    produkt_integral: float = 0.0
    produkt_h: int = 0
    umsatz: float = 0.0  # %
    standard: str = ""  # leer = ohne internen Standard
    standard_integral: float = 0.0
    standard_h: int = 0
    standard_mmol: float = 0.0
    theo_mmol: float = 0.0  # theoretische Stoffmenge des Produkts beim Berechnen
    produktname: str = ""
    ausbeute: float | None = None  # NMR-Ausbeute in %, nie die isolierte


@dataclass
class Experiment:
    id: str
    name: str = ""
    angelegt: str = field(default_factory=jetzt)
    status: str = STATUS[0]
    temperatur: str = ""
    zeit: str = ""
    text: str = ""
    rows: list[Stoff] = field(default_factory=list)
    schritte: list[Schritt] = field(default_factory=list)
    analysen: dict[str, str] = field(default_factory=dict)  # Dateiname in Daten/ → Bezeichnung
    projekt: str = ""  # Kennung des Projekts, leer = ohne
    literatur: list[Literatur] = field(default_factory=list)
    dc: list[DC] = field(default_factory=list)
    sicherheit: str = ""  # nicht mehr angezeigt; bleibt, damit alte Einträge nicht verloren gehen
    aufreinigungen: list[Aufreinigung] = field(default_factory=list)
    nmr_umsatz: NmrUmsatz | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "Experiment":
        e = cls(**_bekannt(cls, d))
        e.rows = [Stoff.from_dict(r) for r in e.rows]
        e.schritte = [Schritt(**_bekannt(Schritt, s)) for s in e.schritte]
        e.literatur = [Literatur(**_bekannt(Literatur, x)) for x in e.literatur]
        e.dc = [DC(**_bekannt(DC, x)) for x in e.dc]
        e.aufreinigungen = [Aufreinigung(**_bekannt(Aufreinigung, x)) for x in e.aufreinigungen]
        if e.nmr_umsatz is not None:
            e.nmr_umsatz = NmrUmsatz(**_bekannt(NmrUmsatz, e.nmr_umsatz))
        return e

    def bedingungen(self) -> tuple[str, str]:
        """Temperatur und Zeit; ein leeres Feld ergibt sich aus den Zeitschritten. Wird so nie gespeichert."""
        temperatur, zeit = aus_schritten(self.schritte)
        return self.temperatur or temperatur, self.zeit or zeit

    def schema(self, nummern: dict[str, str] | None = None) -> str:
        """Reaktionsschema als SVG; ``ValueError``, solange weder Edukt noch Produkt da ist."""
        je_zeile = []
        if nummern:
            from .nummern import nummer  # nummern.py baut auf diesem Modul auf

            je_zeile = [nummer(nummern, r) for r in self.rows]
        return schema.svg(self.rows, rechne(self.rows), *self.bedingungen(), je_zeile)


def vorschlag(e: Experiment) -> str:
    """Name für die Anzeige, solange keiner eingetragen ist: nach dem Produkt, sonst dem Edukt. Wird nie gespeichert."""
    for rolle, text in ((PRODUKT, merke("Synthese von {stoff}")), (EDUKT, merke("Umsetzung von {stoff}"))):
        for r in e.rows:
            if r.role == rolle and (stoff := r.name.strip() or r.formula.strip()):
                return t(text, stoff=sprache.stoffname(stoff))
    return ""


def anzeigename(e: Experiment, sonst: str | None = None) -> str:
    return e.name or vorschlag(e) or (t("Ohne Namen") if sonst is None else sonst)


# ------------------------------------------------------------------ Ablage
MARKE = "geloescht.json"  # liegt neben Gelöschtem im Papierkorb: wann und von welcher Reaktion


def _markiere(korb: Path, e: Experiment, **mehr) -> None:
    with suppress(OSError):  # das Löschen selbst ist schon geschehen; ohne Marke gilt die Ordnerzeit
        write_text(korb / MARKE, json.dumps({"zeit": jetzt(), "angelegt": e.angelegt, **mehr}, ensure_ascii=False))


# EPR-Messungen bestehen aus zwei gleichnamigen Dateien; eine allein ist nicht lesbar
BEGLEITER = {".spc": ".par", ".par": ".spc", ".dsc": ".dta", ".dta": ".dsc"}


def freier_name(ziel_dir: Path, name: str, ordner: bool) -> Path:
    """``ziel_dir / name``, bei Bedarf mit „(2)“ …: nie etwas überschreiben."""
    ziel, n = ziel_dir / name, 2
    while ziel.exists():
        ziel = ziel_dir / (f"{name} ({n})" if ordner else f"{Path(name).stem} ({n}){Path(name).suffix}")
        n += 1
    return ziel


def stand_zeit(p: Path) -> datetime:
    return datetime.strptime(p.stem, "%Y%m%d-%H%M%S")


NMR_AUSWERTUNG = "NMR gemeinsam.aprog"  # eine Auswertung für alle NMR-Spektren einer Reaktion


class Journal:
    def __init__(self, ordner: Path) -> None:
        self.ordner = Path(ordner)
        self.experimente: dict[str, Experiment] = {}
        self.fehler: list[str] = []  # nicht lesbare Dateien; sie werden nie überschrieben
        self._basis.mkdir(parents=True, exist_ok=True)
        # shortcut: alle Experimente liegen im Speicher, Index nachrüsten ab einigen tausend Reaktionen
        for f in sorted(self._basis.glob("*/reaktion.json")):
            try:
                e = Experiment.from_dict(json.loads(f.read_text(encoding="utf-8")))
                e.id = f.parent.name
                datetime.fromisoformat(e.angelegt)  # sonst bräche später die ganze Liste ab
                self.experimente[e.id] = e
            except (OSError, ValueError, TypeError, AttributeError) as err:
                self.fehler.append(f"{f}: {err}")
        self._beschaedigt: set[str] = set()
        self.molekuele: list[Stoff] = self._lies("molekuele.json", Stoff.from_dict)
        self.projekte: list[Projekt] = self._lies("projekte.json", lambda d: Projekt(**_bekannt(Projekt, d)))
        self.bausteine: list[Baustein] = (self._lies("bausteine.json", lambda d: Baustein(**_bekannt(Baustein, d)))
                                          if (self.ordner / "bausteine.json").exists()
                                          else [Baustein(t(b.name), t(b.text)) for b in BAUSTEINE])

    @property
    def _basis(self) -> Path:
        return self.ordner / "Experimente"

    def _lies(self, name: str, lies) -> list:
        datei = self.ordner / name
        if not datei.exists():
            return []
        try:
            return [lies(d) for d in json.loads(datei.read_text(encoding="utf-8"))]
        except (OSError, ValueError, TypeError, AttributeError) as err:
            self._beschaedigt.add(name)
            self.fehler.append(f"{datei}: {err}")
            return []

    def _schreibe(self, name: str, eintraege: list) -> None:
        if name in self._beschaedigt:
            raise OSError(t("{datei} ist beschädigt und wird nicht überschrieben.", datei=self.ordner / name))
        write_text(self.ordner / name, json.dumps([asdict(x) for x in eintraege], ensure_ascii=False, indent=1))

    # -------------------------------------------------------------- Projekte
    def speichere_projekte(self) -> None:
        self._schreibe("projekte.json", self.projekte)

    def pfad(self, projekt: str) -> list[Projekt]:
        """Projekt mit seinen übergeordneten, oberstes zuerst; leer bei unbekannter Kennung."""
        nach_id, weg = {p.id: p for p in self.projekte}, []
        while (p := nach_id.get(projekt)) and p not in weg:
            weg.insert(0, p)
            projekt = p.eltern
        return weg

    def verschiebe_projekt(self, p: Projekt, eltern: str) -> bool:
        """``False``, wenn das Ziel im Projekt selbst liegt."""
        if p in self.pfad(eltern):
            return False
        p.eltern = eltern
        self.speichere_projekte()
        return True

    def ist_leer(self, p: Projekt) -> bool:
        return not (any(q.eltern == p.id for q in self.projekte) or any(e.projekt == p.id for e in self.experimente.values()))

    def freie_nummer(self) -> str:
        """Nächste Nummer; auch die im Papierkorb bleiben vergeben."""
        nummern = [int(m[1]) for d in (self._basis, self.ordner / "Papierkorb") if d.is_dir()
                   for p in d.iterdir() if (m := re.match(r"LJ-(\d+)", p.name))]
        return f"LJ-{max(nummern, default=0) + 1:03d}"

    def neu(self, name: str = "", projekt: str = "", **felder) -> Experiment:
        e = Experiment(self.freie_nummer(), name, projekt=projekt, **felder)
        (self._basis / e.id).mkdir()
        self.speichere(e)
        self.experimente[e.id] = e
        return e

    def dupliziere(self, e: Experiment, projekt: str, alles: bool) -> Experiment:
        """Neue Reaktion aus einer vorhandenen: Stoffe und Bedingungen, mit ``alles`` auch Einwaagen, Protokollschritte,
        Aufreinigung, Durchführung und Literatur. Ausbeute, Zeiten und Messdaten gehören zum alten Ansatz und kommen nie mit."""
        rows = [replace(r) if alles and r.role != PRODUKT else replace(r, given="", value=None) for r in e.rows]
        for r in rows:
            if r.role == PRODUKT:
                r.aussehen = r.schmelzpunkt = r.herkunft = ""
            if r.role == EDUKT and not r.ref and r.value is None:
                r.given, r.value = "eq", 1.0
        weiteres = dict(text=e.text, schritte=[Schritt(s.text, s.temperatur, soll=s.soll) for s in e.schritte],
                        aufreinigungen=[replace(x, rohmasse="", fraktionen=[]) for x in e.aufreinigungen],
                        literatur=[replace(x) for x in e.literatur]) if alles else {}
        # ohne die Schritte gingen Angaben verloren, die nur dort stehen
        temperatur, zeit = (e.temperatur, e.zeit) if alles else e.bedingungen()
        return self.neu(e.name, projekt, rows=rows, temperatur=temperatur, zeit=zeit, sicherheit=e.sicherheit, **weiteres)

    def speichere(self, e: Experiment) -> None:
        self._merke_stand(e)
        write_text(self._basis / e.id / "reaktion.json", json.dumps(asdict(e), ensure_ascii=False, indent=1))

    def geaendert(self, e: Experiment) -> datetime:
        """Zeitpunkt der letzten Änderung."""
        try:
            return datetime.fromtimestamp((self._basis / e.id / "reaktion.json").stat().st_mtime)
        except OSError:  # Datei gerade nicht erreichbar (Cloud-Abgleich)
            return datetime.fromisoformat(e.angelegt)

    # -------------------------------------------------------------- frühere Stände
    def staende(self, e: Experiment) -> list[Path]:
        """Frühere Stände, neuester zuerst; der Dateiname ist der Zeitpunkt des Standes."""
        return sorted((self._basis / e.id / "Verlauf").glob("*.json"), reverse=True)

    def _merke_stand(self, e: Experiment, immer: bool = False) -> None:
        """Vor dem Überschreiben den alten Stand aufheben, höchstens alle 30 Minuten."""
        datei = self._basis / e.id / "reaktion.json"
        letzte = next(iter(self.staende(e)), None)
        if not datei.exists() or not immer and letzte and datetime.now() - stand_zeit(letzte) < timedelta(minutes=30):
            return
        try:
            letzte_zeit = datetime.fromtimestamp(datei.stat().st_mtime)
            ziel = datei.parent / "Verlauf" / f"{letzte_zeit:%Y%m%d-%H%M%S}.json"
            ziel.parent.mkdir(exist_ok=True)
            shutil.copy2(datei, ziel)
        except OSError:
            if immer:
                raise  # sonst geht Speichern vor: nächster Versuch beim nächsten Mal

    def stelle_stand_her(self, e: Experiment, stand: Path) -> Experiment:
        """Der jetzige Stand wird vorher selbst aufgehoben. Projekt und Messdaten bleiben, wie sie sind."""
        neu = Experiment.from_dict(json.loads(stand.read_text(encoding="utf-8")))
        neu.id, neu.projekt, neu.analysen = e.id, e.projekt, {**neu.analysen, **e.analysen}
        self._merke_stand(e, immer=True)
        self.speichere(neu)
        self.experimente[e.id] = neu
        return neu

    def loesungsmittel(self) -> list[Stoff]:
        """Vorschläge für Lösungsmittel: schon als solche verwendete zuerst, dann die übrigen der Vorauswahl."""
        benutzt = {(r.name, r.smiles) for e in self.experimente.values() for r in e.rows if r.role == LOESUNGSMITTEL}
        eigene = [s for s in self.molekuele if (s.name, s.smiles) in benutzt]
        vorhanden = {s.smiles or s.name for s in eigene if s.conc is None}
        return eigene + [s for s in VORAUSWAHL if (s.smiles or s.name) not in vorhanden]

    def speichere_molekuele(self) -> None:
        self._schreibe("molekuele.json", self.molekuele)

    def speichere_bausteine(self, neu: list[Baustein]) -> None:
        self._schreibe("bausteine.json", neu)
        self.bausteine = neu  # erst nach dem Schreiben: die Anzeige zeigt nur, was gespeichert ist

    def loesche(self, e: Experiment) -> None:
        (self.ordner / "Papierkorb").mkdir(exist_ok=True)
        # umbenennen statt shutil.move: ist eine Datei noch geöffnet, bleibt alles am Platz statt halb kopiert und halb gelöscht
        os.rename(self._basis / e.id, self.ordner / "Papierkorb" / e.id)
        _markiere(self.ordner / "Papierkorb" / e.id, e)
        del self.experimente[e.id]

    # -------------------------------------------------------------- Messdaten
    def daten(self, e: Experiment) -> Path:
        return self._basis / e.id / "Daten"

    def dateien(self, e: Experiment) -> list[Path]:
        d = self.daten(e)
        return sorted(d.iterdir(), key=lambda p: p.name.lower()) if d.is_dir() else []

    def haenge_an(self, e: Experiment, quelle: Path) -> Path:
        """Datei oder Ordner (z. B. Bruker-Experiment) in das Experiment kopieren; das Original bleibt unberührt."""
        quelle = Path(quelle).resolve()
        if self.ordner.resolve().is_relative_to(quelle):
            raise ValueError(t("Dieser Ordner enthält das Laborjournal selbst."))
        ziel_dir = self.daten(e)
        ziel_dir.mkdir(exist_ok=True)
        # Bruker nennt seine Ordner nur „1“, „10“ …: Probenname davor
        name = f"{quelle.parent.name}_{quelle.name}" if quelle.is_dir() and quelle.name.isdigit() else quelle.name
        partner = BEGLEITER.get(quelle.suffix.lower()) if quelle.is_file() else None
        if partner:  # kam schon mit der anderen Hälfte
            for p in ziel_dir.iterdir():
                if p.is_file() and p.suffix.lower() == quelle.suffix.lower() and filecmp.cmp(p, quelle, shallow=False):
                    return p
        ziel = freier_name(ziel_dir, name, quelle.is_dir())
        (shutil.copytree if quelle.is_dir() else shutil.copy2)(quelle, ziel)
        for p in quelle.parent.iterdir() if partner else ():
            if p.stem.lower() == quelle.stem.lower() and p.suffix.lower() == partner and not (zweite := ziel.with_suffix(p.suffix)).exists():
                shutil.copy2(p, zweite)
        return ziel

    def entferne_datei(self, e: Experiment, datei: Path) -> None:
        korb = self.ordner / "Papierkorb" / f"{e.id}-Daten-{datetime.now():%Y%m%d-%H%M%S-%f}"
        korb.mkdir(parents=True)
        os.rename(datei, korb / datei.name)
        auswertung = self._basis / e.id / "Auswertung" / f"{datei.name}.aprog"
        if auswertung.exists():
            shutil.move(auswertung, korb / auswertung.name)
        if (nmr := auswertung.with_name(NMR_AUSWERTUNG)).exists():
            shutil.copy2(nmr, korb)  # gilt für alle NMR-Spektren; beim nächsten Speichern fehlt das entfernte darin
        _markiere(korb, e, bezeichnung=e.analysen.pop(datei.name, ""))


# ------------------------------------------------------------------ Backup
_BACKUP = re.compile(r"Laborjournal_\d{8}-\d{6}\.zip")


def sicherungen(ziel: Path) -> list[Path]:
    """Vorhandene Backups, neueste zuerst."""
    return sorted((p for p in Path(ziel).iterdir() if _BACKUP.fullmatch(p.name)), reverse=True)


def sichere(ordner: Path, ziel: Path) -> Path:
    """Ganzes Journal als ZIP nach ``ziel`` (z. B. OneDrive-Ordner); ältere als die letzten ``BACKUPS`` entfallen."""
    ordner, ziel = Path(ordner).resolve(), Path(ziel).resolve()
    if ziel.is_relative_to(ordner):
        raise ValueError(t("Der Backup-Ordner darf nicht im Journal-Ordner liegen."))
    datei = ziel / f"Laborjournal_{datetime.now():%Y%m%d-%H%M%S}.zip"
    teil = ziel / "Laborjournal.zip.part"  # fester Name: Rest eines abgebrochenen Backups wird überschrieben
    with zipfile.ZipFile(teil, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        for p in sorted(ordner.rglob("*")):
            if p.name == "journal.lock":
                continue
            try:
                z.write(p, p.relative_to(ordner))
            except FileNotFoundError:
                if not p.name.startswith("tmp"):  # Zwischendatei des automatischen Speicherns, schon ersetzt
                    raise
    os.replace(teil, datei)
    for alt in sicherungen(ziel)[BACKUPS:]:
        alt.unlink(missing_ok=True)
    return datei


def stelle_her(datei: Path, ziel: Path) -> None:
    """Backup in einen leeren Ordner entpacken; bestehende Daten werden nie überschrieben."""
    ziel = Path(ziel)
    if ziel.exists() and any(ziel.iterdir()):
        raise ValueError(t("Bitte einen leeren Ordner wählen, damit nichts überschrieben wird."))
    with zipfile.ZipFile(datei) as z:
        if not any(n.startswith("Experimente/") for n in z.namelist()):
            raise ValueError(t("Diese ZIP-Datei ist kein Laborjournal-Backup."))
        z.extractall(ziel)
