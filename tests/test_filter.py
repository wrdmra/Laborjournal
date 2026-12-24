"""Suche nach Eigenschaften: Temperatur aus Freitext, Kriterien, Dialog und Fenster."""

from datetime import date

import pytest
from PySide6 import QtCore, QtTest, QtWidgets

from laborjournal import kern
from laborjournal.filter import Kriterien, lies_datum, lies_element, lies_zahl, pruefung, temperaturen, worte
from laborjournal.kern import Stoff
from test_fenster import w  # noqa: F401
from test_suche import anlegen, markiert, reaktion, stoff, veresterung

RT = (20, 25)


@pytest.mark.parametrize("text, erwartet", [
    ("80 °C", [(80, 80)]), ("80", [(80, 80)]), ("-78 °C → RT", [(-78, -78), RT]), ("−78 → rt", [(-78, -78), RT]),
    ("0 °C auf RT", [(0, 0), RT]), ("RT", [RT]), ("Raumtemperatur", [RT]), ("60–70 °C", [(60, 70)]), ("60-70", [(60, 70)]),
    ("RT-80 °C", [(20, 80)]), ("-10 bis 5,5 °C", [(-10, 5.5)]), ("Reflux (80 °C)", [(80, 80)]), ("2 h bei 80 °C", [(80, 80)]),
    ("", []), ("Reflux", []), ("2 h", []), ("Ölbad", [])])
def test_temperaturen(text, erwartet):
    assert list(temperaturen(text)) == erwartet


def test_eingaben():
    assert lies_zahl("70,5 %") == lies_zahl("70.5") == 70.5 and lies_zahl("−78 °C") == -78 and lies_zahl(" ") is None
    assert lies_datum("1.2.2026") == lies_datum("01.02.26") == date(2026, 2, 1) and lies_element("pd") == "Pd"
    for lies, unsinn in ((lies_zahl, "abc"), (lies_zahl, "nan"), (lies_datum, "31.2.2026"), (lies_element, "Xx")):
        with pytest.raises(ValueError):
            lies(unsinn)


def passt(e, **k):
    return pruefung(Kriterien(**k))(e)


def test_kriterien():
    # 10 mmol Salicylsäure → Methylester (152,15 g/mol): 1,065 g = 70 %
    e = reaktion(veresterung(masse=1.065) + [stoff("Pd(PPh3)4", "", kern.KATALYSATOR, formula="C72H60P4Pd"),
                                             stoff("DCM", "", kern.LOESUNGSMITTEL), stoff("Methanol", "CO", kern.REAGENZ, formula="CH4O")],
                 temperatur="0 °C auf RT", angelegt="2026-03-05T10:00:00+01:00")
    e.rows[2].given = "g"
    assert passt(e, ausbeute_von=70) and passt(e, ausbeute_bis=70) and not passt(e, ausbeute_von=71)
    assert passt(e, element="P") and passt(e, element="Pd", element_rolle=kern.KATALYSATOR)
    assert not passt(e, element="Pd", element_rolle=kern.EDUKT) and not passt(e, element="Cl")
    assert passt(reaktion([stoff("x", "", kern.EDUKT, formula="PdCl2")]), element="Cl")
    assert not passt(reaktion([stoff("x", "", kern.EDUKT, formula="PdCl2")]), element="P")
    assert not passt(reaktion([stoff("x", "", kern.EDUKT, formula="CuCl")]), element="C")
    assert passt(e, stoff="Dichlormethan") and passt(e, stoff="dcm", stoff_rolle=kern.LOESUNGSMITTEL)
    assert not passt(e, stoff="DCM", stoff_rolle=kern.EDUKT)
    assert passt(e, stoff="salicyl") and passt(e, stoff="H2SO4") and passt(e, stoff="H2O4S")
    assert not passt(e, stoff="Ethanol")  # nicht in „Methanol“
    assert passt(e, temp_von=-5, temp_bis=0) and passt(e, temp_von=22) and not passt(e, temp_von=30)
    assert passt(e, datum_von=date(2026, 3, 5), datum_bis=date(2026, 3, 5)) and not passt(e, datum_von=date(2026, 3, 6))
    assert not passt(e, umsatz_von=0)  # ohne Auswertung kein Treffer
    e.nmr_umsatz = kern.NmrUmsatz(umsatz=89.6)
    assert passt(e, umsatz_von=90) and not passt(e, umsatz_bis=89)
    assert not passt(e, ausbeute_von=70, element="Cu")  # alle zusammen
    loesung = reaktion([stoff("n-BuLi", "", kern.REAGENZ, conc=2.5, solvent="Hexan")])
    assert passt(loesung, stoff="Hexan", stoff_rolle=kern.LOESUNGSMITTEL)
    # ohne Masse keine Ausbeute, bei zwei Produkten genügt eines
    assert not passt(reaktion(veresterung()), ausbeute_bis=100)
    zwei = reaktion(veresterung(masse=0.152) + [stoff("B", "", kern.PRODUKT, formula="C8H8O3", given="mg", value=1369)])
    zwei.rows[2].given = "g"
    assert passt(zwei, ausbeute_von=80) and passt(zwei, ausbeute_bis=20) and not passt(zwei, ausbeute_von=40, ausbeute_bis=60)
    assert worte(Kriterien()) == [] and worte(Kriterien(ausbeute_von=70, element="Pd", element_rolle=kern.KATALYSATOR)) == [
        "Ausbeute ab 70\u00a0%", "Element „Pd“ (Katalysator)"]


def im_dialog(w, tun):  # noqa: F811
    def weiter():
        d = QtWidgets.QApplication.activeModalWidget()
        try:
            tun(d)
        finally:
            if d.isVisible():
                d.reject()

    QtCore.QTimer.singleShot(100, weiter)
    w.mehr_filter()


def test_filter_im_fenster(w):  # noqa: F811
    anlegen(w)  # A und B mit Schwefelsäure, C nur Benzol
    w.liste.setCurrentItem(w._eintrag(w.journal.experimente["LJ-003"]))

    def suchen(d):
        QtTest.QTest.keyClicks(d.felder["element"], "s")
        d.rollen["element"].setCurrentIndex(d.rollen["element"].findData(kern.KATALYSATOR))
        QtTest.QTest.qWait(350)
        assert d.treffer.text() == "<b>2 Reaktionen</b>"
        QtTest.QTest.keyClicks(d.felder["temp_von"], "x")
        QtTest.QTest.qWait(350)
        assert not d.anzeigen.isEnabled()
        d.felder["temp_von"].clear()
        QtTest.QTest.keyClick(d.felder["temp_von"], QtCore.Qt.Key.Key_Return)  # gleich nach dem Korrigieren
        assert not d.isVisible()

    im_dialog(w, suchen)
    assert w.e is None and w.uebersicht.count() == 2 and not w.filterhinweis.isHidden() and not w.filter_aus.isHidden()
    assert "Element „S“ (Katalysator)" in w.filtertext.text()
    w.statusfilter.setCurrentIndex(w.statusfilter.findData("Läuft"))
    assert w.uebersicht.count() == 1
    im_dialog(w, lambda d: [d.felder["element"].text() == "S" or pytest.fail("Angaben weg")])
    # eine geöffnete Reaktion, die nicht passt, bleibt markiert
    w.liste.setCurrentItem(w._eintrag(w.journal.experimente["LJ-001"]))
    w.statusfilter.setCurrentIndex(w.statusfilter.findData("Geplant"))
    assert w.e.id == "LJ-001" and markiert(w) == ["LJ-001"]
    w.statusfilter.setCurrentIndex(0)
    w.filter_aus.click()
    assert w.filterhinweis.isHidden() and w.kriterien == Kriterien()
    w.kriterien = Kriterien(element="S")
    w.neue_reaktion()  # Filter geht auf, damit die neue Reaktion nicht verschwindet
    assert w.kriterien == Kriterien() and markiert(w) == [w.e.id]
