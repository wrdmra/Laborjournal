"""Englische Berichte und Einlesen: unabhängig von der Programmsprache, gespeichert bleibt Deutsch."""

from datetime import datetime

import pytest

from laborjournal import bericht, kern, reihe, sprache, suche
from laborjournal.kern import Stoff


@pytest.fixture
def englisch():
    sprache.setze("en")
    try:
        yield
    finally:
        sprache.setze("de")


def versuch():
    e = kern.Experiment("LJ-001", temperatur="0,5 °C", angelegt="2026-12-24T20:39:00+01:00")
    kern.setze_ein(e.rows, Stoff(name="4-Bromanisol", formula="C7H7BrO", given="g", value=0.374), kern.EDUKT)
    kern.setze_ein(e.rows, Stoff(name="Phenylboronsäure", formula="C6H7BO2", given="eq", value=1.2), kern.REAGENZ)
    kern.setze_ein(e.rows, Stoff(name="4-Methoxybiphenyl", formula="C13H12O", given="g", value=0.318, schmelzpunkt="86,5 °C"),
                   kern.PRODUKT)
    e.aufreinigungen = [kern.Aufreinigung(kieselgel="25 g", loesungsmittel="1,4-Dioxan")]
    return e


def test_einlesen_in_beiden_sprachen(englisch):
    for text in ("1,5 equiv", "1.5 eq", "1,5 Äq."):
        assert kern.lies_menge(text, "eq") == ("eq", 1.5)
    assert kern.lies_menge("250 uL", "volumen") == ("ul", 250)
    assert kern.lies_dauer("2 days") == 172800 and kern.lies_dauer("1 h 30 min") == kern.lies_dauer("1 hr 30 mins") == 5400
    assert reihe.menge("5 mol%", Stoff(role=kern.KATALYSATOR)) == ("molpct", 5)
    with pytest.raises(ValueError, match="Cannot read"):
        kern.lies_menge("abc", "masse")


def test_bericht_englisch_bei_deutschem_programm():
    e = versuch()
    with sprache.fuer_bericht("en"):
        text = "\n".join(a[0] for art, *a in bericht.experimentalteil(e, [], []) if art == "text")
    assert "Amounts: 4-Bromoanisole (374 mg, 2.00 mmol, 1.00 equiv), Phenylboronic acid" in text
    assert "Purification: column chromatography (silica gel: 25 g; eluent: 1,4-Dioxan)." in text
    assert "Yield: 4-Methoxybiphenyl (318 mg, 1.73 mmol, 86%). mp 86.5 °C." in text
    assert "Einsatz: 4-Bromanisol (374 mg, 2,00 mmol, 1,00 Äq.)" in str(bericht.experimentalteil(e, [], []))


def test_datum_und_gespeichertes(englisch):
    assert bericht.zeitpunkt("2026-12-24T20:39:00+01:00") == "24 Dec 2026, 20:39"
    for text in ("24 Dec 2026, 20:39", "24.12.2026 20:39", "2026-12-24 20:39"):
        assert bericht.lies_zeitpunkt(text) == datetime(2026, 12, 24, 20, 39)
    e = versuch()
    assert suche.ausbeuten(e) == "Yield 86%" and e.status == "Geplant" and e.rows[0].role == "Edukt"
    kopf, _ = reihe.tabelle([e, versuch()])
    assert kopf == ["Entry", "Yield"]
