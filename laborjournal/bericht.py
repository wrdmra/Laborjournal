"""Bericht zu einer Reaktion als Word- oder Markdown-Datei: Name, Schema, Einsatzmengen, Protokoll, DC, Durchführung, Analytik mit Fotos, Sicherheit."""

from __future__ import annotations

import re
import tempfile
from datetime import datetime
from pathlib import Path

from peakwerk import ansatz
from peakwerk.fileio import write_text

from . import gefahren, kern

BREITE = 9638  # Twips zwischen den Seitenrändern von write_docx
EMU_JE_PIXEL = 9525
BILDER = {".png", ".jpg", ".jpeg", ".bmp", ".gif"}


def lade_bild(pfad: Path, breite: int, hoehe: int):
    """Foto in Aufnahmerichtung, höchstens so groß wie angegeben; leeres ``QImage``, wenn nicht lesbar."""
    from PySide6 import QtCore, QtGui

    leser = QtGui.QImageReader(str(pfad))
    leser.setAutoTransform(True)
    quer = leser.transformation() & QtGui.QImageIOHandler.Transformation.TransformationRotate90
    g, grenze = leser.size(), QtCore.QSize(hoehe, breite) if quer else QtCore.QSize(breite, hoehe)
    if g.isValid() and (g.width() > grenze.width() or g.height() > grenze.height()):
        leser.setScaledSize(g.scaled(grenze, QtCore.Qt.AspectRatioMode.KeepAspectRatio))
    return leser.read()


def zeitpunkt(iso: str) -> str:
    return f"{datetime.fromisoformat(iso):%d.%m.%Y %H:%M}" if iso else ""


def bloecke(e: kern.Experiment, dateien: list[Path]) -> list[tuple]:
    """``("titel"|"kopf"|"text", Text)``, ``("schema",)`` und ``("tabelle", Zeilen mit Kopfzeile, Breitenanteile)``."""
    res = kern.rechne(e.rows)
    b: list[tuple] = [("titel", e.name or e.id), ("text", f"{e.id} · {zeitpunkt(e.angelegt)} · {e.status}"), ("schema",)]

    def masse(mg):
        return "" if mg is None else ansatz.mass_text(mg, True)

    def mmol(n):
        return "" if n is None else f"{ansatz.sig(n, 3, True)} mmol"

    def molmasse(m):
        return "" if m is None else f"{m:.2f}".replace(".", ",")

    def name(r):
        return ansatz.label(r) + (f" ({kern.loesung(r)})" if r.conc is not None else "")

    paare = list(zip(e.rows, res.rows))
    einsatz = [[r.role, name(r) + (f" – {r.herkunft}" if r.herkunft else ""), molmasse(o.m), masse(o.mass), "" if o.volume is None else ansatz.volume_text(o.volume, True),
                mmol(o.n), "" if o.eq is None else ansatz.eq_text(r, o.eq, True)]
               for r, o in paare if r.role != kern.PRODUKT]
    if einsatz:
        b += [("kopf", "Eingesetzte Stoffe"),
              ("tabelle", [["Rolle", "Stoff", "M / (g/mol)", "Masse", "Volumen", "n", "Äq."], *einsatz],
               (14, 34, 11, 10, 10, 11, 10))]
    produkte = [[name(r), molmasse(o.m), masse(o.theo_mass), masse(o.mass), mmol(o.n),
                 "" if o.yield_pct is None else f"{o.yield_pct:.0f} %"] for r, o in paare if r.role == kern.PRODUKT]
    if produkte:
        b += [("kopf", "Produkte"),
              ("tabelle", [["Stoff", "M / (g/mol)", "Theoretisch", "Isoliert", "n", "Ausbeute"], *produkte],
               (30, 14, 14, 14, 14, 14))]
        b += [("text", f"{name(r)}: {merkmale(r)}") for r in e.rows if r.role == kern.PRODUKT and merkmale(r)]
    if e.schritte:
        b += [("kopf", "Protokoll"),
              ("tabelle", [["Schritt", "Temperatur", "Start", "Ende", "Dauer (h:min:s)"],
                           *([s.text, s.temperatur, zeitpunkt(s.start), zeitpunkt(s.ende) or ("läuft" if s.start else ""), s.dauer()]
                             for s in e.schritte)], (34, 14, 19, 19, 14))]
    if e.dc:
        b += [("kopf", "Dünnschichtchromatographie"),
              ("tabelle", [["Zeitpunkt", "Laufmittel", "Detektion", "Rf-Werte", "Ergebnis"],
                           *([zeitpunkt(d.zeit), d.laufmittel, d.detektion, d.rf, d.ergebnis] for d in e.dc)], (17, 23, 14, 20, 26))]
    if e.text.strip():
        b += [("kopf", "Durchführung"), ("text", e.text.strip())]
    if dateien:
        b += [("kopf", "Analytik"),
              ("tabelle", [["Messung", "Datei"], *([e.analysen.get(p.name, ""), p.name] for p in dateien)], (50, 50))]
        b += [("bild", p, e.analysen.get(p.name) or p.stem) for p in dateien if p.suffix.lower() in BILDER]
    b += _sicherheit(e, name)
    if e.literatur:
        b += [("kopf", "Literatur"),
              ("text", "\n".join(f"[{i}] " + " – ".join(x for x in (z.text, z.link) if x)
                                 for i, z in enumerate(e.literatur, 1)))]
    return b


def merkmale(r: kern.Stoff) -> str:
    return ", ".join(x for x in (r.aussehen, f"Smp. {r.schmelzpunkt}" if r.schmelzpunkt else "", r.herkunft) if x)


def _sicherheit(e: kern.Experiment, name) -> list[tuple]:
    stoffe = [r for r in e.rows if r.h or r.p or r.signal]
    if not stoffe and not e.sicherheit:
        return []
    b: list[tuple] = [("kopf", "Sicherheit")]
    if stoffe:
        ohne = [name(r) for r in e.rows if r not in stoffe]
        saetze = sorted({h for r in stoffe for h in r.h.split()})
        b += [("tabelle", [["Stoff", "Signalwort", "Piktogramme", "H-Sätze", "P-Sätze"],
                           *([name(r), r.signal, ", ".join(gefahren.PIKTOGRAMME.get(g, g) for g in r.piktogramme.split()),
                              r.h.replace(" ", ", "), r.p.replace(" ", ", ")] for r in stoffe)], (28, 11, 17, 18, 26)),
              ("text", " ".join(f"{h}: {gefahren.wortlaut(h)}" for h in saetze if gefahren.wortlaut(h))),
              ("text", "Quelle: " + "; ".join(sorted({r.gefahr_quelle for r in stoffe if r.gefahr_quelle}))
               + ". Maßgeblich ist das Sicherheitsdatenblatt des Herstellers.")]
        if ohne:
            b.append(("text", "Ohne Angaben (nicht gleichbedeutend mit ungefährlich): " + "; ".join(ohne)))
    if e.sicherheit:
        b.append(("text", f"Schutzmaßnahmen und Entsorgung: {e.sicherheit}"))
    return b


def _schema_png(e: kern.Experiment, ziel: Path) -> tuple[int, int] | None:
    """Schema als PNG; Größe in Bildpunkten bei 100 % oder ``None`` ohne Edukt bzw. Produkt."""
    from peakwerk.ansatz_view import scheme_image

    try:
        svg = e.schema()
    except ValueError:
        return None
    bild = scheme_image(svg, 3)
    if not bild.save(str(ziel), "PNG"):
        raise OSError(f"Bild konnte nicht gespeichert werden: {ziel}")
    return bild.width() // 3, bild.height() // 3


def schreibe_word(e: kern.Experiment, dateien: list[Path], ziel: Path) -> None:
    from peakwerk.publication_export import write_docx

    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "schema.png"
        groesse = _schema_png(e, png)
        out = []
        for art, *args in bloecke(e, dateien):
            if art == "titel":
                out.append(("p", args[0], 36, False, 0))
            elif art == "kopf":
                out.append(("p", args[0], 26, False, 1))
            elif art == "text":
                out += [("p", zeile) for zeile in args[0].splitlines()]
            elif art == "tabelle":
                out.append(("table", args[0], [BREITE * a // 100 for a in args[1]]))
            elif art == "bild":
                bild = lade_bild(args[0], 1400, 1400)
                datei = Path(tmp) / f"bild{len(out)}.png"
                if bild.isNull() or not bild.save(str(datei), "PNG"):
                    continue  # nicht lesbar: steht in der Tabelle „Analytik“
                k = min(1, 5940000 / (bild.width() * EMU_JE_PIXEL), 3000000 / (bild.height() * EMU_JE_PIXEL))
                out += [("img", datei, args[1], *(round(x * EMU_JE_PIXEL * k) for x in (bild.width(), bild.height()))), ("p", args[1])]
            elif groesse:
                b, h = groesse
                breite = min(5940000, b * EMU_JE_PIXEL)
                out.append(("img", png, "Reaktionsschema", breite, breite * h // b))
        write_docx(Path(ziel), out)


def schreibe_markdown(e: kern.Experiment, dateien: list[Path], ziel: Path) -> None:
    ziel = Path(ziel)
    png = ziel.with_name(ziel.stem + "-schema.png")
    out = []
    for art, *args in bloecke(e, dateien):
        if art == "titel":
            out.append(f"# {args[0]}")
        elif art == "kopf":
            out.append(f"## {args[0]}")
        elif art == "text":
            # zwei Leerzeichen am Ende = Zeilenumbruch in Markdown
            out.append(re.sub(r"(?<=\S)\n(?=\S)", "  \n", args[0]))
        elif art == "tabelle":
            zeilen = ["| " + " | ".join(z.replace("|", "\\|").replace("\n", " ") for z in zeile) + " |" for zeile in args[0]]
            zeilen.insert(1, "|" + " --- |" * len(args[1]))
            out.append("\n".join(zeilen))
        elif art == "bild":
            bild, datei = lade_bild(args[0], 1400, 1400), ziel.with_name(f"{ziel.stem}-{args[0].stem}.png")
            if not bild.isNull() and bild.save(str(datei), "PNG"):
                out.append(f"![{args[1]}](<{datei.name}>)")
        elif _schema_png(e, png):
            out.append(f"![Reaktionsschema](<{png.name}>)")
    write_text(ziel, "\n\n".join(out) + "\n")
