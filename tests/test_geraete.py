"""Messordner der Geräte."""

import os
import shutil
import time
from pathlib import Path

from laborjournal import geraete
from test_fenster import w, warte  # noqa: F401

DATEN = Path(__file__).parents[1] / "vendor/peakwerk/tests/data"


def datei(p, alter=600, inhalt=b"1 2\n"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(inhalt)
    os.utime(p, (time.time() - alter,) * 2)


def alles(ordner):
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in ordner.rglob("*") if p.is_file()}


def test_suche_und_uebernahme(w, tmp_path, monkeypatch):  # noqa: F811
    g = tmp_path / "geraet"
    for nr in ("10", "11"):  # Bruker-Probe mit zwei Experimenten
        shutil.copytree(DATEN / "ibuprofen_1h", g / "probe" / nr)
    for p in (g / "probe").rglob("*"):
        if p.is_file():
            os.utime(p, (time.time() - 600 - (p.parent.name == "11"),) * 2)
    datei(g / "probe" / "12" / "acqus", inhalt=b"nie gemessen")
    datei(g / "epr" / "a.DSC"), datei(g / "epr" / "a.DTA", inhalt=b"12345")
    datei(g / "uv.csv", 3 * 86400, b"alt")
    datei(g / "laeuft.csv", 5, b"halb")
    datei(g / "waechst.DSC"), datei(g / "waechst.DTA", 5)
    for name in ("brief.docx", "liste.xlsx", "programm.exe", "foto.jpg"):
        datei(g / name)
    datei(g / "leer.txt", inhalt=b"")
    fehlt = tmp_path / "weg"

    fund = geraete.suche([g, fehlt], w.journal.ordner)
    assert sorted(m.pfad.name for m in fund.messungen) == ["a.DSC", "probe", "uv.csv"]
    probe = next(m for m in fund.messungen if m.pfad.name == "probe")
    assert (probe.art, probe.experimente) == ("NMR", 2)
    assert (fund.neu, fund.laeuft, fund.fehlt) == (2, 2, [fehlt])

    vorher = alles(g)
    monkeypatch.setattr(type(w), "_geraeteordner", lambda self: [g])
    w.neue_reaktion()
    warte(lambda: "(2)" in w.analytik.messungen.text())

    def waehle(d):
        for i, m in enumerate(d.messungen):
            d.liste.topLevelItem(i).setSelected(m.pfad.name != "uv.csv")
        assert d.knopf.text() == "2 Messungen übernehmen"
        return True

    monkeypatch.setattr(geraete.Dialog, "exec", waehle)
    w.analytik.messungen.click()
    warte(lambda: sorted(p.name for p in w.journal.dateien(w.e)) == ["a.DSC", "a.DTA", "probe"])
    warte(lambda: w.analytik.messungen.text() == "Messungen vom Gerät …")
    assert alles(g) == vorher  # Original unverändert
    # neu prozessiert ist nicht neu gemessen
    datei(g / "probe" / "10" / "pdata" / "1" / "procs", inhalt=b"neu prozessiert")
    assert sorted(m.pfad.name for m in geraete.suche([g], w.journal.ordner).messungen if not m.im_journal) == ["uv.csv"]


def test_seit_der_suche_weitergeschrieben(tmp_path):
    datei(tmp_path / "g" / "x.csv")
    m, = geraete.suche([tmp_path / "g"], tmp_path / "j").messungen
    assert geraete.unveraendert(m)
    datei(tmp_path / "g" / "x.csv", 0, b"mehr Werte")
    assert not geraete.unveraendert(m)
