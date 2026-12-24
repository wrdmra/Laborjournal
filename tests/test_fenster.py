import json
from dataclasses import asdict

import pytest
from PySide6 import QtCore, QtWidgets

from laborjournal import fenster, kern
from laborjournal.kern import Stoff

PROPS = {"PropertyTable": {"Properties": [{"CID": 702, "SMILES": "CCO", "Title": "Ethanol"}]}}
SYN = {"InformationList": {"Information": [{"CID": 702, "Synonym": ["64-17-5"]}]}}


def warte(bedingung, ms=8000):
    uhr = QtCore.QElapsedTimer()
    uhr.start()
    while not bedingung() and uhr.elapsed() < ms:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 50)
    assert bedingung()


@pytest.fixture
def w(app, tmp_path):
    w = fenster.Hauptfenster(tmp_path / "journal")
    w.show()
    yield w
    w.close()


def test_ablauf_mit_automatischem_speichern(w, tmp_path):
    w.neue_reaktion()
    w.titel.setText("Oxidation")
    m = w.molekuele
    m.fetch = lambda url: json.dumps(SYN if "synonyms" in url else PROPS)
    m.eingabe.setText("64-17-5")
    m.suche()
    warte(lambda: m.stoffe)
    assert (m.stoffe[0].name, m.stoffe[0].cas) == ("Ethanol", "64-17-5")

    # aus der Molekülliste auf „Edukte“ ziehen, dann Masse in die Zelle eintragen
    t = w.tabelle
    assert t.dropMimeData(t.topLevelItem(0), -1, m.liste.mimeData([m.liste.item(0)]), QtCore.Qt.DropAction.CopyAction)
    warte(lambda: t.rows)
    t.topLevelItem(0).child(0).setText(fenster.MASSE, "4,607 g")
    warte(lambda: t.topLevelItem(0).child(0).text(fenster.MENGE) == "100 mmol")
    t.setze_ein(Stoff(name="n-BuLi", formula="C4H9Li", conc=2.5, solvent="Hexan"), kern.REAGENZ)
    t.topLevelItem(1).child(0).setText(fenster.AEQ, "1,5")
    warte(lambda: t.topLevelItem(1).child(0).text(fenster.VOLUMEN) == "60,0 mL")
    t.topLevelItem(1).child(0).setText(fenster.AEQ, "viel")  # ungültig: alter Wert bleibt
    warte(lambda: t.topLevelItem(1).child(0).text(fenster.AEQ) == "1,5")
    assert w.hinweis.isVisible()

    w.protokoll.was.setText("Rühren")
    w.protokoll.temperatur.setText("0 °C")
    w.protokoll.start()
    assert not w.e.schritte[0].ende
    w.protokoll._stopp(w.e.schritte[0])
    w.text.setPlainText("Gerührt.")
    warte(lambda: w.gespeichert.text() == "Gespeichert")
    d = json.loads((tmp_path / "journal/Experimente/LJ-001/reaktion.json").read_text(encoding="utf-8"))
    assert (d["name"], d["text"], d["rows"][1]["conc"], d["schritte"][0]["temperatur"]) == ("Oxidation", "Gerührt.", 2.5, "0 °C")
    assert json.loads((tmp_path / "journal/molekuele.json").read_text(encoding="utf-8"))[0]["name"] == "Ethanol"


def test_wechsel_verliert_nichts(w):
    w.neue_reaktion()
    w.titel.setText("Eins")
    w.neue_reaktion()
    w.titel.setText("Zwei")
    w.liste.setCurrentRow(1)
    assert w.titel.text() == "Eins"
    assert {e.name for e in kern.Journal(w.journal.ordner).experimente.values()} == {"Eins", "Zwei"}


def test_speicherfehler_bleibt_beim_experiment(w, monkeypatch):
    w.neue_reaktion()
    erstes = w.e
    w.neue_reaktion()
    w.text.setPlainText("wichtig")
    zweites = w.e

    def kaputt(e):
        raise PermissionError("gesperrt")

    with monkeypatch.context() as m:
        m.setattr(w.journal, "speichere", kaputt)
        w.liste.setCurrentRow(1)
        assert w.e is zweites and w.hinweis.isVisible()
        warte(lambda: w.liste.currentRow() == 0)  # Auswahl springt zurück
    w.liste.setCurrentRow(1)
    warte(lambda: w.e is erstes)
    assert kern.Journal(w.journal.ordner).experimente[zweites.id].text == "wichtig"


def test_zweites_fenster_gesperrt(w):
    with pytest.raises(OSError):
        fenster.Hauptfenster(w.journal.ordner)


def test_analytik_und_oeffnen(w, tmp_path, monkeypatch):
    w.neue_reaktion()
    ir = tmp_path / "probe.jdx"
    ir.write_text("##TITLE=x", encoding="utf-8")
    w.haenge_an([ir])
    t = w.analytik.tabelle
    t.item(0, 1).setText("IR, ATR")
    assert w.e.analysen == {"probe.jdx": "IR, ATR"}
    aufrufe = []
    monkeypatch.setattr(QtCore.QProcess, "startDetached", lambda *a: (aufrufe.append(a), (True, 1))[1])
    t.cellWidget(0, 0).click()
    assert aufrufe[0][1][-2:] == ["--peakwerk", str(w.journal.dateien(w.e)[0])]


def test_stoffdialog(app):
    d = fenster.StoffDialog(None, Stoff(name="n-BuLi", formula="C4H9Li"), True)
    d.conc.setText("abc")
    d._fertig()
    assert not d.result() and not d.fehler.isHidden()
    d.conc.setText("2,5")
    d.solvent.setText("Hexan")
    d._fertig()
    assert d.result() and kern.loesung(d.stoff) == "2,5 M in Hexan"
    d = fenster.StoffDialog(None, Stoff(name="x"), False)
    d.smiles.setText("CCO")
    d._struktur()
    d._fertig()
    assert asdict(d.stoff)["formula"] == "C2H6O"
