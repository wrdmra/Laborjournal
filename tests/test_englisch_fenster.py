"""Hauptfenster auf Englisch: gespeichert bleibt deutsch, die Suche findet Englisches, Berichte haben ihre eigene Sprache."""

import json

import pytest

from laborjournal import fenster, kern, sprache
from laborjournal.kern import Stoff


@pytest.fixture
def w(app, tmp_path):
    sprache.setze("en")
    try:
        w = fenster.Hauptfenster(tmp_path / "journal")
        w.fetch = lambda url: (_ for _ in ()).throw(ConnectionError("Tests ohne Netz"))
        yield w
        w.close()
    finally:
        sprache.setze("de")
        fenster.einstellungen().remove("berichtsprache")


def test_status_und_suche(w):
    w.neue_reaktion()
    w.tabelle.setze_ein(Stoff(name="Dichlormethan", formula="CH2Cl2"), kern.LOESUNGSMITTEL)
    assert w.status.itemText(1) == "Running"
    w.status.setCurrentIndex(1)
    assert w.speichere()
    assert json.loads((w.journal.daten(w.e).parent / "reaktion.json").read_text(encoding="utf-8"))["status"] == "Läuft"
    for begriff in ("running", "dichloromethane", "dichlormethan"):
        w.suche.setText(begriff)
        assert w.e.id in w._treffer(), begriff


def test_berichtssprache(w):
    assert w._in_berichtssprache(lambda: (sprache.deutsch(), sprache.i18n.LANG)) == (False, "en")  # wie das Programm
    fenster.einstellungen().setValue("berichtsprache", "de")
    assert w._in_berichtssprache(lambda: (sprache.deutsch(), sprache.i18n.LANG)) == (True, "de")
    assert not sprache.deutsch() and sprache.i18n.LANG == "en"


def test_sprachwahl(w, monkeypatch):
    hinweise = []
    monkeypatch.setattr(fenster.QtWidgets.QMessageBox, "information", lambda *a: hinweise.append(a[2]))
    sm = next(a for a in w._menue().actions() if a.text() == "Sprache / Language").menu()
    next(a for a in sm.actions() if a.text() == "Programm: Deutsch").trigger()
    assert fenster.einstellungen().value("sprache") == "de" and "Neustart" in hinweise[0] and "restarting" in hinweise[0]
    fenster.einstellungen().remove("sprache")
