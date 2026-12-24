"""Etappe „Wiederfinden und vergleichen“: Struktursuche, Statusfilter, Ausbeute, Vergleich."""

from PySide6 import QtCore, QtTest, QtWidgets

from laborjournal import fenster, kern, suche
from laborjournal.kern import Stoff
from test_fenster import w, warte  # noqa: F401

Q = QtCore.Qt


def stoff(name, smiles, rolle, **k):
    return Stoff(name=name, smiles=smiles, role=rolle, **k)


def reaktion(rows, **k):
    return kern.Experiment("LJ-001", rows=rows, **k)


def veresterung(menge=1.0, kat="Schwefelsäure", ester="COC(=O)c1ccccc1O", masse=None):
    return [stoff("Salicylsäure", "O=C(O)c1ccccc1O", kern.EDUKT, formula="C7H6O3", given="n", value=10, ref=True),
            stoff(kat, "OS(=O)(=O)O", kern.KATALYSATOR, formula="H2SO4", given="eq", value=menge / 10),
            stoff("Ester", ester, kern.PRODUKT, formula="C8H8O3", given="masse" if masse else "", value=masse)]


def test_struktursuche():
    e = reaktion([stoff("Toluol", "Cc1ccccc1", kern.LOESUNGSMITTEL), stoff("Natriumacetat", "CC(=O)[O-].[Na+]", kern.REAGENZ),
                  stoff("kaputt", "C1CC(", kern.EDUKT), stoff("ohne", "", kern.EDUKT),
                  stoff("Komplex", "Cl[Pd](Cl)([P](c1ccccc1)(c1ccccc1)c1ccccc1)[P](c1ccccc1)(c1ccccc1)c1ccccc1", kern.KATALYSATOR)])
    # Kekulé-Schreibweise findet den Aromaten, auch in größeren Molekülen und Komplexen
    genau, text = suche.finde("C1=CC=CC=C1", e)
    assert not genau and "Lösungsmittel Toluol" in text and "Katalysator Komplex" in text
    assert suche.finde("CC(=O)O", e) == (False, "Enthält die Struktur: Reagenz Natriumacetat")  # Salz
    assert suche.finde("c1ccccc1C", e)[0]  # genau dieses Molekül
    assert suche.finde("N", e) is None and suche.finde("C1CC(", e) is None


def test_ausbeute_und_vergleich():
    # 10 mmol Salicylsäure → 1,52 g Methylester (152,15 g/mol, 10 mmol) = 100 %; 0,761 g = 50 %
    a, b = reaktion(veresterung(masse=None)), reaktion(veresterung(menge=2.0, kat="konz. H2SO4"), status="Läuft")
    a.rows[2].given, a.rows[2].value = "g", 0.761
    assert suche.ausbeuten(a) == "Ausbeute 50 %" and suche.ausbeuten(b) == ""
    zeilen = {titel: (werte, anders) for titel, werte, anders in suche.vergleich([a, b])}
    assert zeilen["Edukt: Salicylsäure"] == (["1,00 Äq.", "1,00 Äq."], False)
    assert zeilen["Katalysator: Schwefelsäure"] == (["10 Mol-%", "20 Mol-%"], True)  # gleicher Stoff trotz anderem Namen
    assert zeilen["Ausbeute: Ester"] == (["50 %", "keine Angabe"], True)
    assert zeilen["Status"][1]
    anderes = reaktion(veresterung(ester="CCOC(=O)c1ccccc1O"))
    assert suche.aehnliche(a, [a, b, anderes]) == [b]


def klick(liste, item, taste=Q.KeyboardModifier.NoModifier, knopf=Q.MouseButton.LeftButton):
    rect = liste.visualItemRect(item)
    QtTest.QTest.mouseClick(liste.viewport(), knopf, taste, rect.center())


def anlegen(w):
    for name, rows, status in (("A", veresterung(), "Läuft"), ("B", veresterung(2.0), "Geplant"),
                               ("C", [stoff("Benzol", "c1ccccc1", kern.EDUKT)], "Geplant")):
        w.journal.neu(name, rows=rows, status=status)
    w._zeige_liste()


def markiert(w):
    return [i.data(0, w.liste.EXPERIMENT) for i in w.liste.selectedItems()]


def test_filter_laesst_die_offene_reaktion_markiert(w):  # noqa: F811
    anlegen(w)
    klick(w.liste, w._eintrag(w.journal.experimente["LJ-002"]))
    w.statusfilter.setCurrentIndex(w.statusfilter.findData("Läuft"))
    assert w.e.id == "LJ-002" and markiert(w) == ["LJ-002"] and not w.filterhinweis.isHidden()
    w.suche.setText("gibt es nicht")
    assert markiert(w) == ["LJ-002"]
    QtTest.QTest.mouseClick(w.liste.viewport(), Q.MouseButton.LeftButton, pos=QtCore.QPoint(20, w.liste.viewport().height() - 3))
    klick(w.liste, w._eintrag(w.e), Q.KeyboardModifier.ControlModifier)
    assert markiert(w) == ["LJ-002"]  # weder Klick ins Leere noch Strg+Klick nimmt die Markierung
    w.suche.clear()
    w.zeige_letzte()
    warte(lambda: w._eintrag(w.journal.experimente["LJ-002"]) is None)
    QtWidgets.QApplication.processEvents()
    assert w.e is None and markiert(w) == []
    assert [w.uebersicht.item(i).text().split("\n")[0] for i in range(w.uebersicht.count())] == ["A"]
    w.neue_reaktion()  # passt nicht zum Filter: Filter wird aufgehoben, nichts verschwindet
    assert not w.statusfilter.currentData() and w.filterhinweis.isHidden() and markiert(w) == [w.e.id]


def test_struktursuche_und_vergleich_im_fenster(w, monkeypatch):  # noqa: F811
    anlegen(w)
    u = w.uebersicht
    with monkeypatch.context() as m:
        m.setattr(fenster, "zeichne", lambda parent, smiles, suchen=False: fenster.mol.parse_local("c1ccccc1", "smiles"))
        w.struktursuche()
    assert u.count() == 3 and u.item(0).text().startswith("C\n") and "Genau dieses Molekül: Edukt Benzol" in u.item(0).text()
    w.beende_struktursuche()
    w.zeige_alle()

    strg = Q.KeyboardModifier.ControlModifier
    klick(u, u.item(0), strg)
    klick(u, u.item(1), strg)
    assert w.e is None and len(w._markierte()) == 2 and w.vergleichen_knopf.isVisible()
    w.vergleichen_knopf.click()
    warte(lambda: w.start.currentWidget() is w.vergleich)
    assert w.e is None and w.status.isHidden() and w.vergleich.tabelle.columnCount() == 2
    QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 50)
    kopf = w.vergleich.tabelle.horizontalHeader()
    QtTest.QTest.mouseClick(kopf.viewport(), Q.MouseButton.LeftButton, pos=QtCore.QPoint(kopf.sectionViewportPosition(0) + 30, 8))
    assert w.e.id == w.vergleich.ids[0] and markiert(w) == [w.e.id]

    a = w.journal.experimente["LJ-001"]
    w.vergleiche_aehnliche(a)
    warte(lambda: w.start.currentWidget() is w.vergleich)
    assert w.e is None and w.vergleich.ids == ["LJ-001", "LJ-002"]
