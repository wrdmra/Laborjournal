"""Etappe 2: Papierkorb, Namensvorschlag, Tastenkürzel."""

import json
import shutil

import pytest
from PySide6 import QtCore, QtTest, QtWidgets
from test_fenster import DATEN, offline

from laborjournal import bericht, fenster, kern, papierkorb
from laborjournal.kern import Stoff


@pytest.fixture
def w(app, tmp_path):
    w = fenster.Hauptfenster(tmp_path / "journal")
    w.fetch = offline
    w.show()
    w.activateWindow()
    QtTest.QTest.qWait(50)
    yield w
    w.close()


def test_namensvorschlag(tmp_path):
    j = kern.Journal(tmp_path)
    e = j.neu()
    assert kern.anzeigename(e) == "Ohne Namen"
    e.rows = [Stoff(name="Benzaldehyd", role=kern.EDUKT)]
    assert kern.anzeigename(e) == "Umsetzung von Benzaldehyd"
    e.rows.append(Stoff(name="Ibuprofen", role=kern.PRODUKT))
    assert kern.anzeigename(e) == "Synthese von Ibuprofen" and e.name == ""
    assert bericht.bloecke(e, [])[0] == ("titel", "Synthese von Ibuprofen")
    e.name = "Mein Versuch"
    assert kern.anzeigename(e) == "Mein Versuch"


def test_reaktion_zurueckholen(tmp_path):
    j = kern.Journal(tmp_path)
    p = kern.Projekt("Praktikum")
    j.projekte.append(p)
    e = j.neu("Alt", p.id)
    j.loesche(e)
    j.projekte.clear()  # Projekt inzwischen gelöscht, Nummer anderweitig vergeben
    andere = kern.Experiment(e.id, "Neu")
    (j._basis / andere.id).mkdir()
    j.speichere(andere)
    j.experimente[andere.id] = andere
    [x] = papierkorb.eintraege(j)
    assert x.e.name == "Alt" and x.datei is None
    zurueck, hinweis = papierkorb.hole_zurueck(j, x)
    assert zurueck.id != andere.id and zurueck.projekt == "" and zurueck.id in hinweis
    neu_geladen = kern.Journal(tmp_path).experimente
    assert neu_geladen[andere.id].name == "Neu" and neu_geladen[zurueck.id].name == "Alt"
    assert not papierkorb.eintraege(j) and not (j._basis / zurueck.id / kern.MARKE).exists()


def test_messung_zurueckholen_ohne_zu_ueberschreiben(tmp_path):
    j = kern.Journal(tmp_path / "j")
    e = j.neu("Versuch")
    quelle = tmp_path / "a.csv"
    quelle.write_text("alt")
    datei = j.haenge_an(e, quelle)
    e.analysen[datei.name] = "Rohprodukt"
    j.entferne_datei(e, datei)
    quelle.write_text("neu")
    j.haenge_an(e, quelle)
    [x] = papierkorb.eintraege(j)
    _, hinweis = papierkorb.hole_zurueck(j, x)
    assert [p.read_text() for p in j.dateien(e)] == ["alt", "neu"]  # „a (2).csv“ sortiert vor „a.csv“
    assert e.analysen == {"a (2).csv": "Rohprodukt"} and "a (2).csv" in hinweis and not papierkorb.eintraege(j)


def test_messung_einer_geloeschten_reaktion_wartet(tmp_path):
    j = kern.Journal(tmp_path / "j")
    e = j.neu("Versuch")
    (tmp_path / "a.csv").write_text("x")
    j.entferne_datei(e, j.haenge_an(e, tmp_path / "a.csv"))
    j.loesche(e)
    messung = next(x for x in papierkorb.eintraege(j) if x.datei)
    assert messung.e is None and messung.nummer == e.id


def test_nmr_auswertung_kommt_mit_zurueck(w, tmp_path, monkeypatch):
    w.neue_reaktion()
    w.haenge_an([DATEN / "ibuprofen_1h", DATEN / "ibuprofen_13c"])
    h = w.journal.daten(w.e) / "ibuprofen_1h"

    def nmr(name):
        w.oeffne_datei(w.journal.daten(w.e) / name)
        return w.messung.inhalt.views[0]

    v = nmr("ibuprofen_1h")
    v.ds.integrals.append([7.0, 7.4, 1.0])
    w._zur_reaktion()
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)
    w._entferne_datei(h)
    v = nmr("ibuprofen_13c")
    v.ds.integrals.append([20.0, 30.0, 1.0])
    w._zur_reaktion()
    shutil.copytree(DATEN / "ibuprofen_1h", tmp_path / "ibuprofen_1h")
    w.haenge_an([tmp_path / "ibuprofen_1h"])  # gleicher Name wieder da: die alte Messung darf sie nicht ersetzen
    [x] = papierkorb.eintraege(w.journal)
    papierkorb.hole_zurueck(w.journal, x)
    v = nmr("ibuprofen_1h (2)")
    stand = {d.spec.path.resolve().relative_to(w.journal.daten(w.e).resolve()).parts[0]: len(d.integrals) for d in v.sets}
    assert stand == {"ibuprofen_13c": 1, "ibuprofen_1h": 0, "ibuprofen_1h (2)": 1}
    w._zur_reaktion()
    daten = json.loads((w.journal.daten(w.e).parent / "Auswertung" / kern.NMR_AUSWERTUNG).read_text(encoding="utf-8"))
    # die neue, noch unbearbeitete „ibuprofen_1h“ steht erst nach der nächsten Änderung darin
    namen = sorted(s["path"].replace("\\", "/").split("/Daten/")[1].split("/")[0] for s in daten["nmr"])
    assert namen == ["ibuprofen_13c", "ibuprofen_1h (2)"]


def test_tasten(w, monkeypatch):
    Qt = QtCore.Qt
    strg, alt = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.AltModifier

    def taste(k, mod=Qt.KeyboardModifier.NoModifier):
        QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget() or w, k, mod)
        QtTest.QTest.qWait(20)

    p = kern.Projekt("Praktikum")
    w.journal.projekte.append(p)
    w._zeige_liste()
    w._zu_projekt(p.id)
    taste(Qt.Key.Key_N, strg)
    erste = w.e
    assert erste.projekt == p.id and QtWidgets.QApplication.focusWidget() is w.titel
    taste(Qt.Key.Key_N, strg)
    assert w.e is not erste and w.e.projekt == p.id
    taste(Qt.Key.Key_Escape)  # beim Tippen bleibt die Reaktion offen
    assert w.e is not None
    taste(Qt.Key.Key_F, strg)
    assert QtWidgets.QApplication.focusWidget() is w.suche
    w.text.setFocus()
    QtTest.QTest.keyClicks(w.text, "abc")
    taste(Qt.Key.Key_Z, strg)
    assert w.text.toPlainText() == ""
    gefragt = []
    monkeypatch.setattr(fenster.DuplizierDialog, "exec", lambda d: gefragt.append(d) or False)
    taste(Qt.Key.Key_D, strg)
    assert gefragt
    taste(Qt.Key.Key_Left, alt)
    assert w.e is None and w.kopftitel.text() == "Praktikum"
    w.liste.setCurrentItem(w._eintrag(erste))
    w.liste.setFocus()
    taste(Qt.Key.Key_Escape)
    assert w.e is None
    # Messung: zurück zur Reaktion; im Spektrum gehört Esc Peakwerk
    w.liste.setCurrentItem(w._eintrag(erste))
    w.haenge_an([DATEN / "ibuprofen_1h"])
    w.oeffne_datei(w.journal.dateien(w.e)[0])
    w.messung.setFocus()
    taste(Qt.Key.Key_Escape)
    assert w.seiten.currentWidget() is w.messung
    taste(Qt.Key.Key_Left, alt)
    assert w.seiten.currentIndex() == 1 and w.e is erste
