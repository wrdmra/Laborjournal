"""Stoffdaten von PubChem, mit nachgestellten Antworten im Format von PUG REST und PUG View."""

import json

import pytest
from PySide6 import QtWidgets

from laborjournal import fenster, kern, stoffdaten
from laborjournal.kern import Stoff
from peakwerk.mol import view
from test_fenster import offline, w, warte  # noqa: F401

XYLOL = "Cc1ccccc1C"
DICHTE = ("0.8801 g/cu cm at 20 °C", "0.879 at 68 °F (USCG, 1999) - Less dense than water; will float",
          "Relative vapor density (air = 1): 3.66")


def abschnitt(titel, texte):
    return json.dumps({"Record": {"Reference": [{"ReferenceNumber": 1, "SourceName": "Hazardous Substances Data Bank (HSDB)"}],
                                  "Section": [{"TOCHeading": titel, "Information": [
                                      {"ReferenceNumber": 1, "Value": {"StringWithMarkup": [{"String": t}]}} for t in texte]}]}})


def pubchem(dichte=DICHTE, smp=("-25.2 °C",), sdp=("144.5 °C",), cas=("95-47-6",), anfragen=None):
    def fetch(url):
        if anfragen is not None:
            anfragen.append(url)
        if "synonyms" in url:
            return json.dumps({"InformationList": {"Information": [{"CID": 7237, "Synonym": ["o-Xylene", *cas]}]}})
        if "/property/" in url:
            return json.dumps({"PropertyTable": {"Properties": [{"CID": 7237, "SMILES": XYLOL, "Title": "o-Xylene"}]}})
        for titel, texte in (("Density", dichte), ("Melting+Point", smp), ("Boiling+Point", sdp)):
            if url.endswith(f"heading={titel}"):
                if not texte:
                    raise LookupError
                return abschnitt(titel.replace("+", " "), texte)
        raise LookupError
    return fetch


@pytest.fixture(autouse=True)
def speicher(tmp_path, monkeypatch):
    monkeypatch.setattr(view, "cache_dir", lambda: tmp_path / "pubchem")


@pytest.mark.parametrize("text, erwartet", [
    ("0.8801 g/cu cm at 20 °C", (0.8801, 20)), ("0.879 at 68 °F (USCG, 1999)", (0.879, 20)),
    ("0.8801 at 20 °C/4 °C", (0.8801, 20)), ("d 20/4 0.880", (0.88, 20)), ("Relative density (water = 1): 0.88", (0.88, None)),
    ("880 kg/m³ at 25 °C", (0.88, 25)), ("Relative vapor density (air = 1): 3.66", None), ("7.33 lb/gal at 68 °F", None)])
def test_dichte_lesen(text, erwartet):
    w = stoffdaten.lies_dichte(text)
    assert w == erwartet if erwartet is None else (w[0] == pytest.approx(erwartet[0])
                                                    and (w[1] == erwartet[1] or w[1] == pytest.approx(erwartet[1])))


def daten(**k):
    return stoffdaten.hole(Stoff(smiles=XYLOL), pubchem(**k))


def test_nur_fluessigkeiten_bekommen_von_selbst_eine_dichte():
    neu = stoffdaten.automatisch(Stoff(smiles=XYLOL), daten())
    assert neu["density"] == pytest.approx(0.879, abs=0.002) and neu["density_source"].startswith("PubChem: ")
    assert "20 °C" in neu["density_source"] and "HSDB" in neu["density_source"]
    assert (neu["cas"], neu["smp_lit"], neu["siedepunkt"]) == ("95-47-6", "-25,2 °C", "144,5 °C")
    assert "schmelzpunkt" not in neu
    for anders in (dict(smp=("80 °C",)), dict(sdp=("-12 °C",)), dict(smp=()), dict(sdp=()),
                   dict(dichte=("0.79 g/mL at 20 °C", "0.88 g/mL at 20 °C")), dict(dichte=("1.1 g/mL at 100 °C",))):
        assert "density" not in stoffdaten.automatisch(Stoff(smiles=XYLOL), daten(**anders)), anders
    ohne_t = stoffdaten.automatisch(Stoff(smiles=XYLOL), daten(dichte=("0.88 g/cu cm",)))
    assert "Temperatur nicht genannt" in ohne_t["density_source"]
    assert "density" not in stoffdaten.automatisch(Stoff(smiles=XYLOL, conc=2.0), daten())
    eigene = Stoff(smiles=XYLOL, density=0.9, cas="1-2-3", siedepunkt="x", smp_lit="y")
    assert stoffdaten.automatisch(eigene, daten()) == {}
    assert "cas" not in stoffdaten.automatisch(Stoff(smiles=XYLOL), daten(cas=("95-47-6", "64-17-5")))


def test_zwischenspeicher_spart_anfragen(tmp_path):
    anfragen = []
    for _ in range(2):
        d = stoffdaten.hole(Stoff(smiles=XYLOL), pubchem(anfragen=anfragen), tmp_path)
    assert len(anfragen) == 5 and d["cid"] == 7237 and d["density"][0].source


def test_ohne_struktur_ueber_cas_und_name_nur_eindeutig():
    for s, teil in ((Stoff(cas="95-47-6", name="x"), "name/95-47-6/"), (Stoff(name="o-Xylene"), "name/o-Xylene/")):
        anfragen = []
        stoffdaten.hole(s, pubchem(anfragen=anfragen))
        assert teil in anfragen[0]
    anfragen = []
    with pytest.raises(stoffdaten.Unbekannt):
        stoffdaten.hole(Stoff(formula="KOH"), pubchem(anfragen=anfragen))
    assert not anfragen


def einsetzen(w, monkeypatch, stoff):
    with monkeypatch.context() as m:
        m.setattr(fenster.NeuDialog, "exec", lambda d: setattr(d, "stoff", stoff) or True)
        w._neuer_stoff(kern.EDUKT)
    return w.e.rows[-1]


def test_beim_einsetzen_kommt_die_dichte(w, monkeypatch):  # noqa: F811
    anfragen = []
    w.neue_reaktion()
    w.fetch = pubchem(anfragen=anfragen)
    s = einsetzen(w, monkeypatch, Stoff(name="o-Xylol", smiles=XYLOL, formula="C8H10", given="g", value=1.06))
    warte(lambda: s.density)
    assert (s.given, s.value, s.cas, s.schmelzpunkt) == ("g", 1.06, "95-47-6", "")
    zeile = w.tabelle.topLevelItem(0).child(0)
    assert zeile.text(fenster.VOLUMEN) == "1,20 mL" and "PubChem" in zeile.toolTip(fenster.VOLUMEN)  # 1,06 g / 0,8801
    assert w.journal.molekuele[0].density == s.density
    warte(lambda: w.gespeichert.text() == "Gespeichert")
    assert kern.Journal(w.journal.ordner).experimente["LJ-001"].rows[0].density == s.density
    n = len(anfragen)
    einsetzen(w, monkeypatch, kern.replace(w.journal.molekuele[0]))  # bekannter Stoff: keine neue Frage
    QtWidgets.QApplication.processEvents()
    assert len(anfragen) == n


def test_spaete_antwort(w, monkeypatch):  # noqa: F811
    w.neue_reaktion()
    w.fetch = offline
    s = einsetzen(w, monkeypatch, Stoff(name="o-Xylol", smiles=XYLOL, formula="C8H10"))
    d, e, journal, gesucht = daten(), w.e, w.journal, kern.replace(s)
    w.neue_reaktion()  # inzwischen gewechselt: die richtige Reaktion bekommt die Dichte, die offene nichts
    w._ergaenzt(journal, e, gesucht, d)
    assert e.rows[0].density and not w.e.rows
    assert kern.Journal(journal.ordner).experimente[e.id].rows[0].density
    e.rows[0] = Stoff(name="Ethanol", smiles="CCO")  # ersetzt: nichts Falsches schreiben
    w._ergaenzt(journal, e, gesucht, d)
    assert e.rows[0].density is None
    e.rows.clear()
    w._ergaenzt(journal, e, gesucht, d)
    assert not e.rows


def test_offline_fragt_nicht_weiter(w, monkeypatch):  # noqa: F811
    anfragen = []

    def aus(url):
        anfragen.append(url)
        raise ConnectionError("HTTP 503")

    w.neue_reaktion()
    w.fetch = aus
    einsetzen(w, monkeypatch, Stoff(name="a", smiles=XYLOL))
    warte(lambda: w._pubchem_pause)
    einsetzen(w, monkeypatch, Stoff(name="b", smiles="CCO"))
    with w._nachschlagen:
        pass
    QtWidgets.QApplication.processEvents()
    assert len(anfragen) == 1


def test_knopf_ohne_cid_und_nichts_wird_ueberschrieben(app, monkeypatch):
    s = Stoff(name="o-Xylol", smiles=XYLOL, formula="C8H10", density=0.9, role=kern.PRODUKT, schmelzpunkt="meins")
    d = fenster.StoffDialog(None, s, True)
    d.fetch = pubchem()
    assert d.pubchem.isEnabled()
    monkeypatch.setattr(stoffdaten.Uebernahme, "exec", lambda u: True)
    d.pubchem.click()
    warte(lambda: d.siedepunkt.text())
    assert (d.dichte.text(), d.smp_lit.text(), d.cas.text(), d.schmelzpunkt.text()) == ("0,9", "-25,2 °C", "95-47-6", "meins")

    def waehle(u):
        u.felder["density"].setCurrentIndex(1)
        return True

    monkeypatch.setattr(stoffdaten.Uebernahme, "exec", waehle)
    d.pubchem.click()
    warte(lambda: d.dichte.text() == "0,8801")
    d._fertig()
    assert d.stoff.density_source.startswith("PubChem") and d.stoff.cid == 7237 and d.stoff.siedepunkt == "144,5 °C"
    d = fenster.StoffDialog(None, d.stoff, True)
    d.dichte.setText("0,87")
    d._fertig()
    assert d.stoff.density_source == ""  # selbst eingetragen heißt nicht mehr „PubChem“


def test_neue_struktur_verwirft_alte_literaturwerte(app):
    d = fenster.StoffDialog(None, Stoff(name="x", smiles=XYLOL, density=0.88, density_source="PubChem: …",
                                        siedepunkt="144,5 °C", cid=7237), False)
    d.smiles.setText("CCO")
    d._struktur()
    assert (d.dichte.text(), d.siedepunkt.text(), d.stoff.cid) == ("", "", None) and "alten Struktur" in d.fehler.text()


def test_cactus_springt_ein(monkeypatch):
    monkeypatch.setattr(kern, "bilde_name", lambda s: "")
    def fetch(url, pubchem=LookupError(), cactus="104-92-7\n"):
        antwort = (cactus if url.endswith("/cas") else "1-Bromo-4-methoxybenzene\n") if "cactus" in url else pubchem
        if isinstance(antwort, Exception):
            raise antwort
        return antwort

    s = Stoff(smiles="COc1ccc(Br)cc1")
    url = kern.namensfrage(s)
    ueberlastet = ConnectionError("HTTP 503")
    assert kern.hole_name(s, url, fetch) == kern.hole_name(s, url, lambda u: fetch(u, ueberlastet)) == ("1-Bromo-4-methoxybenzene", None, "")
    d = stoffdaten.hole(s, fetch)
    assert stoffdaten.automatisch(s, d) == {"cas": "104-92-7"} and d["cid"] is None
    mehrere = stoffdaten.hole(s, lambda u: fetch(u, cactus="50643-04-4\n108-88-3"))
    assert len(mehrere["cas"]) == 2 and not stoffdaten.automatisch(s, mehrere)  # mehrdeutig: nur zur Auswahl

    def unbekannt(u):
        raise ConnectionError("HTTP 500") if "cactus" in u else LookupError()
    with pytest.raises(LookupError):
        kern.hole_name(s, url, unbekannt)
    with pytest.raises(stoffdaten.Unbekannt, match="in keinem der beiden"):
        stoffdaten.hole(s, unbekannt)

    def cactus_aus(u):
        raise ConnectionError("HTTP 503") if "cactus" in u else LookupError()
    with pytest.raises(stoffdaten.Unbekannt, match="CACTUS antwortet gerade nicht"):  # nicht behaupten, es sei durchsucht
        stoffdaten.hole(s, cactus_aus)

    def nur_name(u):
        if u.endswith("/iupac_name"):
            return "1-Bromo-4-methoxybenzene"
        raise LookupError
    with pytest.raises(stoffdaten.Unbekannt, match="CACTUS kennt sie"):
        stoffdaten.hole(s, nur_name)

    def offline_(u):
        raise ConnectionError("HTTP 503")
    with pytest.raises(ConnectionError):  # später noch einmal, nicht „unbekannt“
        kern.hole_name(s, url, offline_)


def test_name_aus_der_struktur_als_letztes(monkeypatch):
    import sys
    from types import SimpleNamespace

    aufrufe = []  # Platzhalter: hier zählt nur, wann und wie NISPO gefragt wird
    monkeypatch.setitem(sys.modules, "nispo", SimpleNamespace(
        smiles_to_iupac=lambda smiles, **k: aufrufe.append((smiles, k)) or "1-phenylbutane-1,3-dithiol"))
    s = Stoff(smiles="CC(S)CC(S)c1ccccc1")

    def unbekannt(u):
        raise LookupError
    assert kern.hole_name(s, kern.namensfrage(s), unbekannt) == ("1-phenylbutane-1,3-dithiol", None, "1-phenylbutane-1,3-dithiol")
    assert aufrufe == [(s.smiles, {"timeout_seconds": None})]  # sonst öffnete das gebaute Programm sich selbst noch einmal

    def ueberlastet(u):
        raise ConnectionError("HTTP 503")
    with pytest.raises(ConnectionError):  # der geläufige Name aus dem Verzeichnis geht vor, also später noch einmal
        kern.hole_name(s, kern.namensfrage(s), ueberlastet)
    assert not kern.bilde_name(Stoff(smiles="C" * 71)) and not kern.bilde_name(Stoff(formula="KOH")) and len(aufrufe) == 1


def test_nispo_benennt_ohne_nebenprozess(monkeypatch):
    pytest.importorskip("nispo")
    import subprocess

    def nein(*a, **k):
        raise AssertionError("Nebenprozess gestartet")
    monkeypatch.setattr(subprocess, "Popen", nein)
    assert kern.bilde_name(Stoff(smiles="CC(S)CC(S)c1ccccc1")) == "1-phenylbutane-1,3-dithiol"
