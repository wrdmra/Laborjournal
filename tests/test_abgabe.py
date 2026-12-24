"""Fertig zum Abgeben?"""

import json

from PySide6 import QtCore, QtTest
from test_fenster import DATEN, w  # noqa: F401 – Fixture

from laborjournal import abgabe, kern
from laborjournal.kern import Stoff


def reaktion(j, projekt, name="", **produkt):
    rows = [Stoff(name="Benzylalkohol", smiles="OCc1ccccc1", formula="C7H8O", role=kern.EDUKT, ref=True, given="n", value=1.0),
            Stoff(name="Benzoesäure", smiles="OC(=O)c1ccccc1", formula="C7H6O2", role=kern.PRODUKT, **produkt)]
    return j.neu(name, projekt, rows=rows)


def test_zustaende(tmp_path):
    j = kern.Journal(tmp_path)
    e = reaktion(j, "", given="mg", value=61.0, schmelzpunkt="121–123 °C")  # 61 mg von 122 mg: 50 %
    z = abgabe.pruefe(e, [])
    assert z.zellen["ausbeute"] == (abgabe.DA, "50 %") and z.zellen["smp"] == (abgabe.DA, "121–123 °C")
    assert z.zellen["h"][0] == z.zellen["text"][0] == abgabe.FEHLT and not z.vollstaendig
    for angaben, soll in ((dict(), abgabe.UNKLAR), (dict(aussehen="farbloses Öl"), abgabe.UNNOETIG),
                          (dict(aussehen="öliger Feststoff"), abgabe.FEHLT), (dict(smp_lit="-25,2 °C"), abgabe.UNNOETIG),
                          (dict(smp_lit="122 °C"), abgabe.FEHLT)):
        assert abgabe._schmelzpunkt(Stoff(role=kern.PRODUKT, **angaben))[0] == soll, angaben


def test_messungen(tmp_path):
    j = kern.Journal(tmp_path / "j")
    e = reaktion(j, "")
    for q in ("ibuprofen_1h", "ibuprofen_13c"):
        j.haenge_an(e, DATEN / q)
    (tmp_path / "HRMS Service.pdf").write_bytes(b"%PDF")
    j.haenge_an(e, tmp_path / "HRMS Service.pdf")
    z = abgabe.pruefe(e, j.dateien(e))
    assert [z.zellen[a][0] for a in ("h", "c", "hrms", "ir")] == [abgabe.ROH, abgabe.ROH, abgabe.DA, abgabe.FEHLT]
    assert z.zellen["hrms"][1] == "PDF"
    ablage = j.daten(e).parent / "Auswertung"
    ablage.mkdir()
    nmr = [{"type": "1d", "path": str(j.daten(e) / "ibuprofen_1h"), "mults": [{}], "peaks": []},
           {"type": "1d", "path": str(j.daten(e) / "ibuprofen_13c"), "mults": [], "peaks": [[1, 2]]}]
    (ablage / kern.NMR_AUSWERTUNG).write_text(json.dumps({"base": str(ablage), "nmr": nmr}), encoding="utf-8")
    datei = ablage / "HRMS Service.pdf.aprog"
    datei.write_text(json.dumps({"ms": {"found": "123.0441", "formula": "C7H6O2"}, "ir": {"path": "x", "analysed": True}}),
                     encoding="utf-8")
    z = abgabe.pruefe(e, j.dateien(e))
    assert all(z.zellen[a][0] == abgabe.DA for a in ("h", "c", "hrms", "ir"))
    datei.write_text("{kaputt", encoding="utf-8")
    (ablage / kern.NMR_AUSWERTUNG).write_text("{kaputt", encoding="utf-8")
    z = abgabe.pruefe(e, j.dateien(e))
    assert all(z.zellen[a][0] == abgabe.UNLESBAR for a in ("h", "c", "hrms", "ir"))


def warte(bis):
    for _ in range(100):
        if bis():
            return
        QtTest.QTest.qWait(50)
    raise AssertionError("Zeit abgelaufen")


def test_seite(w):  # noqa: F811
    p, unter = kern.Projekt("Arbeit"), None
    w.journal.projekte.append(p)
    unter = kern.Projekt("Versuch 1", eltern=p.id)
    w.journal.projekte.append(unter)
    a = reaktion(w.journal, p.id, "a")
    b = reaktion(w.journal, unter.id, "b")
    f = reaktion(w.journal, p.id, "f")
    f.status = kern.STATUS[3]
    w._zeige_liste()
    w.zeige_abgabe(p)
    s = w.abgabe
    warte(lambda: s.tabelle.rowCount() == 2)
    assert w.start.currentWidget() is s and s.stand.text() == "0 von 2 Reaktionen sind vollständig."
    assert f.id in s.ohne.text() and [z.id for z in s.zeilen] == [a.id, b.id]
    QtTest.QTest.keyClick(w, QtCore.Qt.Key.Key_Escape)
    assert w.start.currentWidget() is not s
    w.zeige_abgabe(p)
    warte(lambda: s.tabelle.rowCount() == 2 and not w.klicksperre.isVisible())
    mitte = s.tabelle.visualItemRect(s.tabelle.item(1, 0)).center()
    QtTest.QTest.mouseClick(s.tabelle.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=mitte)
    QtTest.QTest.qWait(50)
    assert w.e is b
