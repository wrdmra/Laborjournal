"""Englisches Programm: Eingaben landen wie im deutschen, gespeichert wird deutsch."""

import pytest
from PySide6 import QtWidgets

from laborjournal import dcplatte, fenster, kern, messung, sprache
from laborjournal.kern import Stoff


@pytest.fixture
def en(app):
    sprache.setze("en")
    try:
        yield
    finally:
        sprache.setze("de")


def test_mengen_auf_englisch(en):
    t = fenster.Reaktionstabelle()
    t.setze_ein(Stoff(name="A", formula="C6H6"), kern.EDUKT)
    t.setze_ein(Stoff(name="B", formula="C6H6"), kern.EDUKT)
    t.setze_ein(Stoff(name="Cat", formula="C6H6"), kern.KATALYSATOR)

    def tippe(gruppe, zeile, spalte, text):
        item = t.topLevelItem(gruppe).child(zeile)
        stoff = item.data(0, fenster.ZEILE)
        t.itemDelegate().setModelData(QtWidgets.QLineEdit(text), t.model(), t.indexFromItem(item, spalte))
        QtWidgets.QApplication.processEvents()
        return stoff.given, stoff.value

    assert tippe(0, 1, fenster.AEQ, "1.5 equiv") == ("eq", 1.5)
    assert tippe(0, 1, fenster.AEQ, "2") == ("eq", 2)
    assert tippe(0, 1, fenster.MASSE, "1.234") == ("g", 1.234)  # kein Tausenderpunkt
    assert tippe(2, 0, fenster.AEQ, "5 mol %") == ("molpct", 5)
    assert tippe(2, 0, fenster.AEQ, "3") == ("molpct", 3)  # Einheit „mol %“ aus dem Feld bleibt
    assert t.topLevelItem(2).child(0).text(fenster.AEQ) == "3 mol %"


def test_gespeichert_wird_deutsch(en):
    a = fenster.AufreinigungListe()
    a.neu()
    art = a.karten[-1].findChild(fenster.Auswahl)
    art.setCurrentIndex(art.findText("Distillation"))
    assert a.eintraege[0].art == "Destillation"

    p = fenster.Protokoll()
    p.auswahl.setCurrentIndex(p.auswahl.findText("Stirring"))
    p.start()
    p.start()
    assert [s.text for s in p.schritte] == ["Rühren", "Schritt"]
    assert fenster.lies_zeitpunkt("24 Dec 2026, 20:39") == fenster.lies_zeitpunkt("24.12.2026 20:39")

    d = kern.DC(flecken=[[0, 0.6, -1]])
    assert dcplatte.rf_text(d) == "SM 0.60"
    d.rf = "E 0,60"  # im deutschen Programm von der Platte geschrieben: gilt nicht als von Hand
    assert dcplatte.von_der_platte(d)


def test_loesungsmittel_mit_englischem_namen(en):
    d = fenster.NeuDialog(None, kern.LOESUNGSMITTEL, list(kern.VORAUSWAHL))
    d.eingabe.setText("water")
    d.suche()
    assert d.stoff.name == "Wasser"


def test_messung_bleibt_englisch_und_schlank(en):
    a = messung.Auswertung()
    assert not sprache.deutsch() and sprache.i18n.LANG == "en"  # Peakwerk stellte sonst auf Deutsch zurück
    knoepfe = {b.text(): b.isHidden() for v in a.views for b in v.findChildren(QtWidgets.QAbstractButton)}
    weg = {sprache.i18n.tr(k) for k in messung.KNOEPFE}
    assert weg <= set(knoepfe) and all(knoepfe[k] for k in weg)
    a.deleteLater()
