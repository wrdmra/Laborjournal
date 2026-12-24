"""„Weniger tippen“: Aufreinigung, Textbausteine, Konzentration."""

import zipfile
from dataclasses import asdict

import pytest
from PySide6 import QtCore, QtTest, QtWidgets

from laborjournal import bericht, fenster, kern
from laborjournal.kern import Stoff


@pytest.fixture
def w(app, tmp_path):
    def offline(url):
        raise ConnectionError("Tests ohne Netz")

    w = fenster.Hauptfenster(tmp_path / "journal")
    w.fetch = offline
    w.show()
    yield w
    w.close()


def waehle(w, kennung):
    w.liste.setCurrentItem(w._eintrag(w.journal.experimente[kennung]))


def test_aufreinigung(w, monkeypatch):
    w.neue_reaktion()
    erste = w.e
    assert w.rein_teil.isHidden() and w._ziel_rein.isHidden()
    w.plus_rein.click()
    assert not w.rein_teil.isHidden() and w.plus_rein.isHidden()
    karte = w.aufreinigung.karten[0]
    feld = lambda name: next(x for x in karte.findChildren(QtWidgets.QLineEdit) if x.accessibleName() == name and not x.isHidden())  # noqa: E731
    QtTest.QTest.keyClicks(feld("Kieselgel"), "30 g")
    QtTest.QTest.keyClicks(feld("Laufmittel"), "CH/EE 4:1")
    art = karte.findChild(fenster.Auswahl)
    art.setCurrentText("Umkristallisation")  # Kieselgel passt nicht dazu, bleibt aber gespeichert
    a = erste.aufreinigungen[0]
    assert (a.art, a.kieselgel, a.angaben()) == ("Umkristallisation", "30 g", "Lösungsmittel: CH/EE 4:1")
    assert any("30 g" in x.text() and not x.isHidden() for x in karte.findChildren(QtWidgets.QLabel))
    w.speichere()

    w.neue_reaktion()
    assert w.rein_teil.isHidden() and not w.aufreinigung.eintraege
    waehle(w, erste.id)
    assert not w.rein_teil.isHidden() and len(w.aufreinigung.karten) == 1
    neu = kern.Journal(w.journal.ordner).experimente[erste.id]
    assert neu.aufreinigungen == erste.aufreinigungen
    assert "Lösungsmittel: CH/EE 4:1" in str(bericht.bloecke(neu, []))
    assert w.journal.dupliziere(neu, "", True).aufreinigungen == neu.aufreinigungen
    assert not w.journal.dupliziere(neu, "", False).aufreinigungen

    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)
    w.aufreinigung._entferne(w.e.aufreinigungen[0])
    assert w.rein_teil.isHidden() and not w.plus_rein.isHidden()


def test_altes_journal_ohne_neue_felder():
    d = asdict(kern.Experiment("LJ-001"))
    del d["aufreinigungen"]
    assert kern.Experiment.from_dict(d).aufreinigungen == []


def test_textbausteine(w, monkeypatch):
    w.neue_reaktion()
    b = w.bausteine
    QtTest.QTest.keyClicks(w.text, "Vorher.")
    b.einfuegen(w.journal.bausteine[1].text)
    assert w.e.text == "Vorher. " + kern.BAUSTEINE[1].text
    assert w.text.textCursor().selectedText() == "…"
    QtTest.QTest.keyClick(w.text, QtCore.Qt.Key.Key_Z, QtCore.Qt.KeyboardModifier.ControlModifier)
    assert w.text.toPlainText() == "Vorher."
    assert not (w.journal.ordner / "bausteine.json").exists() and len(kern.BAUSTEINE) <= 10

    w.text.setPlainText("Zeile eins\nZeile zwei")
    w.text.selectAll()
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Mein Satz", True))
    b._neu()
    assert kern.Journal(w.journal.ordner).bausteine[-1] == kern.Baustein("Mein Satz", "Zeile eins\nZeile zwei")
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Anders", True))
    b._benenne_um(w.journal.bausteine[-1])
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)
    b._fuelle()  # über das Menü selbst: die Aktion muss den richtigen Baustein treffen
    loeschen = b.menu().actions()[-1].menu()
    loeschen.actions()[0].trigger()
    neu = kern.Journal(w.journal.ordner).bausteine
    assert neu[-1].name == "Anders" and len(neu) == len(kern.BAUSTEINE)
    zip_ordner = w.journal.ordner.parent / "backup"
    zip_ordner.mkdir()
    assert "bausteine.json" in zipfile.ZipFile(kern.sichere(w.journal.ordner, zip_ordner)).namelist()


def test_beschaedigte_bausteine_bleiben(tmp_path):
    (tmp_path / "bausteine.json").write_text("kaputt", encoding="utf-8")
    j = kern.Journal(tmp_path)
    with pytest.raises(OSError):
        j.speichere_bausteine([kern.Baustein("a", "b")])
    assert (tmp_path / "bausteine.json").read_text(encoding="utf-8") == "kaputt" and j.fehler


def test_konzentration(w):
    w.neue_reaktion()
    t = w.tabelle
    t.setze_ein(Stoff(name="Benzylalkohol", formula="C7H8O", given="g", value=1.08), kern.EDUKT)  # 1080 / 108,14 = 9,987 mmol
    assert kern.konzentration(w.e.rows) is None and w.konzentration.isHidden()
    t.setze_ein(Stoff(name="THF", formula="C4H8O", density=0.889), kern.LOESUNGSMITTEL)
    assert kern.konzentration(w.e.rows) is None  # Volumen fehlt
    t.topLevelItem(3).child(0).setText(fenster.VOLUMEN, "15")
    assert w.konzentration.text() == "Konzentration: 0,67 mol/L"  # 9,987 / 15
    t.setze_ein(Stoff(name="n-BuLi", formula="C4H9Li", conc=2.5, solvent="Hexan", given="eq", value=1.1), kern.REAGENZ)
    t.setze_ein(Stoff(name="TMEDA", formula="C6H16N2", density=0.775, given="ml", value=2.0), kern.REAGENZ)  # rein: zählt nicht
    assert w.konzentration.text() == "Konzentration: 0,51 mol/L"  # n-BuLi 10,99/2,5 = 4,39 mL; 9,987 / 19,39 = 0,51497
    assert "19,4 mL" in w.konzentration.toolTip() and "TMEDA" not in w.konzentration.toolTip()
    assert "0,51 mol/L" in str(bericht.bloecke(w.e, []))
    w.neue_reaktion()
    assert w.konzentration.isHidden() and not w.konzentration.text()
