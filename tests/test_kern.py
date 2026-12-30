from dataclasses import asdict
import json

import pytest

from laborjournal import bericht, kern
from laborjournal.kern import EDUKT, KATALYSATOR, PRODUKT, REAGENZ, Journal, Stoff


def buli_ansatz():
    rows = []
    kern.setze_ein(rows, Stoff(name="Brombenzol", formula="C6H5Br", smiles="Brc1ccccc1", density=1.491, given="g", value=1.57), EDUKT)
    kern.setze_ein(rows, Stoff(name="n-BuLi", formula="C4H9Li", conc=2.5, solvent="Hexan", given="eq", value=1.1), REAGENZ)
    kern.setze_ein(rows, Stoff(name="Benzoesäure", formula="C7H6O2", smiles="O=C(O)c1ccccc1"), PRODUKT)
    return rows


def test_buli_volumen_aus_aequivalenten():
    rows = buli_ansatz()
    res = kern.rechne(rows)
    assert res.rows[0].n == pytest.approx(10.0, rel=1e-3)
    assert res.rows[1].volume == pytest.approx(1.1 * 10 / 2.5, rel=1e-3)  # 4,4 mL einer 2,5 M Lösung
    rows[2].given, rows[2].value = "mg", 610.6
    assert kern.rechne(rows).rows[2].yield_pct == pytest.approx(50, abs=0.1)


@pytest.mark.parametrize("text, groesse, soll", [("1,2 g", "masse", ("g", 1.2)), ("500", "masse", ("mg", 500)),
                                                 ("250 ul", "volumen", ("ul", 250)), ("0,5 l", "volumen", ("ml", 500)),
                                                 ("2 mol", "n", ("n", 2000)), ("5 mol-%", "eq", ("molpct", 5)), ("", "eq", ("", None))])
def test_lies_menge(text, groesse, soll):
    assert kern.lies_menge(text, groesse) == soll


@pytest.mark.parametrize("text", ["0", "-1", "abc", "1.2.3", "5 mL"])
def test_lies_menge_lehnt_ab(text):
    with pytest.raises(ValueError):
        kern.lies_menge(text, "masse")


def test_bezug_wechseln_und_loeschen_aendert_keine_mengen():
    rows = buli_ansatz()
    kern.setze_ein(rows, Stoff(name="Kat", m=100.0, given="molpct", value=5), KATALYSATOR)
    vorher = [o.n for o in kern.rechne(rows).rows]
    kern.setze_bezug(rows, rows[1])
    assert [r.ref for r in rows].count(True) == 1 and rows[1].ref
    assert [o.n for o in kern.rechne(rows).rows] == pytest.approx(vorher)
    kern.entferne(rows, rows[1])
    assert rows[0].ref
    assert [o.n for o in kern.rechne(rows).rows] == pytest.approx([vorher[0], *vorher[2:]])


def test_verschieben():
    rows = buli_ansatz()
    a, b = rows[0], Stoff(name="B", m=10.0)
    kern.setze_ein(rows, b, EDUKT)
    kern.setze_ein(rows, b, EDUKT, 0)
    assert rows[0] is b and rows[1] is a and a.ref
    kern.setze_ein(rows, a, PRODUKT)
    assert a.value is None and not a.ref and b.ref  # Einwaage wird nicht zur Ausbeute


def test_speichern_laden_beschaedigt_und_papierkorb(tmp_path):
    j = Journal(tmp_path)
    e = j.neu("Lithiierung")
    e.rows = buli_ansatz()
    e.schritte = [kern.Schritt("Zutropfen", "−78 °C", "2026-01-01T10:00:00+01:00", "2026-01-01T11:30:05+01:00")]
    j.speichere(e)
    assert Journal(tmp_path).experimente["LJ-001"] == e
    assert e.schritte[0].dauer() == "1:30:05"
    kaputt = tmp_path / "Experimente/LJ-002/reaktion.json"
    kaputt.parent.mkdir()
    kaputt.write_text("{halb", encoding="utf-8")
    j = Journal(tmp_path)
    assert len(j.fehler) == 1 and j.neu().id == "LJ-003"
    j.loesche(j.experimente["LJ-003"])
    assert (tmp_path / "Papierkorb/LJ-003/reaktion.json").exists() and j.neu().id == "LJ-004"
    (tmp_path / "molekuele.json").write_text("{", encoding="utf-8")
    with pytest.raises(OSError):
        Journal(tmp_path).speichere_molekuele()


def test_messdaten(tmp_path):
    j = Journal(tmp_path / "journal")
    e = j.neu()
    bruker = tmp_path / "Probe7/10"
    bruker.mkdir(parents=True)
    (bruker / "fid").write_bytes(b"x")
    assert j.haenge_an(e, bruker).name == "Probe7_10"
    assert j.haenge_an(e, bruker).name == "Probe7_10 (2)"
    with pytest.raises(ValueError):
        j.haenge_an(e, tmp_path)
    j.entferne_datei(e, j.dateien(e)[0])
    assert [p.name for p in j.dateien(e)] == ["Probe7_10 (2)"] and (bruker / "fid").exists()


def test_backup_und_wiederherstellen(tmp_path):
    j = Journal(tmp_path / "journal")
    j.haenge_an(j.neu("A"), __file__)
    cloud = tmp_path / "cloud"
    cloud.mkdir()
    for k in range(20):
        (cloud / f"Laborjournal_20200101-0000{k:02d}.zip").write_bytes(b"")
    (cloud / "Laborjournal_wichtig.zip").write_bytes(b"")
    datei = kern.sichere(j.ordner, cloud)
    assert len(kern.sicherungen(cloud)) == kern.BACKUPS and kern.sicherungen(cloud)[0] == datei
    assert (cloud / "Laborjournal_wichtig.zip").exists()
    kern.stelle_her(datei, tmp_path / "neu")
    neu = Journal(tmp_path / "neu")
    assert neu.experimente == j.experimente and len(neu.dateien(neu.experimente["LJ-001"])) == 1
    with pytest.raises(ValueError):
        kern.stelle_her(datei, tmp_path / "neu")
    with pytest.raises(ValueError):
        kern.sichere(j.ordner, j.ordner / "Experimente")


@pytest.mark.parametrize("text, link, rest", [
    ("10.1021/ja01565a001", "https://doi.org/10.1021/ja01565a001", ""),
    ("doi: 10.1002/anie.201900001.", "https://doi.org/10.1002/anie.201900001", ""),
    ("https://onlinelibrary.wiley.com/doi/pdf/10.1002/anie.1?x=1", "https://doi.org/10.1002/anie.1", ""),
    ("https://www.orgsyn.org/demo.aspx?prep=CV1P0001", "https://www.orgsyn.org/demo.aspx?prep=CV1P0001", ""),
    ("Organikum, 24. Aufl., S. 500", "", "Organikum, 24. Aufl., S. 500")])
def test_literatur(text, link, rest):
    z = kern.Literatur.lies(text)
    assert (z.link, z.text) == (link, rest)


def test_bericht(tmp_path, app):
    import zipfile

    e = kern.Experiment("LJ-001", "Lithiierung | Test", rows=buli_ansatz(), text="Unter Argon.\n\nDann erwärmt.",
                        schritte=[kern.Schritt("Zutropfen", "−78 °C", "2026-01-01T10:00:00+01:00")])
    messung = tmp_path / "ir.csv"
    e.analysen = {"ir.csv": "IR|ATR"}
    e.literatur = [kern.Literatur("https://doi.org/10.1/x", "Muster 1999")]
    bericht.schreibe(bericht.bloecke(e, [messung]), tmp_path / "b.md")
    md = (tmp_path / "b.md").read_text(encoding="utf-8")
    assert md.startswith("# Lithiierung | Test") and "n-BuLi (2,5 M in Hexan)" in md and "4,40 mL" in md
    assert "[1] Muster 1999 – https://doi.org/10.1/x" in md
    assert "IR\\|ATR" in md and (tmp_path / "b-schema.png").stat().st_size > 1000
    assert md.index("b-schema.png") < md.index("Eingesetzte Stoffe") < md.index("Unter Argon.")
    bericht.schreibe(bericht.bloecke(e, [messung]), tmp_path / "b.docx")
    with zipfile.ZipFile(tmp_path / "b.docx") as z:
        assert "Dann erwärmt." in z.read("word/document.xml").decode() and "word/media/schema.png" in z.namelist()
    assert json.dumps(e.schritte[0].text)


def test_schema_bricht_lange_namen_um():
    from laborjournal import schema

    name = "4′-[(tert-Butyldimethylsilyl)oxy]-3′-formyl-[1,1′-biphenyl]-4-carbonsäuremethylester"
    zeilen = schema.umbrich(name, 190, 13)
    assert len(zeilen) > 2 and "".join(zeilen) == name
    assert schema.umbrich("n-BuLi (1,10\u00a0Äq.)", 190, 13) == ["n-BuLi (1,10\u00a0Äq.)"]
    rows = buli_ansatz()
    kurz = kern.Experiment("x", rows=rows).schema()
    rows[0].name = name
    breite = lambda s: int(s.split("width='")[1].split("'")[0])  # noqa: E731
    assert breite(kern.Experiment("x", rows=rows).schema()) < breite(kurz) + 150


@pytest.mark.parametrize("text, sekunden", [("", 0), ("30 min", 1800), ("45", 2700), ("1,5 h", 5400), ("1 h 30 min", 5400),
                                            ("1:30", 5400), ("20 s", 20), ("2 d", 172800), ("45 Minuten", 2700),
                                            ("1,5 Stunden", 5400), ("1h30", 5400), ("1h30min", 5400), ("1 Stunde", 3600), ("2 Tage", 172800)])
def test_dauer(text, sekunden):
    assert kern.lies_dauer(text) == sekunden


@pytest.mark.parametrize("text", ["bald", "1 Jahr", "3 hmm", "3 h oder so", "1.2.3"])
def test_dauer_unlesbar(text):
    with pytest.raises(ValueError):
        kern.lies_dauer(text)


def test_bericht_mit_dc_und_alte_sicherheitsangaben_bleiben():
    rows = buli_ansatz()
    rows[0].h, rows[0].signal = "H225 H360FD H300+H310", "Gefahr"
    e = kern.Experiment("LJ-001", rows=rows, sicherheit="Abzug", dc=[kern.DC("2026-01-01T10:00:00+01:00", "Hexan/EtOAc 4:1", "UV", "0,35", "ok")])
    text = str(bericht.bloecke(e, []))
    assert "H225" not in text and "Abzug" not in text and "Hexan/EtOAc 4:1" in text
    assert kern.Experiment.from_dict(asdict(e)) == e


def test_vorauswahl_der_loesungsmittel_stimmt():
    from peakwerk.mol import core as mol

    for s in kern.VORAUSWAHL:
        assert not s.cas or mol.cas_valid(s.cas), s.name
        if s.smiles:  # kanonisch, damit ein Fund bei PubChem als derselbe Stoff gilt
            m = mol.parse_local(s.smiles, "smiles")
            assert (m.smiles, m.formula) == (s.smiles, s.formula), s.name


def test_name_zur_struktur():
    antwort = lambda **f: json.dumps({"PropertyTable": {"Properties": [{"CID": 1, **f}]}})  # noqa: E731
    amin, koh = Stoff(smiles="CC(N)c1ccccc1", formula="C8H11N"), Stoff(formula="KOH")
    assert "inchikey/RQEUFEKYXDPUSK-UHFFFAOYSA-N/" in kern.namensfrage(amin) and "/name/KOH/" in kern.namensfrage(koh)
    assert not kern.namensfrage(Stoff(formula="C2H6O")) and not kern.namensfrage(Stoff(name="A", smiles="CCO"))
    struktur = dict(SMILES=amin.smiles, IUPACName="1-phenylethanamine")
    assert kern.lies_name(antwort(Title="1-Phenylethylamine", **struktur), amin) == ("1-Phenylethylamine", 1)
    assert kern.lies_name(antwort(Title="SCHEMBL12345", **struktur), amin) == ("1-phenylethanamine", 1)
    assert kern.lies_name(antwort(Title="Potassium hydroxide", SMILES="[OH-].[K+]"), koh) == ("Potassium hydroxide", 1)
    assert kern.lies_name(antwort(Title="Ethanol", SMILES="CCO"), koh) is None  # anderer Stoff mit diesem Kürzel


def test_bedingungen_aus_den_zeitschritten(tmp_path):
    zeit = lambda s: f"2026-12-24T22:{s // 60:02d}:{s % 60:02d}+01:00"  # noqa: E731
    e = kern.Experiment("LJ-001", schritte=[kern.Schritt("Rühren", "-78", zeit(0), zeit(49)),
                                            kern.Schritt("Auftauen lassen", "0", zeit(50), zeit(60)),
                                            kern.Schritt("Trocknen im Vakuum", "40 °C", zeit(60), zeit(600))])
    assert e.bedingungen() == ("−78 °C → 0 °C", "59 s") and (e.temperatur, e.zeit) == ("", "")
    e.schritte[1].ende = zeit(50 + 1800)
    assert e.bedingungen()[1] == "31 min"
    e.schritte[1].ende = ""  # läuft noch
    assert e.bedingungen() == ("−78 °C → 0 °C", "")
    e.temperatur = "RT"
    assert e.bedingungen()[0] == "RT"  # eigene Eingabe geht vor
    assert kern.aus_schritten([kern.Schritt("a", "−78 °C → RT"), kern.Schritt("b", "RT")]) == ("−78 °C → RT", "")
    j = kern.Journal(tmp_path)
    ohne_schritte = j.dupliziere(kern.Experiment("x", schritte=[kern.Schritt("Rühren", "60", zeit(0), zeit(120))]), "", False)
    assert (ohne_schritte.temperatur, ohne_schritte.zeit) == ("60 °C", "2 min")
