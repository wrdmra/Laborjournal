"""Voreinstellungen von Peakwerk stehen erst nach Bestätigung im Text; nur Angesehenes kommt in den Bericht."""

import json

import numpy as np
import pytest
from peakwerk import ui
from test_fenster import w  # noqa: F401 – Fixture
from test_messarten import TABELLEN, berg, nm, oeffne, tabelle

from laborjournal import auswertung, bedingungen, bericht


def zeilen(w):  # noqa: F811
    hinweise = []
    return auswertung.zeilen(w.journal.dateien(w.e), hinweise), hinweise


def seite(w):  # noqa: F811
    return w.messung.inhalt.tabs.currentWidget()


def test_uv_erst_nach_bestaetigung_mit_loesungsmittel(w, tmp_path):  # noqa: F811
    datei = oeffne(w, tabelle(tmp_path / "uv.csv", *TABELLEN["UvView"]))
    assert "MeCN" not in seite(w).line_edit.text() and w.messung.bedingungen.isVisibleTo(w.messung)
    assert list(w.messung.bedingungen.felder) == ["solvent"]
    w._zur_reaktion()  # nur angesehen
    [zeile], hinweise = zeilen(w)
    assert zeile.startswith("UV/Vis: λmax") and not hinweise

    w.oeffne_datei(datei)
    w.messung.bedingungen.uebernehmen()  # MeCN so bestätigt
    assert not w.messung.bedingungen.isVisibleTo(w.messung) and "(MeCN)" in seite(w).line_edit.text()
    w._zur_reaktion()
    assert zeilen(w)[0][0].startswith("UV/Vis (MeCN)")
    w.oeffne_datei(datei)
    assert not w.messung.bedingungen.isVisibleTo(w.messung) and "(MeCN)" in seite(w).line_edit.text()


def test_seitenleiste_bestaetigt_auch(w, tmp_path):  # noqa: F811
    oeffne(w, tabelle(tmp_path / "uv.csv", *TABELLEN["UvView"]))
    seite(w).solvent.setCurrentText("THF")
    w._zur_reaktion()
    assert zeilen(w)[0][0].startswith("UV/Vis (THF)")


def test_heizrate_und_atmosphaere(w, tmp_path):  # noqa: F811
    oeffne(w, tabelle(tmp_path / "tga.csv", *TABELLEN["ThermalView"]))
    w._zur_reaktion()
    [zeile], _ = zeilen(w)
    assert zeile.startswith("TGA: ") and "N2" not in zeile and "K/min" not in zeile


def test_frequenz_haelt_die_zeile_zurueck(w, tmp_path):  # noqa: F811
    datei = oeffne(w, tabelle(tmp_path / "epr.csv", *TABELLEN["EprView"]))
    assert "g = " not in seite(w).line_edit.text()
    w._zur_reaktion()
    z, hinweise = zeilen(w)
    assert z == [] and "Mikrowellenfrequenz" in hinweise[0]
    w.oeffne_datei(datei)
    w.messung.bedingungen.felder["nu"].setText("9,62")
    w.messung.bedingungen.uebernehmen()
    w._zur_reaktion()
    assert "9.62 GHz" in zeilen(w)[0][0]


def test_bedingung_aus_der_datei_zaehlt(w, tmp_path):  # noqa: F811
    x = np.arange(100, 3200, 2.0)
    oeffne(w, tabelle(tmp_path / "r.csv", "Laser: 785 nm\nRaman shift (cm-1),Intensity", x, 5000 * berg(x, 1000, 5)))
    assert not w.messung.bedingungen.isVisibleTo(w.messung) and "λexc = 785 nm" in seite(w).line_edit.text()
    oeffne(w, tabelle(tmp_path / "c.csv", "Potential (V vs Fc),Current (A)", *TABELLEN["CvView"][1:]))
    assert "vs Fc/Fc⁺" in seite(w).line_edit.text() and "mV s" not in seite(w).line_edit.text()


def test_alte_auswertung_mit_voreinstellung_wird_nicht_uebernommen(w, tmp_path):  # noqa: F811
    datei = oeffne(w, tabelle(tmp_path / "uv.csv", "Wavelength (nm),Absorbance", nm, berg(nm, 320, 20)))
    w._zur_reaktion()
    ablage = datei.parents[1] / "Auswertung/uv.csv.aprog"
    d = json.loads(ablage.read_text(encoding="utf-8"))
    del d[auswertung.BESTAETIGT]  # wie aus 0.14
    d[auswertung.SCHLUESSEL] = ["UV/Vis (MeCN): λmax = 320 nm."]
    ablage.write_text(json.dumps(d), encoding="utf-8")
    z, hinweise = zeilen(w)
    assert z == [] and "einmal öffnen" in hinweise[0]
    d["uv"]["solvent"] = "THF"  # selbst gewählt: die alte Zeile gilt
    ablage.write_text(json.dumps(d), encoding="utf-8")
    assert zeilen(w)[0] == d[auswertung.SCHLUESSEL]
    d["uv"]["solvent"] = "MeCN"
    ablage.write_text(json.dumps(d), encoding="utf-8")
    w.oeffne_datei(datei)
    w._zur_reaktion()
    assert zeilen(w)[0][0].startswith("UV/Vis: ")


def test_berichtsbilder_aendern_keine_datei(w, tmp_path):  # noqa: F811
    w.neue_reaktion()
    w.haenge_an([tabelle(tmp_path / "uv.csv", *TABELLEN["UvView"])])
    wurzel = w.journal.daten(w.e).parent
    vorher = {p: p.read_bytes() for p in wurzel.rglob("*") if p.is_file()}
    assert auswertung.spektrenbilder(w.journal.dateien(w.e), {}, tmp_path, [], bericht.BILDER)
    assert {p: p.read_bytes() for p in wurzel.rglob("*") if p.is_file()} == vorher


def test_ms_ion_und_pdf(w, tmp_path, monkeypatch):  # noqa: F811
    x = np.arange(100, 400, 0.01)
    oeffne(w, tabelle(tmp_path / "ms.csv", "m/z,Intensity", x, 1000 * berg(x, 229.12, 0.02)))
    v = seite(w)
    v.formula.setText("C13H18O2")
    v.calculate()
    assert "adduct" in [f.name for f in bedingungen.offen(v)] and "Ion" in v.line() and "calcd" not in v.line()
    w.messung.takt.timeout.emit()
    w.messung.bedingungen.uebernehmen()
    assert v.line().startswith("HRMS (ESI): m/z [M+Na]+")

    oeffne(w, tabelle(tmp_path / "uv.csv", *TABELLEN["UvView"]))
    seiten = []
    monkeypatch.setattr(ui, "write_pdf", lambda p, plot, body, titel: seiten.append(body))
    seite(w).write_pdf(tmp_path / "u.pdf")
    assert seiten[0].startswith("<p><b>Nicht bestätigte Voreinstellungen: Lösungsmittel MeCN</b></p>")


@pytest.mark.parametrize("teil, erwartet", [("25 °C", "DLS (173°, 633 nm): x"), ("173°", "DLS (25 °C, 633 nm): x"),
                                            ("633 nm", "DLS (25 °C, 173°): x")])
def test_angabe_aus_der_klammer(teil, erwartet):
    assert bedingungen._ohne("DLS (25 °C, 173°, 633 nm): x", teil, False) == erwartet
