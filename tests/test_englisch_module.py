"""Auswerten, Abgabe, Massen, Planen, Filter, Säule und Fotos auf Englisch."""

from datetime import date, datetime

import pytest
from peakwerk.nmr import core

from laborjournal import abgabe, filter as suchfilter, fotos, kern, massen, passt, planen, saeule, sprache
from laborjournal.kern import Stoff

IBU = "CC(C)Cc1ccc(cc1)C(C)C(=O)O"
BENZONITRIL = "N#Cc1ccccc1"


@pytest.fixture
def englisch():
    sprache.setze("en")
    try:
        yield
    finally:
        sprache.setze("de")


def _faelle():
    """Je Zweig von ``passt._satz`` mindestens ein Fall."""
    m = core.Multiplet
    aromat = m(7.0, 7.4, 7.2, "m", [], 4.0, 4.0)
    rest = m(0.8, 1.0, 0.9, "d", [6.6], 14.0, 14.0)
    zuviel = m(0.8, 1.0, 0.9, "d", [6.6], 40.0, 40.0)
    oh = m(11.0, 12.0, 11.5, "s", [], 1.0, 1.0)

    def ir(*gruppen):
        return [("ir", [{"group": g, "p": p} for g, p in gruppen])]

    return [(IBU, dict(h=[("roh", [aromat, rest])])), (IBU, dict(h=[("roh", [aromat, zuviel])])), (IBU, dict(h=[("roh", [rest])])),
            (IBU, dict(h=[("a", [aromat, rest, oh]), ("b", [rest])], ir=ir(("Carbonsäure", .9), ("Benzolring", .9)))),
            (IBU, dict(h=[("a", [aromat])], ir=ir(("O-H oder N-H", .9)))), (IBU, dict(h=[("a", [rest])], ir=ir(("Benzolring", .9)))),
            (IBU, dict(c=[("c", [180.6])], ir=ir(("Carbonsäure", .9)))), (IBU, dict(c=[("c", [30.0])], ir=ir(("Keton", .9)))),
            (IBU, dict(c=[("c", [180.6])], ir=ir(("Benzolring", .9)))), (BENZONITRIL, dict(c=[("c", [118.0])], ir=ir(("Nitril", .9)))),
            (BENZONITRIL, dict(c=[("c", [30.0])], ir=ir(("Nitril", .9)))), (BENZONITRIL, dict(ir=ir(("Keton", .99)))),
            (BENZONITRIL, dict(ir=ir(("Keton", .6)))), ("CCO", dict(ir=ir(("Keton", .4)))),
            (IBU, dict(ir=[("ir", [{"group": "Carbonsäure", "p": .3, "status": "offen"}])])), (IBU, dict(ms=[("ms", ("", "[M+H]+", 207.1380, 5.0))])), (IBU, dict(ms=[("ms", ("C13H18O3", "[M+H]+", 207.2, 5.0))]))]


def test_befunde_in_beiden_sprachen_gleich():
    faelle = _faelle()
    de = [passt.pruefe(passt.Daten(**d), s) for s, d in faelle]
    sprache.setze("en")
    try:
        en = [passt.pruefe(passt.Daten(**d), s) for s, d in faelle]
    finally:
        sprache.setze("de")
    assert [[s for s, _ in x] for x in de] == [[s for s, _ in x] for x in en]
    alle = " ".join(satz for x in en for _, satz in x)
    for wort in ("Das ", "nicht", "Struktur", "zeigt", " und ", "erwartet", "Gruppe", "Bande"):
        assert wort not in alle, wort
    for teil in ("add up to", "does not match (leftover", "does not match (signals", "plus 1 on O or N", "both indicate", "no matching broad",
                 "both show an aromatic", "nothing at 6.5", "no aromatic ring is apparent", "both show a C=O", "shows a C=O band",
                 "has a signal at 160", "both show a C≡N", "shows a C≡N band", "suggests “", "is visible", "was not detected",
                 "matches [M+H]+", "does not match [M+H]+", "MS tab", "what is expected", "a: "):
        assert teil in alle, teil


def test_filter_versteht_englisch(englisch):
    for frage, name in (("dichloromethane", "Dichlormethan"), ("DCM", "Dichlormethan"), ("toluene", "Toluol"),
                        ("triethyl", "Triethylamin"), ("Toluol", "Toluene")):
        assert suchfilter._stoffpruefung(frage)(Stoff(name=name)), frage
    assert not suchfilter._stoffpruefung("ethanol")(Stoff(name="Methanol"))
    assert suchfilter.temperaturen("-78 °C to rt") == ((-78.0, 25.0),)
    assert suchfilter.temperaturen("room temperature, overnight") == ((20.0, 25.0),)
    assert suchfilter.temperaturen("80 to 100 °C") == ((80.0, 100.0),)
    assert suchfilter.lies_datum("2026-12-24") == date(2026, 12, 24) == suchfilter.lies_datum("24.12.2026")
    k = suchfilter.Kriterien(ausbeute_von=70.5, stoff="THF", stoff_rolle=kern.LOESUNGSMITTEL, datum_von=date(2026, 3, 1))
    assert suchfilter.worte(k) == ["Yield from 70.5%", "Compound “THF” (solvent)", "created from 1 Mar 2026"]


def test_zahlen_und_texte(englisch):
    m = massen.masse(Stoff(name="Ibuprofen", smiles=IBU, role=kern.PRODUKT))
    assert massen.zuordnung("207,1380", [m]) == "Matches the product: [M+H]+ of Ibuprofen, deviation +0.2 ppm."
    for aussehen, zustand in (("white solid", abgabe.FEHLT), ("colorless needles", abgabe.FEHLT), ("off-white powder", abgabe.FEHLT),
                              ("yellow oil", abgabe.UNNOETIG), ("colorless liquid", abgabe.UNNOETIG), ("foil", abgabe.UNKLAR)):
        assert abgabe._schmelzpunkt(Stoff(aussehen=aussehen))[0] == zustand, aussehen
    a = kern.Aufreinigung(rohmasse="1,2 g")
    a.fraktionen = [["1-3", "product", "900 mg"]]
    assert saeule.bilanz(a) == "Total 900 mg from 1.20 g crude product (75%)"
    with sprache.fuer_bericht("de"):
        assert saeule.bilanz(a).startswith("Zusammen")
    assert planen._prozent_text(72.5) == "72.5"
    assert fotos.zeittext(datetime(2026, 12, 24, 20, 39).timestamp()) == "24 Dec 2026, 20:39"
