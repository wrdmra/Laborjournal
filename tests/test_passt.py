"""Passen die Spektren zum Produkt?"""

from test_fenster import DATEN, w  # noqa: F401 – Fixture

from laborjournal import kern, passt
from laborjournal.kern import Stoff

IBU = "CC(C)Cc1ccc(cc1)C(C)C(=O)O"


def test_saetze():
    from peakwerk.nmr import core

    mults = [core.Multiplet(7.0, 7.4, 7.2, "m", [], 4.0, 4.0), core.Multiplet(0.8, 1.0, 0.9, "d", [6.6], 14.0, 14.0)]
    d = passt.Daten(h=[("roh", mults)])
    [(status, satz)] = passt.pruefe(d, IBU)  # 18 H, davon 17 sichtbar: 18 gemessen passt
    assert status == passt.PASST and "18,0 H" in satz and "17 zu erwarten" in satz
    mults[0].nh = 40.0
    [(status, satz)] = passt.pruefe(d, IBU)
    assert status == passt.WIDERSPRUCH and "passt nicht" in satz
    # [M+H]+ von C13H18O2: 207,13796; 207,2000 liegt weit daneben
    assert passt.pruefe(passt.Daten(ms=[("ms", ("", "[M+H]+", 207.1380, 5.0))]), IBU)[0][0] == passt.PASST
    [(status, satz)] = passt.pruefe(passt.Daten(ms=[("ms", ("", "[M+H]+", 207.2, 5.0))]), IBU)
    assert status == passt.WIDERSPRUCH and "207,2000 passt nicht" in satz
    assert passt.pruefe(passt.Daten(c=[("c", [180.6])]), IBU) == []  # ¹³C allein: nichts behaupten


def test_in_der_reaktion(w):  # noqa: F811
    w.neue_reaktion()
    w.haenge_an([DATEN / "ir/aceton.jdx"])
    assert not w.auswerten.isVisible()
    w.oeffne_datei(w.journal.dateien(w.e)[0])
    w.messung.inhalt.views[1].analyse()
    w._zur_reaktion()
    assert not w.auswerten.pruef_knopf.isVisible()  # ohne Produkt mit Struktur
    w.tabelle.setze_ein(Stoff(name="Ethanol", smiles="CCO", formula="C2H6O"), kern.PRODUKT)
    w._geaendert()
    assert w.auswerten.pruef_knopf.isVisible()
    w.auswerten.pruef_knopf.click()
    text = w.auswerten.befund.text()
    assert text.startswith(("Widerspruch", "Hinweis")) and "C=O" in text and "IR „aceton.jdx“" in text
    assert "nicht geprüft: ¹H-NMR, HRMS" in text and "kein Beweis" in text
    w.tabelle.rows[-1].smiles = "CC(C)=O"
    w._geaendert()
    assert not w.auswerten.befund.isVisible()  # galt für die alte Struktur
    w.auswerten.pruef_knopf.click()
    assert "zu erwarten ist: C=O" in w.auswerten.befund.text()
