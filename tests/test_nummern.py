import re
import zipfile

from laborjournal import bericht, kern, nummern, reihe
from laborjournal.kern import EDUKT, PRODUKT, REAGENZ, Stoff

from test_fenster import w  # noqa: F401  (Fixture)


def s(name, smiles, rolle):
    return Stoff(name=name, smiles=smiles, role=rolle)


def arbeit(tmp_path):
    """Zwei Stufen: Anisol → Bromanisol → Methoxybiphenyl; die zweite Stufe liegt in einem Unterprojekt."""
    j = kern.Journal(tmp_path / "j")
    a, b = kern.Projekt("Arbeit"), kern.Projekt("Andere")
    u = kern.Projekt("Stufe 2", a.id)
    j.projekte += [a, b, u]
    zwei = j.neu("", u.id, rows=[s("4-Bromanisol", "COc1ccc(Br)cc1", EDUKT), s("Phenylboronsäure", "OB(O)c1ccccc1", EDUKT),
                                 s("Base", "[K+].[OH-]", REAGENZ), s("4-Methoxybiphenyl", "COc1ccc(cc1)-c1ccccc1", PRODUKT)])
    eins = j.neu("", a.id, rows=[s("Anisol", "COc1ccccc1", EDUKT), s("p-Bromanisol", "Brc1ccc(OC)cc1", PRODUKT)])
    return j, a, b, u, eins, zwei


def namen(j, projekt):
    stoffe = {nummern.schluessel(r): r.name for e in j.experimente.values() for r in e.rows}
    return {stoffe[k]: n for k, n in projekt.nummern.items()}


def test_reihenfolge_und_automatik(app, tmp_path):
    j, a, _, _, eins, zwei = arbeit(tmp_path)
    folge = nummern.reihenfolge(list(j.experimente.values()))
    # erst die Vorstufe, obwohl sie später angelegt wurde; gleiche Struktur unter anderem Namen zählt einmal; kein Reagenz
    a.nummern = nummern.automatisch(folge, {})
    assert namen(j, a) == {"Anisol": "1", "4-Bromanisol": "2", "Phenylboronsäure": "3", "4-Methoxybiphenyl": "4"} or \
        namen(j, a) == {"Anisol": "1", "p-Bromanisol": "2", "Phenylboronsäure": "3", "4-Methoxybiphenyl": "4"}
    # von Hand Vergebenes bleibt, „2a“ belegt die 2, „S1“ nicht die 1
    assert list(nummern.automatisch(folge, {folge[0]: "S1", folge[3]: "rac-2a"}).values()) == ["S1", "rac-2a", "1", "3"]
    assert nummern.doppelte({"x": "3a", "y": "3A", "z": "3", "leer": ""}) == {"x", "y"}


def test_ablage_und_verschieben(app, tmp_path):
    j, a, b, u, eins, zwei = arbeit(tmp_path)
    folge = nummern.reihenfolge(list(j.experimente.values()))
    a.nummern = nummern.automatisch(folge, {})
    j.speichere_projekte()
    geladen = kern.Journal(j.ordner)
    assert geladen.projekte[0].nummern == a.nummern
    assert nummern.von(geladen, geladen.experimente[zwei.id]) == a.nummern
    # Unterprojekt wird eigene Arbeit: seine Nummern kommen mit
    assert nummern.verschiebe(j, u, "") == 0
    assert sorted(u.nummern.values()) == ["2", "3", "4"] and len(a.nummern) == 4
    # ganze Arbeit in eine schon nummerierte schieben: dort gilt das Vorhandene
    anderer = nummern.schluessel(s("Toluol", "Cc1ccccc1", EDUKT))
    b.nummern = {anderer: "1"}
    assert nummern.verschiebe(j, a, b.id) == 1  # die „1“ ist schon vergeben
    assert sorted(b.nummern.values()) == ["1", "2"] and b.nummern[anderer] == "1"
    assert nummern.verschiebe(j, b, a.id) is None
    assert nummern.verschiebe(j, a, "") == 0 and sorted(a.nummern.values()) == ["1", "2", "3", "4"]


def test_bericht_schema_und_suche(w, tmp_path):
    e_rows = [s("4-Bromanisol", "COc1ccc(Br)cc1", EDUKT), s("4-Methoxybiphenyl", "COc1ccc(cc1)-c1ccccc1", PRODUKT)]
    e_rows[0].given, e_rows[0].value, e_rows[0].ref = "n", 1.0, True
    e_rows[1].given, e_rows[1].value = "mg", 100.0
    e_rows[0].formula, e_rows[1].formula = "C7H7BrO", "C13H12O"
    j = w.journal
    p = kern.Projekt("Arbeit")
    j.projekte.append(p)
    e = j.neu("", p.id, rows=e_rows)
    ohne = bericht.bloecke(e, []), bericht.experimentalteil(e, [], []), e.schema()
    assert ohne == (bericht.bloecke(e, [], nummern={}), bericht.experimentalteil(e, [], [], {}), e.schema({}))
    p.nummern = {nummern.schluessel(e_rows[1]): "13a"}
    nr = nummern.von(j, e)
    assert "font-weight='bold' x=" in e.schema(nr) and ">13a</text>" in e.schema(nr)
    b = bericht.experimentalteil(e, [], [], nr)
    assert b[0] == ("produkt", "4-Methoxybiphenyl (\ue00013a\ue001)")
    assert any(x[0] == "text" and x[1].startswith("Ausbeute: 4-Methoxybiphenyl (\ue00013a\ue001, 100") for x in b), b
    for endung in ("docx", "pdf", "md"):
        bericht.schreibe(b + bericht.bloecke(e, [], nummern=nr), tmp_path / f"b.{endung}")
    xml = zipfile.ZipFile(tmp_path / "b.docx").read("word/document.xml").decode()
    assert "\ue000" not in xml and re.search(r'<w:b/><w:sz w:val="\d+"/></w:rPr><w:t xml:space="preserve">13a</w:t>', xml)
    assert "4-Methoxybiphenyl (**13a**)" in (tmp_path / "b.md").read_text(encoding="utf-8")
    kopf, zeilen = reihe.tabelle([e, kern.Experiment("x", rows=e_rows[:1])], nr)
    assert "4-Methoxybiphenyl (\ue00013a\ue001)" in zeilen[0]
    w.suche.setText("13A")
    assert list(w._treffer()) == [e.id]
    w.suche.setText("3a")
    assert not w._treffer()
