"""Messungen übereinanderlegen: Namen in der Legende, andere Reaktion, gemischte Arten, zurück, Dateien unverändert."""

import hashlib
import shutil

import pytest
from PySide6 import QtCore, QtWidgets
from test_fenster import DATEN, w  # noqa: F401 – Fixture
from test_messarten import TABELLEN, tabelle

from laborjournal import fenster, ueberlagern


def stand(w):  # noqa: F811
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in w.journal.ordner.rglob("*")
            if p.is_file() and p.parent.name in ("Daten", "Auswertung")}


def reaktion(w, *quellen):  # noqa: F811
    w.neue_reaktion()
    w.haenge_an(list(quellen))
    return w.e


def kreuze(d, *texte):
    for i in range(d.liste.count()):
        it = d.liste.item(i)
        if any(x in it.text() for x in texte):
            it.setCheckState(QtCore.Qt.CheckState.Checked)


def auswahl(w):  # noqa: F811
    return ueberlagern.Auswahl(w, w.journal, w.e, fenster._messbar)


@pytest.mark.parametrize("ansicht,kurz", [("IrView", "ir"), ("ChromView", "chrom")])
def test_zwei_messungen_auch_aus_anderer_reaktion(w, tmp_path, monkeypatch, ansicht, kurz):  # noqa: F811
    for name in ("edukt.csv", "produkt.csv", "frueher.csv"):
        tabelle(tmp_path / name, *TABELLEN[ansicht])
    alt = reaktion(w, tmp_path / "frueher.csv")
    e = reaktion(w, tmp_path / "edukt.csv", tmp_path / "produkt.csv")
    e.analysen["edukt.csv"] = "Edukt vor der Säule"
    assert not w.analytik.vergleich_knopf.isHidden()
    vorher = stand(w)

    d = auswahl(w)
    assert d.liste.count() == 2 and not d.ok.isEnabled()  # andere Reaktionen erst beim Suchen
    d.suche.setText(alt.id)
    kreuze(d, "frueher")
    d.suche.clear()
    frueher = next(d.liste.item(i) for i in range(d.liste.count()) if "frueher" in d.liste.item(i).text())
    assert not frueher.isHidden()  # Angekreuztes bleibt sichtbar
    kreuze(d, "Edukt vor", "produkt")
    assert d.ok.isEnabled()
    d.accept()
    assert d.kurz == kurz

    seite = w._messseite()
    ueberlagern.zeige(seite, d)
    w.seiten.setCurrentWidget(seite)
    v = seite.inhalt.ansicht
    assert sorted(s["name"] for s in v.samples) == sorted(["Edukt vor der Säule", "produkt.csv", f"{alt.id} · frueher.csv"])
    assert len(v.curves) == 3
    assert seite.inhalt.versetzt.isChecked() == (kurz == "ir")
    seite.inhalt.versetzt.setChecked(not seite.inhalt.versetzt.isChecked())
    assert (v.offset.value() > 0) == seite.inhalt.versetzt.isChecked()
    w.zurueck()
    assert w.seiten.currentIndex() == 1 and seite.inhalt is None and w.e is e
    assert stand(w) == vorher


def test_gemischte_arten_und_nmr_melden_statt_fehler(w, tmp_path, monkeypatch):  # noqa: F811
    meldungen = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a: meldungen.append(a[2]))
    shutil.copytree(DATEN / "ibuprofen_1h", tmp_path / "nmr1h")
    reaktion(w, tabelle(tmp_path / "a.csv", *TABELLEN["IrView"]), tabelle(tmp_path / "b.csv", *TABELLEN["ChromView"]),
             tmp_path / "nmr1h")
    d = auswahl(w)
    kreuze(d, "a.csv", "b.csv")
    d.accept()
    assert "IR" in meldungen[-1] and "HPLC" in meldungen[-1] and not d.proben
    kreuze(d, "nmr1h")
    d.accept()
    assert "NMR" in meldungen[-1] and not d.proben


def test_knopf_nur_mit_messung(w, tmp_path):  # noqa: F811
    (tmp_path / "notiz.pdf").write_bytes(b"%PDF-1.4")
    reaktion(w, tmp_path / "notiz.pdf")
    assert w.analytik.vergleich_knopf.isHidden()
