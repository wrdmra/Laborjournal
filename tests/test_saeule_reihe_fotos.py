"""Säulenhilfe, Versuchsreihen und Handyfotos."""

import os
import time
from dataclasses import replace

import pytest
from PySide6 import QtGui

from laborjournal import bericht, fotos, kern, reihe, saeule
from laborjournal.kern import Stoff
from test_fenster import w, warte  # noqa: F401


# ------------------------------------------------------------------ Säule
def test_flecken_und_nachbar():
    alle = saeule.flecken("E 0,62; Co 0,62/0,30; R 0,30")
    assert alle == [("E", 0.62), ("Co", 0.62), ("Co", 0.30), ("R", 0.30)]
    assert saeule.nachbar(alle, 3) == 0.62  # Co 0,30 ist derselbe Stoff
    assert saeule.flecken("Edukt 0,60; Produkt 0,35") == [("Edukt", 0.6), ("Produkt", 0.35)]
    assert saeule.flecken("Rf = 0.35") == [("Rf", 0.35)] and saeule.flecken("10,5 cm") == []
    assert saeule.nachbar([("R", 0.30), ("R", 0.28)], 0) == 0.28  # gleiche Bahn: zwei Stoffe


def test_vorschlag_nach_still():
    v, hinweise = saeule.vorschlag(400, 0.35, 0.6)
    assert v == {"kieselgel": "25 g", "durchmesser": "20 mm", "fraktion": "10 mL", "laufmittel": "200 mL"} and not hinweise
    assert saeule.vorschlag(400, 0.35, 0.47)[0]["durchmesser"] == "40 mm"  # schwerer zu trennen: größer
    assert saeule.vorschlag(400, None, None)[0]["durchmesser"] == "40 mm"
    assert "anderes Laufmittel" in saeule.vorschlag(400, 0.35, 0.3)[1][0]
    v, hinweise = saeule.vorschlag(10_000, 0.35, 0.6)  # viermal so viel wie die 50-mm-Säule: doppelter Durchmesser
    assert v["durchmesser"] == "100 mm" and v["fraktion"] == "200 mL" and "hochgerechnet" in hinweise[0]


def test_saeule_im_bericht_und_beim_duplizieren(tmp_path):
    j = kern.Journal(tmp_path)
    a = kern.Aufreinigung(kieselgel="25 g", rohmasse="1,2 g", durchmesser="20 mm",
                          fraktionen=[["1–8", "Edukt", "100 mg"], ["12–20", "Produkt", "0,95 g"]])
    e = j.neu("X", aufreinigungen=[a])
    assert saeule.bilanz(a) == "Zusammen 1,05 g von 1,20 g Rohprodukt (88 %)"
    e = kern.Journal(tmp_path).experimente[e.id]
    b = bericht.bloecke(e, [])
    assert any(x[0] == "tabelle" and x[1][1:] == a.fraktionen for x in b) and ("text", saeule.bilanz(a)) in b
    assert "Säule Ø 20 mm" in e.aufreinigungen[0].angaben()
    neu = j.dupliziere(e, "", True).aufreinigungen[0]
    assert neu.kieselgel == "25 g" and not neu.rohmasse and not neu.fraktionen and e.aufreinigungen[0].fraktionen
    with pytest.raises(ValueError):
        saeule.mg("1,2")  # ohne Einheit nicht raten


def test_saeulenfenster(app):
    a = kern.Aufreinigung()
    d = saeule.SaeuleDialog(None, a, [kern.DC(laufmittel="CyH/EE 4:1", rf="Edukt 0,60; Produkt 0,35")])
    assert (d.rf.text(), d.rf2.text()) == ("0,35", "0,60")
    d.roh.setText("0,4 g")
    d.knopf.click()
    assert (a.rohmasse, a.kieselgel, a.durchmesser, a.fraktion) == ("0,4 g", "25 g", "20 mm", "10 mL") and a.loesungsmittel == "CyH/EE 4:1"
    d.tabelle.item(0, 0).setText("12–20")
    d.tabelle.item(0, 2).setText("300 mg")
    warte(lambda: d.tabelle.rowCount() == 2)
    assert a.fraktionen == [["12–20", "", "300 mg"]] and "75 %" in d.summe.text()


# ------------------------------------------------------------------ Versuchsreihe
def vorlage(j, **mehr):
    rows = [Stoff(role=kern.EDUKT, name="Phenol", formula="C6H6O", smiles="Oc1ccccc1", ref=True, given="n", value=2.0),
            Stoff(role=kern.REAGENZ, name="Triethylamin", formula="C6H15N", smiles="CCN(CC)CC", given="mg", value=303.6),
            Stoff(role=kern.KATALYSATOR, name="DMAP", formula="C7H10N2", smiles="CN(C)c1ccncc1", given="molpct", value=5),
            Stoff(role=kern.LOESUNGSMITTEL, name="THF", formula="C4H8O", smiles="C1CCOC1", density=0.889, given="ml", value=10),
            Stoff(role=kern.PRODUKT, name="Phenylacetat", formula="C8H8O2", smiles="CC(=O)Oc1ccccc1", given="mg", value=136)]
    return j.neu("Acetylierung", rows=rows, temperatur="25 °C", schritte=[kern.Schritt("Rühren", "25 °C")], **mehr)


def test_variante_behaelt_aequivalente(tmp_path):
    j = kern.Journal(tmp_path)
    e = vorlage(j)
    dbu = Stoff(name="DBU", formula="C9H16N2", smiles="C1CCC2=NCCCN2CC1")
    toluol = next(replace(s) for s in kern.VORAUSWAHL if s.name == "Toluol")
    v = j.dupliziere(reihe.variante(e, {(reihe.TAUSCH, 1): dbu, (reihe.TAUSCH, 3): toluol, (reihe.MENGE, 2): "10 Mol-%",
                                        (reihe.TEMPERATUR, -1): "60 °C"}), "", True)
    aus = kern.rechne(v.rows).rows
    assert aus[1].eq == pytest.approx(1.5, abs=0.01) and aus[1].mass == pytest.approx(3 * 152.24, rel=0.01)  # nicht 303,6 mg
    assert aus[2].eq == pytest.approx(0.1) and aus[3].volume == 10 and v.rows[4].value is None
    assert v.temperatur == v.schritte[0].temperatur == "60 °C" and e.temperatur == "25 °C" and e.rows[1].name == "Triethylamin"
    assert v.name == "DBU, Toluol, 60 °C, 10 Mol-% DMAP – Acetylierung"
    # Bezug getauscht: gleiche Stoffmenge
    kresol = Stoff(name="p-Kresol", formula="C7H8O", smiles="Cc1ccc(O)cc1")
    assert kern.rechne(reihe.variante(e, {(reihe.TAUSCH, 0): kresol}).rows).rows[0].n == 2.0
    # ohne Einheit gilt, was zur Rolle passt
    assert [reihe.menge("5", e.rows[i]) for i in (1, 2, 3)] == [("eq", 5.0), ("molpct", 5.0), ("ml", 5.0)]


def test_ergebnistabelle(app, tmp_path):
    j = kern.Journal(tmp_path)
    e = vorlage(j)
    b = j.dupliziere(reihe.variante(e, {(reihe.TAUSCH, 1): Stoff(name="DBU", formula="C9H16N2", smiles="C1CCC2=NCCCN2CC1")}), "", True)
    b.nmr_umsatz = kern.NmrUmsatz(umsatz=80.4)
    assert reihe.tabelle([e, b]) == (["Ansatz", "Reagenz", "Ausbeute", "Umsatz (NMR)"],
                                     [["LJ-001", "Triethylamin", "50 %", "–"], ["LJ-002", "DBU", "–", "80 %"]])
    c = j.dupliziere(reihe.variante(e, {(reihe.MENGE, 2): "1 mol-%"}), "", True)
    assert reihe.tabelle([e, c])[1][1][1] == "DMAP (1,0 Mol-%)"
    bericht.schreibe(bericht.ergebnistabelle("Basen", [e, b, c]), tmp_path / "t.docx")
    assert (tmp_path / "t.docx").stat().st_size > 5000


def test_reihe_anlegen(w, monkeypatch):  # noqa: F811
    e = vorlage(w.journal)
    w._zeige_liste()

    def fuelle(d):
        d.anzahl.setValue(3)
        d.aktionen[reihe.TEMPERATUR, -1].setChecked(True)
        for r, text in enumerate(("", "40 °C", "60 °C")):
            d.tabelle.item(r, 0).setText(text or "25 °C")
        return True

    monkeypatch.setattr(reihe.ReiheDialog, "exec", fuelle)
    w.neue_reihe(e)
    warte(lambda: w.start.currentWidget() is w.reihenseite)
    t = w.reihenseite.tabelle
    assert [t.item(r, 1).text() for r in range(3)] == ["25 °C", "40 °C", "60 °C"] and w.e is None
    p = w.journal.projekte[-1]
    assert p.name == "Reihe Acetylierung" and [x.projekt for x in w.journal.experimente.values()] == ["", p.id, p.id, p.id]
    t.cellClicked.emit(2, 0)
    assert w.e.temperatur == "60 °C"
    zuletzt = w.e
    w.zeige_ergebnisse(p)
    warte(lambda: w.start.currentWidget() is w.reihenseite and w.e is None)
    w._oeffne(zuletzt.id)  # auch die eben noch offene
    assert w.e is zuletzt
    w.zeige_ergebnisse(p)
    warte(lambda: w.start.currentWidget() is w.reihenseite and w.e is None)
    w.zurueck()
    assert w.start.currentWidget() is not w.reihenseite


# ------------------------------------------------------------------ Handyfotos
def foto(pfad, alter, farbe="red"):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    bild = QtGui.QImage(40, 30, QtGui.QImage.Format.Format_RGB32)
    bild.fill(QtGui.QColor(farbe))
    assert bild.save(str(pfad))
    os.utime(pfad, (time.time() - alter,) * 2)


def test_handyfotos(w, tmp_path, monkeypatch):  # noqa: F811
    cloud = tmp_path / "cloud"
    foto(cloud / "2026" / "12" / "neu.jpg", 60)
    foto(cloud / "alt.png", 3 * 86400, "blue")
    (cloud / "iphone.HEIC").write_bytes(b"x")
    fund = fotos.suche(cloud, w.journal.ordner)
    assert [f.pfad.name for f in fund.fotos] == ["neu.jpg", "alt.png"] and (fund.neu, fund.heic) == (1, 1)
    monkeypatch.setattr(type(w), "_fotoordner", lambda self: cloud)
    w.neue_reaktion()
    warte(lambda: "2 neu" in w.analytik.handyfotos.text())

    def waehle(d):
        d.liste.item(0).setSelected(True)
        assert d.knopf.text() == "1 Foto übernehmen"
        return True

    monkeypatch.setattr(fotos.FotoDialog, "exec", waehle)
    w.analytik.handyfotos.click()
    warte(lambda: [p.name for p in w.journal.dateien(w.e)] == ["neu.jpg"])
    warte(lambda: "1 neu" in w.analytik.handyfotos.text())  # nur noch das HEIC
    assert fotos.suche(cloud, w.journal.ordner).fotos[0].im_journal and (cloud / "2026" / "12" / "neu.jpg").exists()
    with pytest.raises(OSError):
        fotos.suche(tmp_path / "fehlt", w.journal.ordner)
