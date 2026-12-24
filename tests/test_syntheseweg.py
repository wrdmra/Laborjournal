"""Mehrstufige Synthesen."""

from test_fenster import w, warte  # noqa: F401 – Fixture

from laborjournal import kern, syntheseweg
from laborjournal.kern import Stoff

A, B, C, D, X = "OCc1ccccc1", "O=Cc1ccccc1", "O=C(O)c1ccccc1", "COC(=O)c1ccccc1", "CC(C)=O"


def reaktion(j, projekt, edukt, produkt, ausbeute=None, status=kern.STATUS[2]):
    """1 mmol Edukt; die isolierte Masse passt genau zur Ausbeute."""
    from peakwerk.mol import core as mol

    p = mol.parse_local(produkt, "smiles")
    rows = [Stoff(name=edukt, smiles=edukt, formula=mol.parse_local(edukt, "smiles").formula, role=kern.EDUKT, given="n",
                  value=1.0, ref=True),
            Stoff(name=produkt, smiles=produkt, formula=p.formula, role=kern.PRODUKT)]
    if ausbeute is not None:
        rows[1].given, rows[1].value = "mg", p.mass * ausbeute / 100
    return j.neu(produkt, projekt, rows=rows, status=status)


def test_folge_mit_ansaetzen_luecken_und_kreis(tmp_path):
    j = kern.Journal(tmp_path)
    p, unter, fremd = kern.Projekt("P"), kern.Projekt("U"), kern.Projekt("F")
    unter.eltern = p.id
    j.projekte += [p, unter, fremd]
    r1 = reaktion(j, p.id, A, B, 80)
    reaktion(j, unter.id, B, C, 30)
    r2 = reaktion(j, unter.id, B, C, 50)
    reaktion(j, p.id, B, C, 99, kern.STATUS[3])  # fehlgeschlagen: nie Vorschlag
    r3 = reaktion(j, p.id, C, D, 90)
    reaktion(j, p.id, D, B, 10)  # Kreis
    reaktion(j, fremd.id, X, A, 70)  # anderes Projekt zählt nicht
    netz = syntheseweg.Netz(syntheseweg.baum(j, unter.id))
    stufen = netz.stufen(kanon := list(syntheseweg.stoffe(r3, kern.PRODUKT))[0])
    wahl = [(k, syntheseweg.vorschlag(es, k)) for k, es in stufen]
    assert [e for _, e in wahl] == [r1, r2, r3] and netz.weg(kanon)[-1] == kanon
    # 80 % · 50 % · 90 % = 36 %
    assert syntheseweg.gesamt(wahl) == "Gesamtausbeute über 3 Stufen: 36 %"
    assert netz.ziele([r1, r2, r3])  # im Kreis bleibt die Suche nicht hängen
    r3.rows[1].given, r3.rows[1].value = "", None
    assert syntheseweg.gesamt(wahl) == f"Keine Gesamtausbeute: bei Stufe 3 ({r3.id}) fehlt die Ausbeute."


def test_seite(w):  # noqa: F811
    j = w.journal
    p = kern.Projekt("Praktikum")
    j.projekte.append(p)
    r1, r2 = reaktion(j, p.id, A, B, 80), reaktion(j, p.id, B, C, 50)
    w._zeige_liste()
    w.zeige_syntheseweg(p.id)
    s = w.syntheseseite
    warte(lambda: w.start.currentWidget() is s)
    assert s.gesamt.text() == "Gesamtausbeute über 2 Stufen: 40 %" and [e for _, e in s.wahl] == [r1, r2]
    s.oeffnen.emit(r1.id)
    assert w.e is r1
    w.zeige_syntheseweg(p.id, r1)
    warte(lambda: w.e is None and w.start.currentWidget() is s)
    assert [e for _, e in s.wahl] == [r1] and not w.liste.selectedItems()  # Klick auf die Reaktion öffnet sie wieder
    w.zurueck()  # Alt+Links, Esc
    assert w.start.currentWidget() is not s
