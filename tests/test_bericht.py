"""Ergebnisse im Bericht (NMR-Zeilen, Spektren, PDF) und ganze Arbeit abgeben (Projektbericht, Experimentalteil)."""

import json

from PySide6 import QtCore, QtPdf, QtWidgets
from test_fenster import DATEN, w  # noqa: F401 – Fixture

from laborjournal import auswertung, bericht, fenster, kern, nummern
from laborjournal.kern import Stoff

IBU = "CC(C)Cc1ccc(cc1)C(C)C(=O)O"


def ansatz_ibu(w):  # noqa: F811
    w.neue_reaktion()
    w.titel.setText("Synthese von Ibuprofen")
    w.tabelle.setze_ein(Stoff(name="Ausgangsstoff", formula="C13H18O2", given="g", value=1.2), kern.EDUKT)
    w.tabelle.setze_ein(Stoff(name="Ibuprofen", smiles=IBU, formula="C13H18O2", given="g", value=0.936,
                              aussehen="farbloser Feststoff", schmelzpunkt="75–77 °C"), kern.PRODUKT)
    w.text.setPlainText("Unter Argon gerührt.\nDann filtriert.")
    w.e.dc.append(kern.DC(rf="0,35", laufmittel="PE/EE 3:1"))


def werte_aus(w):  # noqa: F811
    """Wie „Alles automatisch“, mit festen Werten: ein Multiplett und zwei 13C-Peaks."""
    from peakwerk.nmr import core

    dateien = {p.name: p for p in w.journal.dateien(w.e)}
    w.oeffne_datei(dateien["ibuprofen_1h"])
    v = w.messung.inhalt.views[0]
    for ds in v.sets:
        if ds.spec.nucleus == "1H":
            ds.mults = [core.Multiplet(7.17, 7.25, 7.21, "d", [8.1], 1.0, 2.0)]
        else:
            ds.peaks = [core.Peak(180.6, 1.0), core.Peak(45.0, 1.0)]
    w._zur_reaktion()


def test_nmr_zeile_nur_wenn_ausgewertet(w):  # noqa: F811
    ansatz_ibu(w)
    w.haenge_an([DATEN / "ibuprofen_1h", DATEN / "ibuprofen_13c"])
    assert auswertung.zeilen(w.journal.dateien(w.e), []) == []
    werte_aus(w)
    z = auswertung.zeilen(w.journal.dateien(w.e), [])
    assert z[0].startswith("¹H NMR (") and "δ 7.21 (d, J = 8.1 Hz, 2H)." in z[0]
    assert z[1].startswith("¹³C NMR (") and "δ 180.6, 45.0." in z[1]
    assert ("text", z[0]) in bericht.bloecke(w.e, w.journal.dateien(w.e))
    w.journal.entferne_datei(w.e, w.journal.daten(w.e) / "ibuprofen_13c")
    assert auswertung.zeilen(w.journal.dateien(w.e), []) == z[:1]


def test_ir_zeile_wird_abgelegt_und_bei_alten_nachgetragen(w):  # noqa: F811
    w.neue_reaktion()
    w.haenge_an([DATEN / "ir/aceton.jdx"])
    [ir] = w.journal.dateien(w.e)
    w.oeffne_datei(ir)
    v = w.messung.inhalt.views[1]
    v.analyse()
    w._zur_reaktion()
    [zeile] = auswertung.zeilen([ir], [])
    assert zeile.startswith("IR") and "cm⁻¹" in zeile
    datei = w.journal.daten(w.e).parent / "Auswertung/aceton.jdx.aprog"
    d = json.loads(datei.read_text(encoding="utf-8"))
    del d[auswertung.SCHLUESSEL]  # wie aus 0.9.3
    datei.write_text(json.dumps(d), encoding="utf-8")
    hinweise = []
    assert auswertung.zeilen([ir], hinweise) == [] and "einmal öffnen" in hinweise[0]
    w.oeffne_datei(ir)
    w._zur_reaktion()
    assert auswertung.zeilen([ir], []) == [zeile]


def test_experimentalteil(w):  # noqa: F811
    ansatz_ibu(w)
    text = [a[0] for art, *a in bericht.experimentalteil(w.e, [], []) if art in ("produkt", "text")]
    assert text[0] == "Ibuprofen"
    # 1,2 g / 206,28 g/mol = 5,82 mmol; 0,936 g = 4,54 mmol = 78 %
    assert text[1] == "Einsatz: Ausgangsstoff (1,20 g, 5,82 mmol, 1,00 Äq.)."
    assert text[2] == "Unter Argon gerührt.\nDann filtriert."
    assert text[3] == ("Ausbeute: Ibuprofen (936 mg, 4,54 mmol, 78 %), farbloser Feststoff. Smp. 75–77 °C. "
                       "Rf = 0,35 (PE/EE 3:1).")
    assert bericht.ausgelassen(w.e) == ""
    w.e.status = "Fehlgeschlagen"
    assert bericht.ausgelassen(w.e) == "fehlgeschlagen"
    assert bericht.ausgelassen(kern.Experiment("x")) == "ohne Produkt"


def test_projektbericht_als_pdf_word_markdown(w, tmp_path, monkeypatch):  # noqa: F811
    p = kern.Projekt("Praktikum")
    unter = kern.Projekt("Versuch 2", p.id)
    w.journal.projekte += [p, unter, kern.Projekt("Versuch 10", p.id)]
    ansatz_ibu(w)
    w.e.projekt = unter.id
    w.neue_reaktion(p.id)
    w.titel.setText("Ohne Produkt")  # noch nicht gespeichert: der Bericht muss das selbst tun
    reihe = bericht.reihenfolge(w.journal, p, fenster._natuerlich)
    assert [(u, e.id) for u, e in reihe] == [("", "LJ-002"), ("Versuch 2", "LJ-001")]

    meldungen = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a: meldungen.append(a[2]))
    monkeypatch.setattr(fenster.QtGui.QDesktopServices, "openUrl", lambda url: True)
    for endung in ("pdf", "docx", "md"):
        monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / f"p.{endung}"), ""))
        w.exportiere(endung, p)
    md = (tmp_path / "p.md").read_text(encoding="utf-8")
    assert md.index("# Praktikum") < md.index("# Ohne Produkt") < md.index("# Versuch 2") < md.index("# Synthese von Ibuprofen")
    doc = QtPdf.QPdfDocument(None)
    doc.load(str(tmp_path / "p.pdf"))
    # Projektname mit der ersten Reaktion auf Seite 1, jede weitere auf einer neuen Seite
    assert doc.pageCount() == 2 and "Praktikum" in doc.getAllText(0).text() and "Ohne Produkt" in doc.getAllText(0).text()
    assert "Ibuprofen" in doc.getAllText(1).text()
    assert (tmp_path / "p.docx").stat().st_size > 5000 and not meldungen

    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "x.docx"), ""))
    w.exportiere("docx", p, experimentalteil=True)
    assert "LJ-002 Ohne Produkt (ohne Produkt)" in meldungen[0] and (tmp_path / "x.docx").exists()

    # „Abbrechen“ in der Fortschrittsanzeige: nichts geschrieben, nichts geöffnet
    monkeypatch.setattr(QtWidgets.QProgressDialog, "wasCanceled", lambda _: True)
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "y.docx"), ""))
    monkeypatch.setattr(fenster.QtGui.QDesktopServices, "openUrl", lambda url: 1 / 0)
    w.exportiere("docx", p)
    assert not (tmp_path / "y.docx").exists() and QtWidgets.QApplication.overrideCursor() is None


def test_schemabild_bleibt_beim_schnellen_speichern_gleich(w, tmp_path):  # noqa: F811
    from peakwerk.ansatz_view import scheme_image

    ansatz_ibu(w)
    svg = w.e.schema({})
    bericht._schema_png(svg, tmp_path / "s.png")
    original = scheme_image(svg, 4)
    assert fenster.QtGui.QImage(str(tmp_path / "s.png")).convertToFormat(original.format()) == original


def test_spektren_als_bild(w, tmp_path):  # noqa: F811
    ansatz_ibu(w)
    w.haenge_an([DATEN / "ibuprofen_1h", DATEN / "ir/aceton.jdx"])
    werte_aus(w)
    datei = w.journal.daten(w.e).parent / "Auswertung" / kern.NMR_AUSWERTUNG
    vorher, hinweise = datei.read_bytes(), []
    bilder = auswertung.spektrenbilder(w.journal.dateien(w.e), {}, tmp_path, hinweise, bericht.BILDER)
    assert [t for _, t in bilder] == ["1H  ibuprofen_1h", "aceton.jdx"] and not hinweise
    assert all(QtCore.QFileInfo(str(p)).size() > 5000 for p, _ in bilder) and datei.read_bytes() == vorher


def test_supporting_information(w, tmp_path, monkeypatch):  # noqa: F811
    p = kern.Projekt("Arbeit")
    w.journal.projekte.append(p)

    def neu(produkt, datei=None, status=None):
        w.neue_reaktion(p.id)
        w.tabelle.setze_ein(Stoff(name=produkt, smiles=produkt), kern.PRODUKT)
        if datei:
            w.haenge_an([DATEN / datei])
        if status:
            w.status.setCurrentIndex(w.status.findData(status))
        assert w.speichere()
        return w.e

    # Nummern in natürlicher Reihenfolge, der Stoff ohne Nummer zuletzt; „CCO“ kommt aus zwei Reaktionen
    neu("CCCCO", "ir/aceton.jdx")  # ohne Nummer
    neu("CCCO", "ir/aceton.jdx")  # 10
    neu("CCO", "ir/aceton.jdx")  # 2
    neu("CO", "ir/aceton.jdx")  # 2a
    neu("CCO", "ir/aceton.jdx")  # 2
    neu("CCCCCO")  # ohne Spektrum
    neu("CCCCCCO", "ir/aceton.jdx", kern.STATUS[3])
    p.nummern = {nummern.schluessel(Stoff(name=s, smiles=s)): n for s, n in (("CCCO", "10"), ("CCO", "2"), ("CO", "2a"))}
    es = [w.journal.experimente[f"LJ-00{i}"] for i in range(1, 6)]
    assert [e.id for _, e in bericht.nach_stoff(w.journal, es, fenster._natuerlich)] == ["LJ-003", "LJ-005", "LJ-004", "LJ-002", "LJ-001"]

    meldungen = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a: meldungen.append(a[2]))
    monkeypatch.setattr(fenster.QtGui.QDesktopServices, "openUrl", lambda url: True)
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "si.pdf"), ""))
    w.exportiere("pdf", p, spektren_si=True)
    doc = QtPdf.QPdfDocument(None)
    doc.load(str(tmp_path / "si.pdf"))
    seiten = [doc.getAllText(i).text() for i in range(doc.pageCount())]
    assert doc.pageCount() == 4 and "Arbeit Supporting Information" in seiten[0]
    assert "CCO (2)" in seiten[0] and "LJ-003" in seiten[0] and "LJ-005" in seiten[0]
    assert "CO (2a)" in seiten[1] and "CCCO (10)" in seiten[2] and "CCCCO" in seiten[3]
    assert "LJ-004" not in seiten[1]  # Reaktionsnummer nur, wenn ein Stoff aus mehreren stammt
    assert "LJ-006" in meldungen[0] and "ohne Spektrum" in meldungen[0]
    assert "LJ-007" in meldungen[0] and "fehlgeschlagen" in meldungen[0]

    monkeypatch.setattr(QtWidgets.QProgressDialog, "wasCanceled", lambda _: True)
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "x.pdf"), ""))
    w.exportiere("pdf", p, spektren_si=True)
    assert not (tmp_path / "x.pdf").exists()
