import json
from dataclasses import asdict
from pathlib import Path

import pytest
from PySide6 import QtCore, QtWidgets

from laborjournal import bericht, fenster, kern
from laborjournal.kern import Stoff

PROPS = {"PropertyTable": {"Properties": [{"CID": 702, "SMILES": "CCO", "Title": "Ethanol"}]}}
SYN = {"InformationList": {"Information": [{"CID": 702, "Synonym": ["64-17-5"]}]}}


def warte(bedingung, ms=8000):
    uhr = QtCore.QElapsedTimer()
    uhr.start()
    while not bedingung() and uhr.elapsed() < ms:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 50)
    assert bedingung()


def waehle(w, kennung):
    w.liste.setCurrentItem(w._eintrag(w.journal.experimente[kennung]))


def offline(url):
    raise ConnectionError("Tests ohne Netz")


@pytest.fixture
def w(app, tmp_path):
    w = fenster.Hauptfenster(tmp_path / "journal")
    w.fetch = offline
    w.show()
    yield w
    w.close()


def test_ablauf_mit_automatischem_speichern(w, tmp_path, monkeypatch):
    w.neue_reaktion()
    w.titel.setText("Oxidation")
    t = w.tabelle

    def suche(d):  # „+ Edukt“: CAS-Nummer eingeben und suchen
        d.fetch = lambda url: json.dumps(SYN if "synonyms" in url else PROPS)
        d.eingabe.setText("64-17-5")
        d.suche()
        warte(lambda: d.stoff)
        return True

    with monkeypatch.context() as m:
        m.setattr(fenster.NeuDialog, "exec", suche)
        t.itemWidget(t.topLevelItem(0), 0).findChild(QtWidgets.QPushButton).click()
    assert (t.rows[0].name, t.rows[0].cas, t.rows[0].role, t.rows[0].ref) == ("Ethanol", "64-17-5", kern.EDUKT, True)
    # ins Lösungsmittel ziehen und zurück
    for gruppe, rolle in ((3, kern.LOESUNGSMITTEL), (0, kern.EDUKT)):
        zeile = next(t.topLevelItem(g).child(0) for g in range(5) if t.topLevelItem(g).childCount())
        assert t.dropMimeData(t.topLevelItem(gruppe), -1, t.mimeData([zeile]), QtCore.Qt.DropAction.CopyAction)
        warte(lambda: t.rows[0].role == rolle)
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
    waehle(w, "LJ-001")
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
        waehle(w, erstes.id)
        assert w.e is zweites and w.hinweis.isVisible()
        warte(lambda: w.liste.currentItem().data(0, w.liste.EXPERIMENT) == zweites.id)  # Auswahl springt zurück
    waehle(w, erstes.id)
    warte(lambda: w.e is erstes)
    assert kern.Journal(w.journal.ordner).experimente[zweites.id].text == "wichtig"


def test_zweites_fenster_gesperrt(w):
    with pytest.raises(OSError):
        fenster.Hauptfenster(w.journal.ordner)


DATEN = Path(__file__).parents[1] / "vendor/peakwerk/tests/data"


def test_spektrum_im_programm_mit_auswertung(w, tmp_path):
    w.neue_reaktion()
    w.haenge_an([DATEN / "ibuprofen_1h", DATEN / "ir/aceton.jdx"])
    t = w.analytik.tabelle
    t.item(0, 1).setText("IR, ATR")
    assert w.e.analysen == {"aceton.jdx": "IR, ATR"}
    t.cellWidget(0, 0).click()
    assert w.seiten.currentWidget() is w.messung and w.messung.titel.text() == "IR, ATR – aceton.jdx"
    assert w.messung.inhalt.tabs.currentWidget().path.name == "aceton.jdx" and w.messung.inhalt.isVisible()
    w._zur_reaktion()
    ablage = w.journal.ordner / "Experimente/LJ-001/Auswertung"
    assert w.seiten.currentIndex() == 1 and [p.name for p in ablage.iterdir()] == ["aceton.jdx.aprog"]  # auch nur angesehen: für den Bericht

    t.cellWidget(1, 0).click()
    nmr = w.messung.inhalt.views[0]
    assert len(nmr.sets) == 1 and nmr.window() is w.messung.inhalt
    nmr.sets[0].integrals.append([7.0, 7.4, 1.0])
    w._zur_reaktion()
    assert (ablage / kern.NMR_AUSWERTUNG).exists()

    # Backup an anderer Stelle: Integral noch da, Rohdaten aus dem neuen Ordner
    kern.stelle_her(kern.sichere(w.journal.ordner, tmp_path), tmp_path / "umgezogen")
    assert w.oeffne_journal(tmp_path / "umgezogen")
    waehle(w, "LJ-001")
    w.analytik.tabelle.cellWidget(1, 0).click()
    satz = w.messung.inhalt.views[0].sets[0]
    assert [list(x) for x in satz.integrals] == [[7.0, 7.4, 1.0]] and "umgezogen" in str(satz.spec.path)
    assert w.messung.fehler.isHidden()
    w._zur_reaktion()

    (tmp_path / "umgezogen/Experimente/LJ-001/Auswertung" / kern.NMR_AUSWERTUNG).write_text("{kaputt", encoding="utf-8")
    w.analytik.tabelle.cellWidget(1, 0).click()
    assert len(w.messung.inhalt.views[0].sets) == 1 and not w.messung.fehler.isHidden()


def test_schritte_zur_auswahl(w):
    w.neue_reaktion()
    p = w.protokoll
    assert p.was.text() == ""
    for _ in range(2):  # derselbe Schritt geht auch zweimal hintereinander
        p.auswahl.setCurrentIndex(p.auswahl.findText("Refluxieren"))
        p.start()
    p.was.setText("Trocknen")  # eigener Text bleibt, wie er ist
    p.was.returnPressed.emit()
    assert [s.text for s in w.e.schritte] == ["Refluxieren", "Refluxieren", "Trocknen"] and p.was.text() == ""


def test_mengen_eintragen(w):
    """Klick ins Feld, Zahl tippen, Enter: wie es der Nutzer macht."""
    from PySide6 import QtTest

    w.neue_reaktion()
    t = w.tabelle
    lang = "4′-[(tert-Butyldimethylsilyl)oxy]-3′-formyl-[1,1′-biphenyl]-4-carbonsäuremethylester"
    t.setze_ein(Stoff(name=lang * 3, formula="C10H10", density=1.0), kern.EDUKT)
    t.setze_ein(Stoff(name="B", formula="C5H10"), kern.EDUKT)
    kurz, hoch = t.topLevelItem(0).child(1), t.topLevelItem(0).child(0)
    assert t.visualItemRect(hoch).height() > t.visualItemRect(kurz).height()  # umgebrochen statt abgeschnitten

    def tippe(zeile, spalte, text):
        item = t.topLevelItem(0).child(zeile)
        t.scrollToItem(item)
        punkt = t.visualRect(t.indexFromItem(item, spalte)).center()
        QtTest.QTest.mouseClick(t.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=punkt)
        feld = next((f for f in t.viewport().findChildren(QtWidgets.QLineEdit) if f.isVisible()), None)
        if feld:
            feld.clear()
            QtTest.QTest.keyClicks(feld, text)
            QtTest.QTest.keyClick(feld, QtCore.Qt.Key.Key_Return)
            warte(lambda: t.topLevelItem(0).child(zeile) is not item)  # Tabelle neu aufgebaut
        return feld is not None

    a, b = t.rows
    zelle = lambda z, c: t.topLevelItem(0).child(z).text(c)  # noqa: E731
    assert tippe(0, fenster.MASSE, "1,3") and (a.given, a.value) == ("g", 1.3)  # ohne Einheit: Gramm
    assert zelle(0, fenster.MENGE) == zelle(1, fenster.MENGE) == "9,99 mmol"  # zweites Edukt: von selbst 1 Äq.
    assert not tippe(0, fenster.AEQ, "2") and a.ref  # fest
    tippe(0, fenster.MASSE, "2,6")
    assert zelle(1, fenster.MASSE) == "1,40 g" and zelle(0, fenster.AEQ).startswith("1,00")
    tippe(0, fenster.VOLUMEN, "3 mL")
    assert (a.given, a.value) == ("ml", 3) and zelle(0, fenster.MASSE) == "3,00 g"
    tippe(1, fenster.MASSE, "1,7")  # tatsächlich zugegeben
    assert (b.given, b.value) == ("g", 1.7) and zelle(1, fenster.AEQ) == "1,05"
    tippe(1, fenster.MASSE, "")
    assert (b.given, b.value) == ("eq", 1.0)
    zellen = t.itemDelegate()
    index = t.indexFromItem(t.topLevelItem(0).child(1), fenster.MASSE)
    zellen.setModelData(QtWidgets.QLineEdit(index.data()), t.model(), index)  # nur angesehen: bleibt berechnet
    assert b.given == "eq"


def test_nmr_spektren_einer_reaktion_gemeinsam(w):
    w.neue_reaktion()
    w.haenge_an([DATEN / "ibuprofen_1h", DATEN / "ir/aceton.jdx", DATEN / "ibuprofen_13c", DATEN / "ibuprofen_cosy"])
    w.e.analysen["ibuprofen_1h"] = "Rohprodukt"
    dateien = {p.name: p for p in w.journal.dateien(w.e)}
    ablage = w.journal.daten(w.e).parent / "Auswertung"

    def nmr(name):
        w.oeffne_datei(dateien[name])
        return w.messung.inhalt.views[0]

    v = nmr("ibuprofen_1h")
    namen = [v.list.item(i).text() for i in range(v.list.count())]
    assert namen[0] == "13C  ibuprofen_13c" and namen[1] == "1H  Rohprodukt" and len(namen) == 3
    assert w.messung.titel.text() == "1H  Rohprodukt" and v.right.isHidden()
    assert [i.text() for i in v.list.selectedItems()] == ["1H  Rohprodukt"]
    w.messung.rechts.click()
    assert not v.right.isHidden()
    v.ds.integrals.append([7.0, 7.4, 1.0])
    w._zur_reaktion()

    v = nmr("ibuprofen_13c")  # andere Messung, dieselbe Auswertung
    assert v.ds.spec.nucleus == "13C" and [list(x) for x in v.sets[1].integrals] == [[7.0, 7.4, 1.0]]
    w._zur_reaktion()

    # Auswertung je Spektrum aus 0.4 wird übernommen
    (ablage / kern.NMR_AUSWERTUNG).rename(ablage / "ibuprofen_1h.aprog")
    v = nmr("ibuprofen_1h")
    assert len(v.sets) == 3 and sum(len(getattr(d, "integrals", [])) for d in v.sets) == 1
    w._zur_reaktion()

    w.journal.entferne_datei(w.e, dateien["ibuprofen_13c"])
    v = nmr("ibuprofen_1h")
    assert len(v.sets) == 2 and len(v.ds.integrals) == 1 and w.messung.fehler.isHidden()


def test_schlanke_ansichten(app):
    """Alles Ausgeblendete gibt es in Peakwerk noch unter diesem Namen, das Übrige bleibt sichtbar."""
    from laborjournal import messung

    a = messung.Auswertung()
    knoepfe = [b for v in a.views for b in v.findChildren(QtWidgets.QAbstractButton)]
    abschnitte = [s for v in a.views for s in v.findChildren(messung.ui.Section)]
    assert messung.KNOEPFE <= {b.text() for b in knoepfe}
    assert messung.ABSCHNITTE <= {s.head.text().replace("&&", "&") for s in abschnitte}
    assert all(b.isHidden() == (b.text() in messung.KNOEPFE) for b in knoepfe if b.text() in messung.KNOEPFE | {"Analysieren"})
    assert a.views[1].diff_k.isHidden()


def test_verwendete_stoffe_werden_vorgeschlagen(w, monkeypatch):
    w.neue_reaktion()
    buli = Stoff(name="n-BuLi", formula="C4H9Li", conc=2.5, solvent="Hexan", given="eq", value=1.1)
    w._merke_stoff(buli)
    w._merke_stoff(buli)
    d = fenster.NeuDialog(w, kern.REAGENZ, w.journal.molekuele)
    assert d.liste.count() == 1 and "2,5 M in Hexan" in d.liste.item(0).text()
    d.eingabe.setText("thf")
    assert d.liste.item(0).isHidden()
    d._bekannt(d.liste.item(0))
    assert d.stoff.conc == 2.5 and d.stoff.value is None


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


def test_projekte_und_unterprojekte(w, monkeypatch):
    namen = iter(["Praktikum X", "Versuch 10", "Versuch 2"])
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: (next(namen), True))
    w.neues_projekt()
    x = w.journal.projekte[0]
    w.neues_projekt(x.id)
    w.neues_projekt(x.id)
    v10, v2 = w.journal.projekte[1:]
    w.neue_reaktion(v2.id)
    w.titel.setText("Grignard")
    oben = w.liste.topLevelItem(0)
    assert [oben.child(i).text(0) for i in range(2)] == ["Versuch 2", "Versuch 10"]
    assert oben.child(0).child(0).text(0).startswith("Grignard") and w.info.text().startswith("Praktikum X / Versuch 2")

    oben.setExpanded(False)
    w._zeige_liste()
    assert not w.liste.topLevelItem(0).isExpanded()  # bleibt zu
    w.suche.setText("versuch 2")
    assert w.liste.topLevelItem(0).isExpanded() and w.liste.topLevelItem(0).childCount() == 1
    w.suche.clear()

    w._verschiebe("experiment", w.e.id, v10.id)
    w._verschiebe("projekt", x.id, v2.id)  # in sich selbst: abgelehnt
    assert x.eltern == "" and w.hinweis.isVisible()
    w._loesche_projekt(v10)  # nicht leer
    w._loesche_projekt(v2)
    assert w.speichere()
    neu = kern.Journal(w.journal.ordner)
    assert [p.name for p in neu.pfad(neu.experimente[w.e.id].projekt)] == ["Praktikum X", "Versuch 10"]
    assert len(neu.projekte) == 2


def test_duplizieren(w, monkeypatch):
    j = w.journal
    j.projekte = [kern.Projekt("Unter", "o", "u"), kern.Projekt("Oben", "", "o")]
    w.neue_reaktion("o")
    alt = w.e
    w.titel.setText("Kupplung")
    w.temperatur.setText("80 °C")
    w.text.setPlainText("Gerührt.")
    for s, rolle in ((Stoff(name="A", formula="C6H6", given="mg", value=78.0), kern.EDUKT),
                     (Stoff(name="n-BuLi", formula="C4H9Li", conc=2.5, given="eq", value=1.1), kern.REAGENZ),
                     (Stoff(name="P", formula="C6H12"), kern.PRODUKT)):
        w.tabelle.setze_ein(s, rolle)
    alt.rows[2].given, alt.rows[2].value = "mg", 50.0
    alt.schritte.append(kern.Schritt("Zutropfen", "0 °C", kern.jetzt(), kern.jetzt()))
    (j.daten(alt)).mkdir()
    (j.daten(alt) / "ir.jdx").write_text("x")

    def waehle_ziel(alles):
        def exec_(d):
            assert d.projekt == alt.projekt  # vorgewählt: der bisherige Ordner
            d.baum.setCurrentItem(d.baum.findItems("Unter", QtCore.Qt.MatchFlag.MatchRecursive)[0])
            d.mit_allem.setChecked(alles)
            return True
        monkeypatch.setattr(fenster.DuplizierDialog, "exec", exec_)

    waehle_ziel(False)
    w.dupliziere(alt)
    leer = w.e
    assert leer.id != alt.id and (leer.name, leer.projekt, leer.temperatur, leer.text) == ("Kupplung", "u", "80 °C", "")
    assert [(r.name, r.role, r.conc, r.value) for r in leer.rows] == [
        ("A", kern.EDUKT, None, None), ("n-BuLi", kern.REAGENZ, 2.5, None), ("P", kern.PRODUKT, None, None)]
    assert leer.rows[0].ref and not leer.schritte

    waehle_ziel(True)
    w.dupliziere(alt)
    voll = w.e
    assert [r.value for r in voll.rows] == [78.0, 1.1, None] and voll.text == "Gerührt." and not j.dateien(voll)
    assert (voll.schritte[0].text, voll.schritte[0].start, voll.schritte[0].dauer()) == ("Zutropfen", "", "")
    assert bericht.bloecke(voll, [])
    voll.rows[0].value = 1.0
    assert alt.rows[0].value == 78.0 and alt.schritte[0].ende  # das Original bleibt, wie es ist
    w.protokoll._beginne(voll.schritte[0])
    w.protokoll._stopp(voll.schritte[0])
    assert w.speichere()
    neu = kern.Journal(j.ordner)
    assert neu.experimente[voll.id].schritte[0].ende and neu.experimente[alt.id].rows[2].value == 50.0


def test_literatur(w):
    antwort = {"message": {"title": ["Ein <i>Titel</i>"], "author": [{"given": "A.", "family": "Muster"}], "volume": "5",
                           "short-container-title": ["J. Test"], "issued": {"date-parts": [[1999, 1]]}, "page": "1-9"}}
    urls = []
    w.fetch = lambda url: (urls.append(url), json.dumps(antwort))[1]
    w.neue_reaktion()
    e = w.e
    w._neue_literatur("https://pubs.acs.org/doi/full/10.1234/abc.5")
    w.neue_reaktion()  # Antwort kommt erst, wenn schon eine andere Reaktion offen ist
    warte(lambda: e.literatur[0].text)
    assert urls == ["https://api.crossref.org/works/10.1234%2Fabc.5"]
    z = kern.Journal(w.journal.ordner).experimente[e.id].literatur[0]
    assert (z.link, z.text) == ("https://doi.org/10.1234/abc.5", "A. Muster, Ein Titel, J. Test 1999, 5, 1-9")


def test_strukturen_schwarz(app):
    bild = fenster.strukturbild("O=C(O)c1ccc(Br)cc1N", 200, 120).toImage()
    farben = {bild.pixelColor(x, y).getRgb()[:3] for x in range(bild.width()) for y in range(bild.height())}
    assert len(farben) > 1 and all(max(f) - min(f) < 8 for f in farben)


def test_abruf_wiederholt_nur_bei_ueberlastung(monkeypatch):
    antworten = [ConnectionError("HTTP 503"), ConnectionError("HTTP 503"), "ok", ConnectionError("kein Netz")]

    def abruf(url):
        a = antworten.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(fenster.lookup, "fetch_text", abruf)
    monkeypatch.setattr(fenster.time, "sleep", lambda s: None)
    assert fenster.fetch_text("x") == "ok"
    with pytest.raises(ConnectionError):
        fenster.fetch_text("x")
    assert not antworten


GHS = {"Record": {"Reference": [{"ReferenceNumber": 1, "SourceName": "Regulation (EC) No 1272/2008 of the European Parliament"},
                                {"ReferenceNumber": 2, "SourceName": "European Chemicals Agency (ECHA)"},
                                {"ReferenceNumber": 3, "SourceName": "NITE-CMC"}],
                  "Section": [{"Information": [
                      {"ReferenceNumber": n, "Name": name, "Value": {"StringWithMarkup": [{"String": t} for t in texte]}}
                      for n, name, texte in [
                          (1, "Signal", ["Danger"]), (1, "GHS Hazard Statements", ["H225: Highly Flammable [Danger]"]),
                          (2, "GHS Hazard Statements", ["H225 (> 99.9%): x", "H319 (37.7%): y", "H301 (3%): selten"]),
                          (2, "Precautionary Statement Codes", ["P210, P303+P361+P353, and P501 (click)"]),
                          (3, "GHS Hazard Statements", ["H350: May cause cancer"])]]}]}}


def test_wecker_dc_und_skalieren(w, monkeypatch):
    w.neue_reaktion()
    p = w.protokoll
    p.wecker.setText("bald")
    p.start()
    assert not w.e.schritte and w.hinweis.isVisible()
    p.wecker.setText("30 min")
    p.start()
    s = w.e.schritte[0]
    w._klingle()
    assert s.soll == 1800 and not w._gemeldet
    s.start = "2020-01-01T10:00:00+01:00"
    w.neue_reaktion()  # klingelt auch, wenn eine andere Reaktion offen ist
    w._klingle()
    w._klingle()
    boxen = [b for b in w.findChildren(QtWidgets.QMessageBox) if b.windowTitle() == "Zeit abgelaufen"]
    assert len(boxen) == 1 and not boxen[0].isModal()
    boxen[0].close()

    w.dc.neu()
    w.dc.tabelle.item(0, 1).setText("Hexan/EtOAc 4:1")
    w.dc.neu()
    assert [d.laufmittel for d in w.e.dc] == ["Hexan/EtOAc 4:1"] * 2

    w.tabelle.setze_ein(Stoff(name="A", formula="CH4O", given="g", value=1.5), kern.EDUKT)
    w.tabelle.setze_ein(Stoff(name="B", formula="CH4O", given="eq", value=2), kern.REAGENZ)
    monkeypatch.setattr(QtWidgets.QInputDialog, "getDouble", lambda *a: (2.0, True))
    w.tabelle.skaliere()
    assert [r.value for r in w.e.rows] == [3.0, 2]


def test_foto_und_fruehere_staende(w, monkeypatch):
    from PySide6 import QtGui

    w.neue_reaktion()
    w.text.setPlainText("alt")
    w.speichere()
    ordner = w.journal.ordner / "Experimente/LJ-001"
    assert len(list((ordner / "Verlauf").iterdir())) == 1  # leerer Anfang; der nächste Stand folgt erst nach 30 min
    w.text.setPlainText("neu")
    w.speichere()
    assert len(w.journal.staende(w.e)) == 1
    bild = QtGui.QImage(3000, 2000, QtGui.QImage.Format.Format_RGB32)
    bild.fill(QtGui.QColor("orange"))
    QtWidgets.QApplication.clipboard().setImage(bild)
    w.text.paste()
    assert w.analytik.bilder.count() == 1 and w.text.toPlainText() == "neu"
    (ordner / "Verlauf/20200101-100000.json").write_text(
        json.dumps({"id": "x", "name": "Früher", "text": "ganz alt"}), encoding="utf-8")

    def aeltesten(d):
        d.liste.setCurrentRow(d.liste.count() - 1)
        assert "ganz alt" in d.vorschau.toPlainText()
        return True

    monkeypatch.setattr(fenster.StandDialog, "exec", aeltesten)
    w.zeige_staende()
    assert (w.e.id, w.titel.text(), w.text.toPlainText()) == ("LJ-001", "Früher", "ganz alt")
    assert any("neu" in p.read_text(encoding="utf-8") for p in w.journal.staende(w.e))  # nichts ging verloren
    ziel = w.journal.ordner.parent / "b.docx"
    bericht.schreibe(bericht.bloecke(w.e, w.journal.dateien(w.e)), ziel)
    import zipfile
    assert sum(n.startswith("word/media/") for n in zipfile.ZipFile(ziel).namelist()) == 1


def test_update(w, monkeypatch, tmp_path):
    import hashlib
    import io

    from laborjournal import update

    inhalt = b"installer"
    release = {"tag_name": "v99.10.0", "assets": [{
        "name": update.DATEI, "digest": "sha256:" + hashlib.sha256(inhalt).hexdigest(),
        "browser_download_url": update.HERKUNFT + "v99.10.0/" + update.DATEI}]}
    antwort = lambda url: json.dumps(release)  # noqa: E731
    assert update.suche(antwort, "99.10.0") is None and update.suche(antwort, "99.9.1").version == "99.10.0"
    release["assets"][0]["browser_download_url"] = "https://example.org/x.exe"
    with pytest.raises(ConnectionError):
        update.suche(antwort, "1.0")
    release["assets"][0]["browser_download_url"] = update.HERKUNFT + "x"
    monkeypatch.setattr(update.tempfile, "gettempdir", lambda: str(tmp_path))
    u = update.suche(antwort, "1.0")
    with pytest.raises(ConnectionError):
        update.lade(u, lambda *a, **k: io.BytesIO(b"kaputt"))
    assert not list((tmp_path / "laborjournal-update").iterdir())
    assert update.lade(u, lambda *a, **k: io.BytesIO(inhalt)).read_bytes() == inhalt

    gestartet = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(update, "lade", lambda u: tmp_path / "setup.exe")
    monkeypatch.setattr(fenster.QtCore.QProcess, "startDetached", lambda *a: gestartet.append(a) or (True, 1))
    w.neue_reaktion()
    w.text.setPlainText("noch nicht gespeichert")
    w.fetch = antwort
    w.suche_update()
    warte(lambda: w._update)
    assert w.update_knopf.isVisible() and not gestartet  # erst auf Klick
    w.update_knopf.click()
    warte(lambda: gestartet)
    assert not w.isVisible() and "/SILENT" in gestartet[0][1]
    assert kern.Journal(w.journal.ordner).experimente["LJ-001"].text == "noch nicht gespeichert"


def test_periodensystem_lesbar(app, monkeypatch):
    """Alle 118 Symbole passen in ihre festen 32×32-Felder (sonst zeigt Qt „…“)."""
    from peakwerk import style
    from peakwerk.mol.editor import EditorDialog

    from PySide6 import QtGui

    # ohne Anzeige kennt Qt keine Schrift: die von Windows laden, sonst ist jeder Knopf leer
    if QtGui.QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf") < 0:
        pytest.skip("Schrift Segoe UI fehlt")
    alt, schrift = app.styleSheet(), app.font()
    app.setFont(QtGui.QFont("Segoe UI", 10))
    app.setStyleSheet(style.SHEET + fenster.STIL)
    gesehen = {}

    def pruefe(d):
        d.adjustSize()
        d.grab()
        for b in d.findChildren(QtWidgets.QToolButton):
            bild = b.grab().toImage()
            gesehen[b.text()] = bytes(bild.constBits())
        return 0

    try:
        editor = EditorDialog(None)
        monkeypatch.setattr(QtWidgets.QDialog, "exec", pruefe)
        next(c for c in editor.findChildren(QtWidgets.QWidget) if hasattr(c, "_periodic_table"))._periodic_table()
    finally:
        app.setStyleSheet(alt)
        app.setFont(schrift)
    # abgeschnittene Knöpfe zeigen alle dasselbe „…“, lesbare sehen jeder anders aus
    assert len(gesehen) == 118 and len(set(gesehen.values())) == 118, len(set(gesehen.values()))


def test_unmoegliche_zeichnung_geht_bei_ok_nicht_verloren(w, monkeypatch):
    """Sonst schließt sich der Editor ohne Meldung und man zeichnet neu."""
    meldungen, gezeichnet = [], []
    monkeypatch.setattr(fenster, "melde", lambda parent, text: meldungen.append(text))

    def zeichne(d):
        ok = d.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        m = d.editor.model
        ok.click()  # leer
        n = m.add_atom("N")
        for _ in range(4):
            m.add_bonded_atom(n)
        ok.click()  # vierbindiger Stickstoff ohne Ladung
        gezeichnet.append((d.result(), len(m.atoms)))
        m.change_charge(n, 1)
        ok.click()
        return d.result()

    monkeypatch.setattr("peakwerk.mol.editor.EditorDialog.exec", zeichne, raising=False)
    assert fenster.zeichne(w, "").formula == "C4H12N+"
    assert gezeichnet == [(0, 5)] and len(meldungen) == 2 and "Bindungen an N " in meldungen[1]


def test_deutscher_stoffname_ueber_wikidata(w):
    abrufe = []

    def netz(url):
        abrufe.append(url)
        if "wbsearchentities" in url:  # nur der genau passende Eintrag zählt
            return json.dumps({"search": [{"id": "Q1", "match": {"text": "Essigsäureethylester"}},
                                          {"id": "Q47512", "match": {"text": "essigsäure"}}]})
        if "wbgetentities" in url:
            assert url.endswith("ids=Q47512")
            wert = lambda n: {"rank": "normal", "mainsnak": {"datavalue": {"value": n}}}  # noqa: E731
            return json.dumps({"entities": {"Q47512": {"claims": {"P662": [wert("21980959"), wert("176")]}}}})
        if "/name/" in url:
            raise LookupError("nicht gefunden")
        if "synonyms" in url:
            return json.dumps({"InformationList": {"Information": [{"CID": 176, "Synonym": ["64-19-7"]}]}})
        assert "/cid/176/" in url
        return json.dumps({"PropertyTable": {"Properties": [{"CID": 176, "SMILES": "CC(=O)O", "Title": "Acetic Acid"}]}})

    d = fenster.NeuDialog(w, kern.EDUKT, [])
    d.fetch = netz
    treffer = d._frage("Essigsäure", "name", None)
    assert [(m.name, m.cid, m.cas, m.formula) for m in treffer] == [("Essigsäure", 176, "64-19-7", "C2H4O2")]
    assert kern.deutsch_cid("Essig", netz) is None


def test_spaete_antwort_nach_abbrechen(w, monkeypatch):
    d = fenster.NeuDialog(w, kern.EDUKT, [])
    geoeffnet = []
    monkeypatch.setattr(d, "_dialog", geoeffnet.append)
    d.reject()
    d._gefunden("x", "name", [])
    assert not geoeffnet


def test_dc_und_zeitschritte_nur_auf_wunsch(w, monkeypatch):
    w.neue_reaktion()
    assert w.dc_teil.isHidden() and w.zeit_teil.isHidden() and w._ziel_dc.isHidden()
    w.plus_zeit.click()
    assert not w.zeit_teil.isHidden() and w.plus_zeit.isHidden() and not w.e.schritte
    w.plus_dc.click()
    assert not w.dc_teil.isHidden() and len(w.e.dc) == 1
    w.protokoll.start()
    mit = w.e
    w.neue_reaktion()  # neue Reaktion: wieder schlank
    assert w.dc_teil.isHidden() and w.zeit_teil.isHidden()
    waehle(w, mit.id)  # mit Daten: immer sichtbar
    assert not w.dc_teil.isHidden() and not w.zeit_teil.isHidden() and not w._ziel_zeit.isHidden()
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)
    w.dc._entferne(w.e.dc[0])
    assert w.dc_teil.isHidden() and not w.plus_dc.isHidden()


def test_datei_auf_durchfuehrung_wird_angehaengt(w):
    w.neue_reaktion()
    daten = QtCore.QMimeData()
    daten.setUrls([QtCore.QUrl.fromLocalFile(str(DATEN / "ir/aceton.jdx"))])
    w.text.insertFromMimeData(daten)
    assert [p.name for p in w.journal.dateien(w.e)] == ["aceton.jdx"] and w.text.toPlainText() == ""


def test_riesiger_wecker_und_kaputte_dateien(w, tmp_path):
    with pytest.raises(ValueError):
        kern.lies_dauer("9999999999 d")
    alt = kern.Schritt("x", start="2020-01-01T10:00:00+01:00", soll=10**15)  # schon so gespeichert: kein Absturz
    assert not alt.abgelaufen()
    w.neue_reaktion()
    for name in ("kaputt.pdf", "kaputt.png"):
        (tmp_path / name).write_bytes(b"nix")
        w.haenge_an([tmp_path / name])
        w.oeffne_datei(w.journal.daten(w.e) / name)
        assert "nicht anzeigen" in w.messung.fehler.text()
        w._zur_reaktion()


def test_loeschen_mit_offener_pdf(w, tmp_path, monkeypatch):
    from PySide6 import QtGui

    pdf = tmp_path / "a.pdf"
    schreiber = QtGui.QPdfWriter(str(pdf))
    maler = QtGui.QPainter(schreiber)
    maler.drawLine(0, 0, 100, 100)
    maler.end()
    del schreiber
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)
    w.neue_reaktion()
    w.haenge_an([pdf])
    w.oeffne_datei(w.journal.dateien(w.e)[0])
    w.loesche()
    assert w.e is None and not (w.journal.ordner / "Experimente/LJ-001").exists()
    assert (w.journal.ordner / "Papierkorb/LJ-001/Daten/a.pdf").exists()


def test_gesperrte_datei_laesst_alles_am_platz(w, tmp_path, monkeypatch):
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.StandardButton.Yes)
    (tmp_path / "a.txt").write_text("x")
    w.neue_reaktion()
    w.haenge_an([tmp_path / "a.txt"])
    with open(w.journal.dateien(w.e)[0]):  # wie ein anderes Programm
        w.loesche()
    assert w.e is not None and w.journal.dateien(w.e) and not w.hinweis.isHidden()
    assert not (w.journal.ordner / "Papierkorb/LJ-001").exists()


def test_unlesbares_datum_sperrt_nicht_das_journal(w, tmp_path):
    ordner = tmp_path / "alt/Experimente/LJ-001"
    ordner.mkdir(parents=True)
    (ordner / "reaktion.json").write_text('{"id": "LJ-001", "angelegt": ""}', encoding="utf-8")
    assert w.oeffne_journal(tmp_path / "alt") and "LJ-001" in w.hinweis.text()
    w.neue_reaktion()
    assert w.e.id == "LJ-002"


def test_schloss_setzt_die_eins(w):
    w.neue_reaktion()
    w.tabelle.setze_ein(Stoff(name="A", formula="CH4", given="g", value=1.0), kern.EDUKT)
    w.tabelle.setze_ein(Stoff(name="B", formula="CH4", given="g", value=2.0), kern.REAGENZ)
    a, b = w.e.rows
    w.tabelle.setze_schloss(b)
    assert (a.ref, b.ref) == (False, True) and (a.value, b.value) == (1.0, 2.0)
    w.tabelle.setze_schloss(b)  # das geschlossene Schloss bleibt
    assert b.ref


def test_loesungsmittel_ohne_edukte(w):
    w.neue_reaktion()
    for s, rolle in ((Stoff(name="Edukt A", smiles="CC(N)c1ccccc1"), kern.EDUKT),
                     (Stoff(name="Tetrahydrofuran", smiles="C1CCOC1", formula="C4H8O"), kern.LOESUNGSMITTEL)):
        w.tabelle.setze_ein(s, rolle)
        w._merke_stoff(s)
    d = fenster.NeuDialog(w, kern.LOESUNGSMITTEL, w.journal.loesungsmittel())
    namen = [s.name for s in d.bekannte]
    assert namen[0] == "Tetrahydrofuran" and "DMSO" in namen and not {"THF", "Edukt A"} & set(namen)
    d.eingabe.setText("dcm")
    assert [s.name for i, s in enumerate(d.bekannte) if not d.liste.item(i).isHidden()] == ["Dichlormethan"]
    d.suche()  # ohne Netz
    assert d.stoff.name == "Dichlormethan" and d.stoff.density == 1.326


def test_name_statt_summenformel(w):
    w.neue_reaktion()
    w.fetch = lambda url: json.dumps({"PropertyTable": {"Properties": [
        {"CID": 702, "SMILES": "CCO", "Title": "Ethanol"}]}}) if "inchikey" in url else offline(url)
    s = Stoff(smiles="CCO", formula="C2H6O")
    w.tabelle.setze_ein(s, kern.EDUKT)
    w._merke_stoff(s)
    warte(lambda: w.tabelle.topLevelItem(0).child(0).text(0) == "Ethanol")
    assert w.journal.molekuele[0].name == "Ethanol"
    warte(lambda: w.gespeichert.text() == "Gespeichert")
    assert kern.Journal(w.journal.ordner).experimente["LJ-001"].rows[0].name == "Ethanol"


def test_name_unbekannt_bleibt_ruhig(w, monkeypatch):
    monkeypatch.setattr(kern, "bilde_name", lambda s: "")
    anfragen = []

    def unbekannt(url):
        anfragen.append(url)
        raise LookupError

    w.neue_reaktion()
    w.fetch = unbekannt
    s = Stoff(smiles="CCO", formula="C2H6O")
    w.tabelle.setze_ein(s, kern.EDUKT)
    w._merke_stoff(s)
    zusatz = lambda: w.tabelle.topLevelItem(0).child(0).data(0, fenster.ZUSATZ)  # noqa: E731
    assert "wird gesucht" in zusatz()
    warte(lambda: "kein Name gefunden" in zusatz())  # sonst sähe es aus, als hätte das Programm es vergessen
    w._zeige()
    QtWidgets.QApplication.processEvents()
    assert len(anfragen) == 2 and "cactus" in anfragen[1] and "selbst eintragen" in zusatz()


def test_gebildeter_name_ist_gekennzeichnet_bis_man_ihn_aendert(w, monkeypatch):
    monkeypatch.setattr(kern, "bilde_name", lambda s: "1-phenylbutane-1,3-dithiol")

    def unbekannt(url):
        raise LookupError

    w.neue_reaktion()
    w.fetch = unbekannt
    s = Stoff(smiles="CC(S)CC(S)c1ccccc1", formula="C10H14S2")
    w.tabelle.setze_ein(s, kern.EDUKT)
    w._merke_stoff(s)
    zusatz = lambda: w.tabelle.topLevelItem(0).child(0).data(0, fenster.ZUSATZ)  # noqa: E731
    warte(lambda: s.name == "1-phenylbutane-1,3-dithiol")
    assert "automatisch aus der Struktur" in zusatz()
    assert w.speichere() and "automatisch" in zusatz()
    assert kern.Journal(w.journal.ordner).experimente[w.e.id].rows[0].name_auto == s.name
    s.name = "Dithiol A"
    w.tabelle.zeige()
    assert "automatisch" not in zusatz()


def test_name_pubchem_ueberlastet_wird_gesagt_und_wiederholt(w):
    def ueberlastet(url):
        raise ConnectionError("HTTP 503")

    w.neue_reaktion()
    w.fetch = ueberlastet
    s = Stoff(smiles="CCO", formula="C2H6O")
    w.tabelle.setze_ein(s, kern.EDUKT)
    w._merke_stoff(s)
    warte(lambda: "antwortet gerade nicht" in w.tabelle.topLevelItem(0).child(0).data(0, fenster.ZUSATZ))
    w.fetch = lambda url: json.dumps({"PropertyTable": {"Properties": [{"CID": 702, "Title": "Ethanol", "SMILES": "CCO"}]}})
    w._suche_namen()  # ruft sonst die Uhr nach einer Minute auf
    warte(lambda: s.name == "Ethanol")


def test_leere_bedingungen_kommen_grau_aus_den_zeitschritten(w):
    w.neue_reaktion()
    w.tabelle.setze_ein(Stoff(name="Ethanol", smiles="CCO", formula="C2H6O"), kern.EDUKT)
    w.protokoll.temperatur.setText("-78")
    w.protokoll.start()
    assert w.temperatur.placeholderText() == "−78 °C" and w.temperatur.text() == w.e.temperatur == ""
    assert "−78 °C" in w.e.schema()
    w.temperatur.setText("RT")
    assert w.e.bedingungen()[0] == "RT"


def test_nmr_mit_produkt_und_nur_noetigen_reitern(w):
    w.neue_reaktion()
    w.tabelle.setze_ein(Stoff(name="Ibuprofen", smiles="CC(C)Cc1ccc(cc1)C(C)C(=O)O", formula="C13H18O2"), kern.PRODUKT)
    w.haenge_an([DATEN / "ibuprofen_1h", DATEN / "ir/aceton.jdx"])
    ir, nmr = w.journal.dateien(w.e)
    w.oeffne_datei(nmr)
    v = w.messung.inhalt.views
    assert v[0].smiles.text() == "CC(C)Cc1ccc(cc1)C(C)C(=O)O"
    assert [i for i, x in enumerate(v) if hasattr(x, "stand")] == list(range(1, 17))  # nur NMR ist aufgebaut
    v[0].smiles.setText("CCO")
    w._zur_reaktion()

    # Angaben zu einem nicht aufgebauten Reiter überstehen Öffnen, Ändern und Speichern
    datei = w.journal.daten(w.e).parent / "Auswertung" / kern.NMR_AUSWERTUNG
    d = json.loads(datei.read_text(encoding="utf-8"))
    d["ms"] = {"formula": "C2H6O"}
    datei.write_text(json.dumps(d), encoding="utf-8")
    w.oeffne_datei(nmr)
    v = w.messung.inhalt.views
    assert v[0].smiles.text() == "CCO" and not w.messung.fehler.isVisible()  # eigene Eingabe bleibt
    v[0].smiles.setText("CO")
    w._zur_reaktion()
    d = json.loads(datei.read_text(encoding="utf-8"))
    assert d["ms"] == {"formula": "C2H6O"} and d["smiles"] == "CO"

    w.oeffne_datei(ir)
    v = w.messung.inhalt.views
    assert v[1].path.name == "aceton.jdx" and not hasattr(v[1], "stand") and hasattr(v[2], "stand")


def test_nmr_mit_metallkomplex(w):
    w.neue_reaktion()
    w.tabelle.setze_ein(Stoff(name="Komplex", smiles="Cc1ccc(cc1)[Pt](Cl)(Cl)C"), kern.PRODUKT)
    w.haenge_an([DATEN / "ibuprofen_1h"])
    w.oeffne_datei(w.journal.dateien(w.e)[0])
    v = w.messung.inhalt.views[0]
    texte = " ".join(x.text() for x in v.findChildren(QtWidgets.QLabel))
    assert v.smiles.text().count("Pt") == 1 and "C8H10Cl2Pt" in texte and "nicht unterstützt" not in texte


def test_doppelklick_trifft_nichts_auf_der_neuen_seite(w):
    from PySide6 import QtTest

    w.neue_reaktion()
    w.haenge_an([DATEN / "ibuprofen_1h"])
    w.oeffne_datei(w.journal.dateien(w.e)[0])
    knopf = next(b for b in w.messung.inhalt.views[0].findChildren(QtWidgets.QPushButton) if b.text().startswith("Probe zuordnen"))
    klicks = []
    knopf.clicked.disconnect()
    knopf.clicked.connect(lambda: klicks.append(1))
    ort = knopf.mapTo(w, knopf.rect().center())  # ans Fenster klicken wie eine echte Maus
    klick = lambda: QtTest.QTest.mouseClick(w.windowHandle(), QtCore.Qt.MouseButton.LeftButton, pos=ort)  # noqa: E731
    klick()
    assert not klicks
    warte(lambda: klick() or klicks)  # die Sperre endet, nachdem die Seite gezeichnet ist


def test_mehrere_ordner_auf_einmal(w, tmp_path, monkeypatch):
    for n in ("10", "11", "12"):
        (tmp_path / "DA14" / n).mkdir(parents=True)
    fenster.einstellungen().setValue("messordner", str(tmp_path / "DA14"))
    w.neue_reaktion()

    def waehle_zwei(d):
        d.show()
        liste = d.findChild(QtWidgets.QListView, "listView")
        modell = liste.model()
        zeilen = lambda: {modell.index(i, 0, liste.rootIndex()).data(): modell.index(i, 0, liste.rootIndex())  # noqa: E731
                          for i in range(modell.rowCount(liste.rootIndex()))}
        warte(lambda: {"10", "11", "12"} <= set(zeilen()))
        for n in ("10", "12"):
            liste.selectionModel().select(zeilen()[n], QtCore.QItemSelectionModel.SelectionFlag.Select
                                          | QtCore.QItemSelectionModel.SelectionFlag.Rows)
        d.accept()
        return d.result()

    monkeypatch.setattr(QtWidgets.QFileDialog, "exec", waehle_zwei)
    w.analytik._ordner()
    assert [p.name for p in w.journal.dateien(w.e)] == ["DA14_10", "DA14_12"]
    assert Path(fenster.einstellungen().value("messordner")) == tmp_path / "DA14"


def test_projekt_anklicken_schliesst_die_reaktion(w):
    a, b = kern.Projekt("A"), kern.Projekt("B")
    w.journal.projekte += [a, b]
    w.neue_reaktion(a.id)
    w.neue_reaktion(b.id)
    w.titel.setText("Zweite")
    knoten = lambda name: w.liste.findItems(name, QtCore.Qt.MatchFlag.MatchExactly)[0]  # noqa: E731
    zeilen = lambda: [w.uebersicht.item(i).text().split("\n")[1] for i in range(w.uebersicht.count())]  # noqa: E731

    w.liste.setCurrentItem(knoten("A"))
    assert w.e is None and w.status.isHidden() and w.titel.isHidden() and w.kopftitel.text() == "A"
    warte(lambda: zeilen() == ["LJ-001 · Geplant"] and w.liste.currentItem() is knoten("A"))
    w.status.setCurrentText("Fehlgeschlagen")
    assert {e.status for e in w.journal.experimente.values()} == {"Geplant"}
    assert w.journal.experimente["LJ-002"].name == "Zweite"  # Eingaben sind gespeichert

    from PySide6 import QtTest

    w.zeige_letzte()
    u = w.uebersicht
    zeile = next(u.item(i) for i in range(2) if "LJ-002" in u.item(i).text())
    QtTest.QTest.mouseClick(u.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=u.visualItemRect(zeile).center())
    assert w.e.id == "LJ-002" and not w.status.isHidden() and w.titel.text() == "Zweite"
    w.liste.collapseItem(knoten("B"))  # Zuklappen lässt die Reaktion offen
    QtWidgets.QApplication.processEvents()
    assert w.e.id == "LJ-002"


def test_zuletzt_bearbeitet_beim_start(w, tmp_path):
    import os

    p = kern.Projekt("A")
    w.journal.projekte.append(p)
    w.journal.speichere_projekte()
    for i in range(17):
        e = w.journal.neu(f"R{i}", p.id)
        os.utime(w.journal.daten(e).parent / "reaktion.json", (1e9 + (i == 3) * 1e6 + i,) * 2)
    w.close()
    w._sperre.unlock()
    neu = fenster.Hauptfenster(tmp_path / "journal")
    neu.show()
    try:
        u = neu.uebersicht
        assert neu.e is None and u.isVisible() and u.count() == 15
        assert [u.item(i).text().split("\n")[0] for i in range(3)] == ["R3", "R16", "R15"]
        neu.suche.setText("R16")
        assert u.count() == 1  # die Übersicht folgt der Suche
        u.itemClicked.emit(u.item(0))
        assert neu.e.name == "R16" and neu.liste.currentItem() is neu._eintrag(neu.e)
        neu.zeige_letzte()
        assert neu.e is None and u.isVisible()
        QtWidgets.QApplication.processEvents()
        assert neu.e is None and neu.liste.currentItem() is None
    finally:
        neu.close()
