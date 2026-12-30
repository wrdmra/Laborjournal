"""Eingaben, die falsch verstanden wurden."""

import pytest
from PySide6 import QtCore, QtGui, QtWidgets
from test_fenster import offline, w  # noqa: F401

from laborjournal import bericht, fenster, kern
from laborjournal.kern import Stoff


def suche(text, monkeypatch):
    """Was der Stoffdialog zu dieser Eingabe zeigt; ``None``: es wird im Netz gesucht."""
    d = fenster.NeuDialog(None, kern.REAGENZ, [])
    gezeigt = []
    monkeypatch.setattr(d, "_dialog", gezeigt.append)
    monkeypatch.setattr(fenster.ui, "background", lambda *a: None)
    d.eingabe.setText(text)
    d.suche()
    return gezeigt[0] if gezeigt else None


@pytest.mark.parametrize("text, masse", [
    ("NBS", 177.98), ("NCS", 133.53), ("NIS", 224.98), ("PCC", 215.56), ("BOC", 218.25), ("CDI", 162.15), ("DCC", 206.33),
    ("DIC", 126.20), ("DBU", 152.24), ("BPO", 242.23), ("CSI", 141.53), ("BOP", 442.29), ("COD", 108.18), ("HFIP", 168.04)])
def test_abkuerzungen_sind_keine_smiles_oder_formeln(app, monkeypatch, text, masse):
    s = suche(text, monkeypatch)
    assert s.name == text and fenster.ansatz.formula_mass(s.formula) == pytest.approx(masse, abs=0.02)


def test_smiles_und_formeln_gehen_weiter(app, monkeypatch):
    assert suche("CCO", monkeypatch).formula == "C2H6O"
    for formel in ("NaH", "K2CO3", "KOH", "HCN", "KSCN"):
        assert suche(formel, monkeypatch).formula == formel
    assert suche("DIBO", monkeypatch) is None  # unbekannte Abkürzung: Suche statt Formel aus D, I, B, O


def test_filter_findet_fehlende_nummer_nicht(app):
    d = fenster.NeuDialog(None, kern.REAGENZ, [Stoff(name="Wasser", formula="H2O"), Stoff(name="Ethanol", cid=702)])
    for text, versteckt in (("on", [True, True]), ("none", [True, True]), ("702", [True, False])):
        d.eingabe.setText(text)
        assert [d.liste.item(i).isHidden() for i in range(2)] == versteckt


def test_koeffizient_null_wird_abgelehnt(app):
    d = fenster.StoffDialog(None, Stoff(name="x"), True)
    d.nu.setText("0")
    d._fertig()
    assert not d.result() and "Koeffizient" in d.fehler.text()
    d.nu.setText("")
    d._fertig()
    assert d.result() and d.stoff.nu == 1


def test_namen_werden_nicht_als_formatierung_gelesen(w, monkeypatch):  # noqa: F811
    klar = QtCore.Qt.TextFormat.PlainText
    assert all(x.textFormat() == klar for x in (w.info, w.hinweis, w.kopftitel, w.warnung))
    w.neue_reaktion()
    w.titel.setText("<i>Test</i>")
    gefragt = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a: gefragt.append(a[2]))
    w.loesche()
    doc = QtGui.QTextDocument()
    doc.setHtml(gefragt[0])
    assert "<i>Test</i>" in doc.toPlainText()
    assert fenster.klartext("a & b") == "a & b"


def test_markdown_behaelt_gleichnamige_fotos(app, tmp_path):
    (tmp_path / "a").mkdir()
    fotos = [tmp_path / n for n in ("foto.png", "foto.jpg", "a/Foto.png")]
    for i, p in enumerate(fotos):
        bild = QtGui.QImage(10 + i, 10, QtGui.QImage.Format.Format_RGB32)
        bild.fill(0)
        assert bild.save(str(p))
    bericht.schreibe_markdown([("bild", p, p.name) for p in fotos], tmp_path / "b.md")
    assert sorted(QtGui.QImage(str(p)).width() for p in tmp_path.glob("b-*.png")) == [10, 11, 12]
