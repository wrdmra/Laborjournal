"""Umsatz und NMR-Ausbeute aus dem ¹H-Spektrum."""

import pytest
from test_fenster import DATEN, w, waehle  # noqa: F401 – Fixture

from laborjournal import bericht, kern, umsatz
from laborjournal.auswerten import UmsatzDialog
from laborjournal.kern import Stoff

SP = umsatz.Spektrum("roh", [umsatz.Signal("δ 10,00 (s)", 0.8), umsatz.Signal("δ 4,68 (s)", 0.4),
                             umsatz.Signal("δ 6,10 (s)", 1.5), umsatz.Signal("δ 1,00 (s)", 0.0)])


def test_rechnung():
    # Produkt 0,8/1 H = 0,8; Edukt 0,4/2 H = 0,2 → 80 %
    u = umsatz.berechne(SP, 1, "2", 0, "1")
    assert u.umsatz == pytest.approx(80) and u.ausbeute is None
    # Standard 1,5/3 H = 0,5 entspricht 2 mmol → Produkt 0,8/0,5 · 2 = 3,2 mmol von 5 mmol = 64 %
    u = umsatz.berechne(SP, 1, "2", 0, "1", 2, "3", "2,0", "Benzaldehyd", 5.0)
    assert u.ausbeute == pytest.approx(64) and "nicht isoliert" in umsatz.text(u)
    assert umsatz.vorschlag_h(2.04) == "2" and umsatz.vorschlag_h(0.8) == "" and umsatz.vorschlag_h(0.02) == ""


@pytest.mark.parametrize("args, meldung", [
    ((0, "1", 0, "1"), "eigenes Signal"), ((1, "0", 0, "1"), "ab 1"), ((1, "", 0, "1"), "ab 1"),
    ((3, "1", 0, "1"), "nicht größer als 0"), ((1, "2", 0, "1", 0, "3", "1", "", 5.0), "eigenes Signal"),
    ((1, "2", 0, "1", 2, "3", "nix", "", 5.0), "mmol"), ((1, "2", 0, "1", 2, "3", "1", "", None), "theoretische")])
def test_unmoegliche_eingaben(args, meldung):
    with pytest.raises(ValueError, match=meldung):
        umsatz.berechne(SP, *args)


def test_signale_wie_im_spektrum():
    mults = [{"center": 7.2, "kind": "d", "nh": 2.0, "integral": 20.0}, {"center": 1.0, "kind": "t", "nh": 3.0, "integral": 30.0}]
    assert umsatz.signale({"mults": mults}) == [umsatz.Signal("δ 7,20 (d)", 2.0), umsatz.Signal("δ 1,00 (t)", 3.0)]
    ints = {"mults": mults, "int_ref": 10.0, "integrals": [[0.9, 1.1, 30.0], [3.0, 3.5, 5.0]]}
    assert umsatz.signale(ints) == [umsatz.Signal("δ 3,50–3,00", 0.5), umsatz.Signal("δ 1,00 (t)", 3.0)]


def test_in_der_reaktion(w):  # noqa: F811
    from peakwerk.nmr import core

    w.neue_reaktion()
    w.tabelle.setze_ein(Stoff(name="Alkohol", smiles="OCc1ccccc1", formula="C7H8O", given="n", value=5), kern.EDUKT)
    w.tabelle.setze_ein(Stoff(name="Benzaldehyd", smiles="O=Cc1ccccc1", formula="C7H6O"), kern.PRODUKT)
    assert not w.auswerten.isVisible()
    w.haenge_an([DATEN / "ibuprofen_1h"])
    w.oeffne_datei(w.journal.dateien(w.e)[0])
    v = w.messung.inhalt.views[0]
    v.ds.mults = [core.Multiplet(9.9, 10.1, 10.0, "s", [], 8.0, 0.8), core.Multiplet(4.6, 4.8, 4.7, "s", [], 4.0, 0.4)]
    w._zur_reaktion()
    assert w.auswerten.umsatz_knopf.isVisible() and not w.auswerten.ergebnis.isVisible()
    d = UmsatzDialog(w, w.e, w.auswerten.spektren)
    assert not d.ok.isEnabled()
    d.edukt.setCurrentIndex(1)
    d.produkt.setCurrentIndex(0)
    d.edukt_h.setText("2")
    d.produkt_h.setText("1")
    assert d.ok.isEnabled() and d.wert.umsatz == pytest.approx(80)
    w.e.nmr_umsatz = d.wert
    w._geaendert()
    w.speichere()
    geladen = kern.Journal(w.journal.ordner).experimente[w.e.id]
    assert geladen.nmr_umsatz == d.wert
    texte = [a[0] for art, *a in bericht.bloecke(geladen, []) if art in ("kopf", "text")]
    assert "Analytik" in texte and any(t.startswith("Umsatz laut ¹H-NMR: 80 %") for t in texte)
