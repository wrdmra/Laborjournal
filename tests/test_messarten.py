"""Jede Messmethode lässt sich in der Reaktion öffnen: richtig erkannt, nur eine Ansicht aufgebaut, Bild im Bericht."""

import numpy as np
import pytest
from PySide6 import QtGui
from test_fenster import DATEN, w  # noqa: F401 – Fixture

from laborjournal import auswertung, messung

nm = np.arange(250, 801, 1.0)
berg = lambda x, mitte, breite: np.exp(-(((x - mitte) / breite) ** 2) / 2)  # noqa: E731
TABELLEN = {  # Ansicht: Kopfzeile, x, y
    "IrView": ("Wavenumber (cm-1),Transmittance (%)", np.arange(400, 4000, 4.0), 98 - 60 * berg(np.arange(400, 4000, 4.0), 1715, 12)),
    "UvView": ("Wavelength (nm),Absorbance", nm, berg(nm, 320, 20)),
    "PlView": ("Wavelength (nm),Emission (counts)", nm, 9e4 * berg(nm, 520, 25)),
    "CdView": ("Wavelength (nm),CD (mdeg)", nm, 12 * berg(nm, 280, 10)),
    "RamanView": ("Raman shift (cm-1),Intensity", np.arange(100, 3200, 2.0), 5000 * berg(np.arange(100, 3200, 2.0), 1000, 5)),
    "ChromView": ("Time (min),Signal (mAU)", np.arange(0, 20, 0.02), 900 * berg(np.arange(0, 20, 0.02), 9, 0.1)),
    "ThermalView": ("Temperature (°C),Weight (%)", nm, 100 - 30 / (1 + np.exp(-(nm - 400) / 10))),
    "CvView": ("Potential (V vs Fc),Current (A)", np.r_[np.linspace(-0.2, 0.8, 300), np.linspace(0.8, -0.2, 300)], np.r_[
        berg(np.linspace(-0.2, 0.8, 300), 0.35, 0.06), -berg(np.linspace(0.8, -0.2, 300), 0.29, 0.06)] * 1e-5),
    "DecayView": ("Time (ns),Counts", np.arange(0, 100, 0.1), 5 + 1e4 * np.exp(-np.arange(0, 100, 0.1) / 8)),
    "EprView": ("Field (mT),Intensity", np.linspace(330, 345, 900), np.gradient(berg(np.linspace(330, 345, 900), 337.5, 0.5))),
    "DlsView": ("Size Classes (d.nm),Intensity (Percent)", np.geomspace(1, 5000, 70), 10 * berg(np.log(np.geomspace(1, 5000, 70)), 4.8, 0.35)),
}
GERAETE = {"ms/ethylbenzene_ei.jdx": "MsView", "xrd/XRD-918-16_10.xrdml": "XrdView", "cv/gamry_cv.dta": "CvView",
           "epr/CuSO4_001.spc": "EprView", "cif/2242624.cif": "CifView", "y1/si640c_11bm_auszug.xy": "XrdView"}


def tabelle(pfad, kopf, x, y):
    pfad.write_text("\n".join([kopf] * bool(kopf) + [f"{a:.6g},{b:.6g}" for a, b in zip(x, y)]), encoding="utf-8")
    return pfad


@pytest.fixture
def ohne_frage(monkeypatch):
    def nein(*_):
        raise AssertionError("Dialog trotz eindeutiger Datei")
    monkeypatch.setattr(messung.Messung, "_frage", nein)


def oeffne(w, quelle):  # noqa: F811
    w.neue_reaktion()
    w.haenge_an([quelle])
    datei = next(p for p in w.journal.dateien(w.e) if p.name == quelle.name)
    w.oeffne_datei(datei)
    return datei


@pytest.mark.parametrize("ansicht", TABELLEN)
def test_tabelle_mit_ueberschrift_oeffnet_ohne_frage(w, tmp_path, ohne_frage, ansicht):  # noqa: F811
    oeffne(w, tabelle(tmp_path / "messung.csv", *TABELLEN[ansicht]))
    inhalt = w.messung.inhalt
    v = inhalt.tabs.currentWidget()
    assert type(v).__name__ == ansicht and v.path.name == "messung.csv"
    assert sum(not hasattr(x, "stand") for x in inhalt.views) <= 2  # alle 17 aufzubauen dauerte 5 bis 7 s
    assert inhalt.right_action.isChecked() == (ansicht == "IrView")


@pytest.mark.parametrize("datei", GERAETE)
def test_geraetedatei_und_bild_im_bericht(w, tmp_path, ohne_frage, datei):  # noqa: F811
    pfad = oeffne(w, DATEN / datei)
    assert type(w.messung.inhalt.tabs.currentWidget()).__name__ == GERAETE[datei]
    w._zur_reaktion()
    hinweise = []
    [(bild, _)] = auswertung.spektrenbilder([pfad], {}, tmp_path, hinweise, set())
    assert not hinweise and QtGui.QImage(str(bild)).width() > 1000


def test_unklare_tabelle_fragt_einmal_und_merkt_es_sich(w, tmp_path, monkeypatch):  # noqa: F811
    gefragt = []

    def frage(self, pfad, text, regel):
        gefragt.append(pfad.name)
        return None if len(gefragt) == 1 else {**regel, "method": "chrom"}
    monkeypatch.setattr(messung.Messung, "_frage", frage)
    _, x, y = TABELLEN["ChromView"]
    datei = oeffne(w, tabelle(tmp_path / "ohne_kopf.csv", "", x, y))
    assert w.seiten.currentIndex() == 1  # abgebrochen: zurück zur Reaktion
    hinweise = []
    assert not auswertung.spektrenbilder([datei], {}, tmp_path, hinweise, set()) and "Art wählen" in hinweise[0]
    for _ in range(2):
        w.oeffne_datei(datei)
        assert type(w.messung.inhalt.tabs.currentWidget()).__name__ == "ChromView"
        w._zur_reaktion()
    assert len(gefragt) == 2


def test_notizen_gehen_ins_windows_programm(w, tmp_path, monkeypatch):  # noqa: F811
    offen = []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda url: offen.append(url.fileName()) or True)
    for name, inhalt in (("notiz.txt", "Ansatz 3\nmorgen 2 g nachgeben\n"), ("geraet.raw", "RAW4.00"), ("leer.csv", ""), ("leer.txt", ""), ("unbekannt.dat", "\0\1\2" * 99)):
        (tmp_path / name).write_text(inhalt, encoding="utf-8")
        oeffne(w, tmp_path / name)
        assert offen.pop() == name and w.seiten.currentIndex() == 1
    (tmp_path / "Fotos").mkdir()
    (tmp_path / "Fotos/liste.docx").write_bytes(b"x")
    oeffne(w, tmp_path / "Fotos")
    assert offen.pop() == "Fotos" and w.seiten.currentIndex() == 1


def test_fotos_werden_nur_einmal_verkleinert(w, tmp_path, monkeypatch):  # noqa: F811
    from laborjournal import bericht

    bild = QtGui.QImage(400, 300, QtGui.QImage.Format.Format_RGB32)
    bild.fill(0)
    bild.save(str(tmp_path / "f.png"))
    gelesen, lade = [], bericht.lade_bild
    monkeypatch.setattr(bericht, "lade_bild", lambda p, *a: gelesen.append(p) or lade(p, *a))
    w.neue_reaktion()
    w.haenge_an([tmp_path / "f.png"])
    w._zeige_dateien()
    assert len(gelesen) == 1 and w.analytik.bilder.count() == 1


def test_strukturdatei_als_bild(w, tmp_path):  # noqa: F811
    from rdkit import Chem

    (tmp_path / "a.mol").write_text(Chem.MolToMolBlock(Chem.MolFromSmiles("CC(=O)Oc1ccccc1C(=O)O")))
    oeffne(w, tmp_path / "a.mol")
    assert w.messung.inhalt.pixmap().width() == 700 and w.messung.fehler.isHidden()


def test_epr_kommt_mit_seiner_zweiten_datei(w):  # noqa: F811
    w.neue_reaktion()
    w.haenge_an([DATEN / "epr/CuSO4_001.spc", DATEN / "epr/CuSO4_001.par"])  # beide markiert: trotzdem nur einmal
    assert [p.name for p in w.journal.dateien(w.e)] == ["CuSO4_001.par", "CuSO4_001.spc"]


def test_lange_tabelle_wird_zum_erkennen_nur_am_anfang_gelesen(w, tmp_path, monkeypatch):  # noqa: F811
    datei = tmp_path / "lang.csv"
    datei.write_text("Time (min),Signal (mAU)\n" + "".join(f"{i / 1000:.3f},{i % 97}\n" for i in range(60000)), encoding="utf-8")
    probe, groessen = messung.tabelle_view._probe, []
    monkeypatch.setattr(messung.tabelle_view, "_probe", lambda art, p: groessen.append(p.stat().st_size) or probe(art, p))
    assert messung.methode(datei).__name__ == "ChromView"
    assert len(groessen) == 1 and groessen[0] <= messung.ANFANG < datei.stat().st_size
