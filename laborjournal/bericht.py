"""Bericht zu einer Reaktion oder einem Projekt als Word-, PDF- oder Markdown-Datei (Name, Schema, Einsatzmengen, Zeitschritte, DC,
Aufreinigung, Durchführung, Analytik mit Fotos) und der Experimentalteil für Abschlussarbeit oder Publikation."""

from __future__ import annotations

import html
import re
import tempfile
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from peakwerk import ansatz
from peakwerk.fileio import write_text

from . import auswertung, dcplatte, kern, reihe, saeule, sprache, umsatz
from .nummern import AUF, ZU, fett, nummer, schluessel, von
from .sprache import merke, t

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


MONATE = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")  # nicht über das Locale des Rechners


def datum(iso: str) -> str:
    """„24.12.2026“, englisch „24 Dec 2026“."""
    d = datetime.fromisoformat(iso)
    return f"{d:%d.%m.%Y}" if sprache.deutsch() else f"{d.day} {MONATE[d.month - 1]} {d.year}"


def zeitpunkt(iso: str) -> str:
    if not iso:
        return ""
    return datum(iso) + (" " if sprache.deutsch() else ", ") + f"{datetime.fromisoformat(iso):%H:%M}"


def lies_zeitpunkt(text: str) -> datetime:
    """Eingabe zu ``zeitpunkt``: „24.12.2026 20:39“, „24 Dec 2026, 20:39“ oder ISO; ``ValueError``, wenn nichts davon."""
    text = " ".join(text.replace(",", " ").split())
    if m := re.fullmatch(r"(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{4}) (\d{1,2}):(\d\d)", text):
        if (monat := m[2].title()) in MONATE:
            return datetime(int(m[3]), MONATE.index(monat) + 1, int(m[1]), int(m[4]), int(m[5]))
    try:
        return datetime.strptime(text, "%d.%m.%Y %H:%M")
    except ValueError:
        return datetime.fromisoformat(text)


def masse(mg):
    return "" if mg is None else ansatz.mass_text(mg, sprache.deutsch())


def mmol(n):
    return "" if n is None else f"{ansatz.sig(n, 3, sprache.deutsch())} mmol"


def molmasse(m):
    return "" if m is None else sprache.komma(f"{m:.2f}")


def stoffname(nummern, r) -> str:
    """Name mit fetter Stoffnummer in Klammern, falls eine vergeben ist."""
    return sprache.label(r) + (f" ({n})" if (n := fett(nummern, r)) else "")


def name(r, nummern=None):
    return stoffname(nummern, r) + (f" ({kern.loesung(r)})" if r.conc is not None else "")


def literatur(e: kern.Experiment) -> str:
    return "\n".join(f"[{i}] " + " – ".join(x for x in (z.text, z.link) if x) for i, z in enumerate(e.literatur, 1))


def bloecke(e: kern.Experiment, dateien: list[Path], hinweise: list[str] | None = None,
            spektren: list[tuple[Path, str]] = (), nummern: dict | None = None) -> list[tuple]:
    """``("titel"|"abschnitt"|"produkt"|"kopf"|"text", Text)``, ``("seite",)``, ``("schema", SVG)``,
    ``("tabelle", Zeilen mit Kopfzeile, Breitenanteile)``, ``("bild", Pfad, Unterschrift[, Bildpunkte])`` und
    ``("platte", DC, Unterschrift)``.
    ``hinweise`` sammelt, was im Bericht fehlt."""
    res = kern.rechne(e.rows)
    b: list[tuple] = [("titel", kern.anzeigename(e, e.id)), ("text", f"{e.id} · {zeitpunkt(e.angelegt)} · {t(e.status)}"),
                      ("schema", _schema(e, nummern))]
    paare = list(zip(e.rows, res.rows))
    einsatz = [[t(r.role), name(r, nummern) + (f" – {r.herkunft}" if r.herkunft else ""), molmasse(o.m), masse(o.mass),
                "" if o.volume is None else ansatz.volume_text(o.volume, sprache.deutsch()),
                mmol(o.n), "" if o.eq is None else kern.eq_text(r, o.eq)]
               for r, o in paare if r.role != kern.PRODUKT]
    if einsatz:
        b += [("kopf", t("Eingesetzte Stoffe")),
              ("tabelle", [[t("Rolle"), t("Stoff"), "M / (g/mol)", t("Masse"), t("Volumen"), "n", t("Äq.")], *einsatz],
               (14, 34, 11, 10, 10, 11, 10))]
    if c := kern.konzentration(e.rows):
        b += [("text", t("Konzentration: {wert} ({rechnung})", wert=c[0], rechnung=c[1]))]
    produkte = [[name(r, nummern), molmasse(o.m), masse(o.theo_mass), masse(o.mass), mmol(o.n),
                 "" if o.yield_pct is None else kern.prozent(o.yield_pct)] for r, o in paare if r.role == kern.PRODUKT]
    if produkte:
        b += [("kopf", t("Produkte")),
              ("tabelle", [[t("Stoff"), "M / (g/mol)", t("Theoretisch"), t("Isoliert"), "n", t("Ausbeute")], *produkte],
               (30, 14, 14, 14, 14, 14))]
        b += [("text", f"{name(r, nummern)}: {merkmale(r)}") for r in e.rows if r.role == kern.PRODUKT and merkmale(r)]
    if e.schritte:
        b += [("kopf", t("Zeitschritte")),
              ("tabelle", [[t("Schritt"), t("Temperatur"), t("Start"), t("Ende"), t("Dauer (h:min:s)")],
                           *([t(s.text) if s.text in kern.SCHRITTE else s.text,  # Vorschlag aus der Liste, sonst eigener Text
                              kern.dezimal(kern.grad(s.temperatur)), zeitpunkt(s.start),
                              zeitpunkt(s.ende) or (t("läuft") if s.start else ""), s.dauer()]
                             for s in e.schritte)], (34, 14, 19, 19, 14))]
    if e.dc:
        b += [("kopf", t("Dünnschichtchromatographie")),
              ("tabelle", [[t("Zeitpunkt"), t("Laufmittel"), t("Detektion"), t("Rf-Werte"), t("Ergebnis")],
                           *([zeitpunkt(d.zeit), d.laufmittel, d.detektion, kern.dezimal(d.rf), d.ergebnis] for d in e.dc)],
               (17, 23, 14, 20, 26))]
    b += [("platte", d, " · ".join(x for x in (t("DC"), zeitpunkt(d.zeit), d.laufmittel) if x)) for d in e.dc if d.flecken]
    if e.aufreinigungen:
        b += [("kopf", t("Aufreinigung")),
              ("tabelle", [[t("Art"), t("Angaben"), t("Bemerkung")], *([t(a.art), a.angaben(), a.bemerkung] for a in e.aufreinigungen)],
               (24, 44, 32))]
        for a in e.aufreinigungen:
            if a.art == kern.SAEULE and a.fraktionen:
                b.append(("tabelle", [[t("Fraktionen"), t("Inhalt"), t("Masse")], *([n, i, kern.dezimal(m)] for n, i, m in a.fraktionen)], (20, 60, 20)))
                if summe := saeule.bilanz(a):
                    b.append(("text", summe))
    if e.text.strip():
        b += [("kopf", t("Durchführung")), ("text", e.text.strip())]
    if dateien or e.nmr_umsatz:
        b += [("kopf", t("Analytik"))]
    if dateien:
        b += [("tabelle", [[t("Messung"), t("Datei")], *([e.analysen.get(p.name, ""), p.name] for p in dateien)], (50, 50))]
        b += [("text", z) for z in auswertung.zeilen(dateien, [] if hinweise is None else hinweise)]
        b += [("bild", p, e.analysen.get(p.name) or p.stem) for p in dateien if p.suffix.lower() in BILDER]
        b += [("bild", p, titel, 2000) for p, titel in spektren]
    if e.nmr_umsatz:
        b.append(("text", umsatz.text(e.nmr_umsatz)))
    if e.literatur:
        b += [("kopf", t("Literatur")), ("text", literatur(e))]
    return b


def merkmale(r: kern.Stoff) -> str:
    return ", ".join(x for x in (r.aussehen, smp(r), r.herkunft) if x)


def smp(r: kern.Stoff) -> str:
    return t("Smp. {wert}", wert=kern.dezimal(r.schmelzpunkt)) if r.schmelzpunkt else ""


def ansatzzettel(e: kern.Experiment, nummern: dict | None = None) -> list[tuple]:
    """Blatt für den Abzug: was einzuwiegen ist, mit Platz zum Eintragen und Abhaken; ``("linien",)`` füllt den Rest (nur PDF)."""
    zeilen = [[name(r, nummern), molmasse(o.m), masse(o.mass), "" if o.volume is None else ansatz.volume_text(o.volume, sprache.deutsch()), mmol(o.n),
               "" if o.eq is None else kern.eq_text(r, o.eq), "", "□"]
              for r, o in zip(e.rows, kern.rechne(e.rows).rows) if r.role != kern.PRODUKT]
    b: list[tuple] = [("titel", kern.anzeigename(e, e.id)), ("text", f"{e.id} · {datum(e.angelegt)}"), ("schema", _schema(e, nummern)),
                      ("text", t("Temperatur: {temperatur}      Zeit: {zeit}", temperatur=kern.dezimal(e.bedingungen()[0]) or "_" * 12,
                                 zeit=kern.dezimal(e.bedingungen()[1]) or "_" * 12))]
    if zeilen:
        b.append(("tabelle", [[t("Stoff"), "M / (g/mol)", t("Masse"), t("Volumen"), "n", t("Äq."), t("tatsächlich"), "OK"], *zeilen],
                  (24, 11, 11, 11, 12, 11, 15, 5), 7))
    if e.text.strip():
        b += [("kopf", t("Durchführung")), ("text", e.text.strip())]
    return b + [("kopf", t("Notizen")), ("linien",)]


def ergebnistabelle(titel: str, experimente: list[kern.Experiment], nummern: dict | None = None) -> list[tuple]:
    """Versuchsreihe für Word: Schema des ersten Ansatzes und die Tabelle der Bedingungen und Ergebnisse."""
    kopf, zeilen = reihe.tabelle(experimente, nummern)
    return [("titel", titel), ("schema", _schema(experimente[0], nummern)), ("tabelle", [kopf, *zeilen], (100 // len(kopf),) * len(kopf)),
            ("text", t("Schema: {id}. Aufgeführt sind nur Bedingungen, die sich unterscheiden.", id=experimente[0].id))]


# ------------------------------------------------------------------ Projekt und Experimentalteil
def reihenfolge(journal: kern.Journal, projekt: kern.Projekt, sortierung) -> list[tuple[str, kern.Experiment]]:
    """Alle Reaktionen des Projekts samt Unterprojekten als (Unterprojekt „A / B“, Reaktion); leerer Text = direkt im Projekt."""
    def walk(p, weg):
        yield from ((" / ".join(weg), e) for e in sorted(journal.experimente.values(), key=lambda e: (len(e.id), e.id))
                    if e.projekt == p.id)
        for q in sorted((q for q in journal.projekte if q.eltern == p.id), key=lambda q: sortierung(q.name)):
            if q not in journal.pfad(p.eltern):  # Ringschluss in einer von Hand geänderten Datei
                yield from walk(q, [*weg, q.name])

    return list(walk(projekt, []))


def ausgelassen(e: kern.Experiment) -> str:
    """Warum die Reaktion nicht in den Experimentalteil gehört; leer, wenn sie gehört."""
    if e.status == kern.STATUS[3]:
        return t("fehlgeschlagen")
    return "" if any(r.role == kern.PRODUKT for r in e.rows) else t("ohne Produkt")


# ------------------------------------------------------------------ Supporting Information
def _produkte(e: kern.Experiment) -> tuple:
    """Woran man das Produkt einer Reaktion wiedererkennt; ein Produkt ganz ohne Angaben gilt nur für diese Reaktion."""
    return tuple(sorted(schluessel(r) or e.id for r in e.rows if r.role == kern.PRODUKT))


def nach_stoff(journal: kern.Journal, experimente: list[kern.Experiment], sortierung) -> list[tuple[tuple, kern.Experiment]]:
    """(Produkt, Reaktion) nach Stoffnummer, Stoffe ohne Nummer danach; Reaktionen mit demselben Produkt stehen beieinander.
    Bei mehreren Produkten zählt die kleinste Nummer."""
    rang: dict[tuple, tuple] = {}
    for i, e in enumerate(experimente):
        nr = [sortierung(n) for r in e.rows if r.role == kern.PRODUKT and (n := nummer(von(journal, e), r))]
        rang.setdefault(_produkte(e), (0, min(nr), i) if nr else (1, [], i))
    return sorted(((_produkte(e), e) for e in experimente), key=lambda x: rang[x[0]])


def stoffkopf(e: kern.Experiment, nummern: dict | None = None) -> list[tuple]:
    """Überschrift (Name und Stoffnummer) und Schema über den Spektren eines Stoffs."""
    namen = t(" und ").join(stoffname(nummern, r) for r in e.rows if r.role == kern.PRODUKT)
    return [("kopf", namen), ("schema", _schema(e, nummern))]


def experimentalteil(e: kern.Experiment, dateien: list[Path], hinweise: list[str], nummern: dict | None = None) -> list[tuple]:
    """Eine Reaktion wie in einer Arbeit: Produkt, Schema, Einsatz, Durchführung (unverändert), Ausbeute, Analytik, Literatur."""
    paare = list(zip(e.rows, kern.rechne(e.rows).rows))
    produkte = [(r, o) for r, o in paare if r.role == kern.PRODUKT]
    b: list[tuple] = [("produkt", t(" und ").join(stoffname(nummern, r) for r, _ in produkte)), ("schema", _schema(e, nummern))]

    def mit(r, *angaben):
        text = ", ".join(x for x in (fett(nummern, r), *angaben) if x)  # „(3a, 330 mg, …)“
        return sprache.label(r) + (f" ({text})" if text else "")

    def einsatz(r, o):
        volumen = "" if o.volume is None else ansatz.volume_text(o.volume, sprache.deutsch())
        if r.role == kern.LOESUNGSMITTEL:
            return mit(r, volumen or masse(o.mass))
        eq = "" if o.eq is None else kern.eq_text(r, o.eq)
        return mit(r, "" if r.conc is not None else masse(o.mass), volumen, kern.loesung(r), mmol(o.n), eq)

    if stoffe := [einsatz(r, o) for r, o in paare if r.role != kern.PRODUKT]:
        b.append(("text", t("Einsatz: {stoffe}.", stoffe=", ".join(stoffe))))
    if e.text.strip():
        b.append(("text", e.text.strip()))
    if reinigung := [f"{art} ({angaben})" if angaben else art for a in e.aufreinigungen
                     for art, angaben in [(_im_satz(t(a.art)), "; ".join(filter(None, (a.angaben(im_satz=True), a.bemerkung))))]]:
        b.append(("text", t("Aufreinigung: {liste}.", liste="; ".join(reinigung))))
    saetze = []
    for r, o in produkte:
        ausbeute = "" if o.mass is None else mit(r, masse(o.mass), mmol(o.n), "" if o.yield_pct is None else kern.prozent(o.yield_pct))
        if ausbeute or r.aussehen:
            saetze.append(", ".join(x for x in (ausbeute or stoffname(nummern, r), r.aussehen) if x))
    saetze = [t("Ausbeute: {liste}", liste="; ".join(saetze))] if saetze else []
    saetze += [(f"{stoffname(nummern, r)}: " if len(produkte) > 1 else "") + smp(r) for r, _ in produkte if r.schmelzpunkt]
    if dc := next((d for d in reversed(e.dc) if d.rf.strip()), None):  # die letzte DC zeigt am ehesten das Produkt
        rf = kern.dezimal(dc.rf.strip())
        saetze.append((rf if rf.lower().startswith("rf") else f"Rf: {rf}" if ";" in rf else f"Rf = {rf}") + (f" ({dc.laufmittel})" if dc.laufmittel else ""))
    if saetze:
        b.append(("text", " ".join(s.rstrip(".") + "." for s in saetze)))
    b += [("text", z.rstrip(".") + ".") for z in auswertung.zeilen(dateien, hinweise)]
    if e.literatur:
        b.append(("text", literatur(e)))
    return b


def _im_satz(text: str) -> str:
    """„Column chromatography“ mitten im englischen Satz klein; deutsche Hauptwörter bleiben groß."""
    return text if sprache.deutsch() or text[1:2].isupper() else text[:1].lower() + text[1:]


# ------------------------------------------------------------------ Schreiben
def _schema(e: kern.Experiment, nummern: dict | None = None) -> str:
    """Leer, solange weder Edukt noch Produkt da ist."""
    try:
        return e.schema(nummern)
    except ValueError:
        return ""


def _schema_bild(svg: str):
    """Schema mit vierfacher Auflösung (scharf im Druck) als ``QImage`` oder ``None`` ohne Schema."""
    import numpy as np
    from PySide6 import QtGui
    from peakwerk.ansatz_view import scheme_image

    if not svg:
        return None
    bild = scheme_image(svg, 4)
    # in Grau dreimal so schnell gespeichert; über numpy bildgleich zu convertToFormat, aber in einem Drittel der Zeit
    punkte = np.frombuffer(bild.constBits(), np.uint8).reshape(bild.height(), bild.width(), 4)
    grau = punkte[..., 0]
    if np.array_equal(grau, punkte[..., 1]) and np.array_equal(grau, punkte[..., 2]):
        neu = QtGui.QImage(grau.tobytes(), bild.width(), bild.height(), bild.width(), QtGui.QImage.Format.Format_Grayscale8).copy()
        neu.setDotsPerMeterX(bild.dotsPerMeterX())
        neu.setDotsPerMeterY(bild.dotsPerMeterY())
        return neu
    return bild


def _schema_png(svg: str, ziel: Path) -> tuple[int, int] | None:
    """Schema als PNG; Größe in Bildpunkten bei 100 % oder ``None`` ohne Schema."""
    if (bild := _schema_bild(svg)) is None:
        return None
    if not bild.save(str(ziel), "PNG"):
        raise OSError(t("Bild konnte nicht gespeichert werden: {datei}", datei=ziel))
    return bild.width() // 4, bild.height() // 4


def schreibe(b: list[tuple], ziel: Path) -> None:
    ziel = Path(ziel)
    {".docx": schreibe_word, ".pdf": schreibe_pdf, ".md": schreibe_markdown}[ziel.suffix.lower()](b, ziel)


def schreibe_word(b: list[tuple], ziel: Path) -> None:
    from peakwerk.publication_export import write_docx

    ueberschrift = {"titel": (36, 0), "abschnitt": (30, 0), "produkt": (24, 1), "kopf": (26, 1)}
    with tempfile.TemporaryDirectory() as tmp:
        out, neue_seite = [], False
        for art, *args in b:
            if art == "seite":
                neue_seite = True
            elif art in ueberschrift:
                out.append(("p", args[0], ueberschrift[art][0], neue_seite, ueberschrift[art][1]))
                neue_seite = False
            elif art == "text":
                out += [("p", zeile) for zeile in args[0].splitlines()]
            elif art == "tabelle":
                out.append(("table", args[0], [BREITE * a // 100 for a in args[1]]))
            elif art == "platte":
                img, datei = dcplatte.bild(args[0]), Path(tmp) / f"platte{len(out)}.png"
                if img.save(str(datei), "PNG"):
                    out += [("img", datei, args[1], img.width() * EMU_JE_PIXEL // 4, img.height() * EMU_JE_PIXEL // 4), ("p", args[1])]
            elif art == "bild":
                kante = args[2] if len(args) > 2 else 1400
                bild = lade_bild(args[0], kante, kante)
                datei = Path(tmp) / f"bild{len(out)}.png"
                if bild.isNull() or not bild.save(str(datei), "PNG"):
                    continue  # nicht lesbar: steht in der Tabelle „Analytik“
                k = min(1, 5940000 / (bild.width() * EMU_JE_PIXEL), 3000000 / (bild.height() * EMU_JE_PIXEL))
                out += [("img", datei, args[1], *(round(x * EMU_JE_PIXEL * k) for x in (bild.width(), bild.height()))), ("p", args[1])]
            elif art == "schema":
                png = Path(tmp) / ("schema.png" if not (Path(tmp) / "schema.png").exists() else f"schema{len(out)}.png")
                if groesse := _schema_png(args[0], png):
                    bb, h = groesse
                    breite = min(5940000, bb * EMU_JE_PIXEL)
                    out.append(("img", png, t("Reaktionsschema"), breite, breite * h // bb))
        write_docx(Path(ziel), out)
    _fette_nummern(Path(ziel))


def _fette_nummern(ziel: Path) -> None:
    """``write_docx`` kennt Fettdruck nur für ganze Absätze: die Läufe mit Stoffnummern nachträglich aufteilen."""
    with ZipFile(ziel) as z:
        teile = {n: z.read(n) for n in z.namelist()}
    xml = teile["word/document.xml"].decode()
    if AUF not in xml:
        return

    def teile_auf(m) -> str:
        normal, text = m[1], m[2]
        dick = normal if "<w:b/>" in normal else normal.replace("<w:sz", "<w:b/><w:sz")

        def lauf(stil: str) -> str:
            return f'</w:t></w:r><w:r><w:rPr>{stil}</w:rPr><w:t xml:space="preserve">'

        text = text.replace(AUF, lauf(dick)).replace(ZU, lauf(normal))
        return f'<w:r><w:rPr>{normal}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'

    teile["word/document.xml"] = re.sub(r'<w:r><w:rPr>((?:(?!</w:rPr>).)*)</w:rPr><w:t xml:space="preserve">([^<]*)</w:t></w:r>',
                                        teile_auf, xml).encode()
    with ZipFile(ziel, "w", ZIP_DEFLATED) as z:
        for n, daten in teile.items():
            z.writestr(n, daten)


def schreibe_pdf(b: list[tuple], ziel: Path) -> None:
    """A4-PDF mit Qt: Text bleibt Text, Bilder werden verlustfrei in voller Auflösung eingebettet."""
    from PySide6 import QtCore, QtGui

    datei = QtCore.QSaveFile(str(ziel))  # die alte Datei erst ersetzen, wenn alles geschrieben ist
    if not datei.open(QtCore.QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(f"{ziel}: {datei.errorString()}")
    w = QtGui.QPdfWriter(datei)
    w.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
    w.setResolution(96)
    w.setPageMargins(QtCore.QMarginsF(18, 16, 18, 16), QtGui.QPageLayout.Unit.Millimeter)
    breite, hoehe = w.width(), w.height()
    # Jeder Seitenumbruch beginnt ein eigenes Textdokument: ein einziges über alle Reaktionen umzubrechen und zu zeichnen
    # dauerte bei 150 Reaktionen dreimal so lang
    abschnitte: list[list[tuple]] = [[]]
    for stueck in b:
        if stueck[0] == "seite":
            abschnitte.append([])
        else:
            abschnitte[-1].append(stueck)
    abschnitte = [a for a in abschnitte if a]
    ebenen, bilder = {"titel": 1, "abschnitt": 1, "produkt": 3, "kopf": 2}, 0

    def bild(doc, img, b_px: float, h_px: float) -> str:
        nonlocal bilder
        bilder += 1
        doc.addResource(QtGui.QTextDocument.ResourceType.ImageResource, QtCore.QUrl(f"bild{bilder}"), img)
        k = min(1, (breite - 10) / b_px, hoehe * 0.9 / h_px)
        return f"<img src='bild{bilder}' width='{int(b_px * k)}' height='{int(h_px * k)}'>"

    def text(inhalt: str) -> str:
        return html.escape(inhalt).replace("\n", "<br>").replace(AUF, "<b>").replace(ZU, "</b>")

    maler = QtGui.QPainter(w)
    maler.setRenderHint(QtGui.QPainter.RenderHint.LosslessImageRendering)
    ctx = QtGui.QAbstractTextDocumentLayout.PaintContext()
    ctx.palette.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor("black"))  # auch im dunklen Modus
    for nr, abschnitt in enumerate(abschnitte):
        doc = QtGui.QTextDocument()
        doc.documentLayout().setPaintDevice(w)  # Schriftgrößen wie auf dem Papier, nicht wie am Bildschirm
        doc.setDefaultFont(QtGui.QFont("Arial", 10))
        # Ab dem zweiten Abschnitt steht eine Leerseite davor, die nicht gedruckt wird: nur nach einem Umbruch in Qt behält die
        # Überschrift denselben Abstand zum Seitenanfang wie in einem durchgehenden Dokument
        leerseite = bool(nr) and abschnitt[0][0] in ebenen
        teile, linien = ["<p>.</p>"] if leerseite else [], False
        for art, *args in abschnitt:
            if art in ebenen:
                h = ebenen[art]
                umbruch = " style='page-break-before:always'" if leerseite and len(teile) == 1 else ""
                teile.append(f"<h{h}{umbruch}>{text(args[0])}</h{h}>")
            elif art == "text":
                teile.append(f"<p style='white-space:pre-wrap'>{text(args[0])}</p>")
            elif art == "tabelle":
                zeilen = ["<tr>" + "".join(f"<{z} align='left' width='{a}%'>{text(x)}</{z}>" for x, a in zip(zeile, args[1])) + "</tr>"
                          for zeile, z in zip(args[0], ["th"] + ["td"] * len(args[0]))]
                luft = args[2] if len(args) > 2 else 3  # Ansatzzettel: Platz zum Hineinschreiben
                teile.append(f"<table border='1' cellspacing='0' cellpadding='{luft}' width='100%' style='font-size:8pt;"
                             f"border-collapse:collapse'><thead>{zeilen[0]}</thead>{''.join(zeilen[1:])}</table>")
            elif art == "bild":
                kante = args[2] if len(args) > 2 else 1400
                img = lade_bild(args[0], kante, kante)
                if not img.isNull():
                    # Spektren auf volle Breite, Fotos höchstens 83 mm hoch wie in Word
                    k = (breite - 10) / img.width() if len(args) > 2 else min(1, 314 / img.height())
                    teile.append(f"<p>{bild(doc, img, img.width() * k, img.height() * k)}<br>{text(args[1])}</p>")
            elif art == "platte":
                img = dcplatte.bild(args[0])
                teile.append(f"<p>{bild(doc, img, img.width() / 4, img.height() / 4)}<br>{text(args[1])}</p>")
            elif art == "linien":
                linien = True
            elif art == "schema":
                if (img := _schema_bild(args[0])) is not None:
                    teile.append(f"<p>{bild(doc, img, img.width() // 4, img.height() // 4)}</p>")
        doc.setDefaultStyleSheet("h2 { margin-top: 16px; }")
        doc.setHtml("".join(teile))
        doc.setPageSize(QtCore.QSizeF(breite, hoehe))
        _ueberschriften_mitnehmen(doc, hoehe)
        for seite in range(leerseite, doc.pageCount()):
            if nr or seite:
                w.newPage()
            maler.save()
            maler.translate(0, -seite * hoehe)
            ctx.clip = QtCore.QRectF(0, seite * hoehe, breite, hoehe)
            maler.setClipRect(ctx.clip)
            doc.documentLayout().draw(maler, ctx)
            maler.restore()
        if linien:  # Schreiblinien im Abstand von 8 mm bis zum Seitenende
            abstand = 8 / 25.4 * w.resolution()
            y = doc.documentLayout().blockBoundingRect(doc.lastBlock()).bottom() % hoehe + abstand
            if y + 2 * abstand > hoehe:
                w.newPage()
                y = abstand
            maler.setPen(QtGui.QPen(QtGui.QColor("#999999"), 1))
            while y <= hoehe:
                maler.drawLine(QtCore.QPointF(0, y), QtCore.QPointF(breite, y))
                y += abstand
    maler.end()
    del w
    if not datei.commit():
        raise OSError(f"{ziel}: {datei.errorString()}")


def _ueberschriften_mitnehmen(doc, hoehe: int) -> None:
    """Keine Überschrift allein am Seitenende: dann beginnt sie auf der nächsten Seite (Qt kennt kein „mit nächstem zusammen“)."""
    from PySide6 import QtGui

    block = doc.begin()
    while block.isValid():
        folgt = block.next()
        if block.blockFormat().headingLevel() and folgt.isValid():
            doc.pageCount()  # nach einer Änderung neu umbrechen, sonst liegen keine Zeilen vor
            lage = doc.documentLayout().blockBoundingRect
            kopf, unten = lage(block), lage(folgt).top()
            if folgt.layout().lineCount():
                zeile = folgt.layout().lineAt(0)
                unten += zeile.y() + zeile.height()
            if kopf.top() // hoehe != unten // hoehe and kopf.top() % hoehe > hoehe / 5:  # oben gäbe es eine leere Seite
                f = block.blockFormat()
                f.setPageBreakPolicy(QtGui.QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                QtGui.QTextCursor(block).setBlockFormat(f)
        block = folgt


def schreibe_markdown(b: list[tuple], ziel: Path) -> None:
    ziel = Path(ziel)
    ebene = {"titel": "#", "abschnitt": "#", "produkt": "###", "kopf": "##"}
    out, benutzt = [], set()

    def frei(stamm: str) -> Path:
        n, name_ = 2, stamm
        while name_.lower() in benutzt:  # für Windows sind „Foto“ und „foto“ dieselbe Datei
            name_, n = f"{stamm}-{n}", n + 1
        benutzt.add(name_.lower())
        return ziel.with_name(f"{ziel.stem}-{name_}.png")

    for art, *args in b:
        if art == "seite":
            continue
        if art in ebene:
            out.append(f"{ebene[art]} {args[0]}")
        elif art == "text":
            # zwei Leerzeichen am Ende = Zeilenumbruch in Markdown
            out.append(re.sub(r"(?<=\S)\n(?=\S)", "  \n", args[0]))
        elif art == "tabelle":
            zeilen = ["| " + " | ".join(z.replace("|", "\\|").replace("\n", " ") for z in zeile) + " |" for zeile in args[0]]
            zeilen.insert(1, "|" + " --- |" * len(args[1]))
            out.append("\n".join(zeilen))
        elif art == "platte":
            datei = frei("dc")
            if dcplatte.bild(args[0]).save(str(datei), "PNG"):
                out.append(f"![{args[1]}](<{datei.name}>)")
        elif art == "bild":
            kante = args[2] if len(args) > 2 else 1400
            bild = lade_bild(args[0], kante, kante)
            if not bild.isNull():
                datei = frei(args[0].stem)
                if bild.save(str(datei), "PNG"):
                    out.append(f"![{args[1]}](<{datei.name}>)")
        elif art == "schema":
            png = frei("schema")
            if _schema_png(args[0], png):
                out.append(f"![{t('Reaktionsschema')}](<{png.name}>)")
    write_text(ziel, "\n\n".join(out).replace(AUF, "**").replace(ZU, "**") + "\n")
