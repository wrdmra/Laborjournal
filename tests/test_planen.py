"""Ansatz planen: von der gewünschten Menge Produkt zurück zu den Einwaagen."""

import pytest

from test_fenster import w  # noqa: F401 – Fixture

from laborjournal import kern, planen, syntheseweg
from laborjournal.kern import Stoff

A, B, C = "OCc1ccccc1", "O=Cc1ccccc1", "O=C(O)c1ccccc1"
E, R, K, L, P = kern.EDUKT, kern.REAGENZ, kern.KATALYSATOR, kern.LOESUNGSMITTEL, kern.PRODUKT


def stoff(name, rolle, m=None, smiles="", **k):
    return Stoff(name=name, role=rolle, m=m, smiles=smiles, **k)


def beispiel(tmp_path):
    """Zwei Stufen A → B → C, Molmassen von Hand gesetzt. Stufe 1: 80 %, Stufe 2: 75 %."""
    j = kern.Journal(tmp_path)
    p = kern.Projekt("P")
    j.projekte.append(p)
    r1 = j.neu("Stufe 1", p.id, rows=[
        stoff("A", E, 108.0, A, ref=True, given="mg", value=540),  # 5 mmol
        stoff("X", R, 50.0, given="eq", value=1.5, purity=50),  # 7,5 mmol rein, 750 mg Reinstoff, 1500 mg eingewogen
        stoff("Kat", K, 100.0, given="molpct", value=5),  # 0,25 mmol
        stoff("Toluol", L, density=0.867, given="ml", value=10),
        stoff("B", P, 106.0, B, given="mg", value=424)], status=kern.STATUS[2])  # 4 mmol von 5 mmol = 80 %
    r2 = j.neu("Stufe 2", p.id, rows=[
        stoff("B", E, 106.0, B, ref=True, given="mg", value=212),  # 2 mmol
        stoff("Y", R, 40.0, given="eq", value=2, conc=2.5),  # 4 mmol als 2,5 M: 1,6 mL
        stoff("THF", L, given="ml", value=4),
        stoff("C", P, 122.0, C, given="mg", value=183)], status=kern.STATUS[2])  # 1,5 von 2 mmol = 75 %
    return j, r1, r2


def test_zweistufig_von_hand(tmp_path):
    j, r1, r2 = beispiel(tmp_path)
    netz = syntheseweg.Netz(syntheseweg.baum(j, r2.projekt))
    n = planen.lies_ziel("610 mg", 122.0)
    assert n == pytest.approx(5.0)  # 610 / 122
    # Stufe 2 mit 50 % statt 75 %: Faktor = 5 / (0,5 · 2) = 5 -> B 10 mmol, Y 20 mmol, THF 20 mL
    stufen, begrenzt = planen.plane(netz, r2, 3, n, [], ausbeuten={syntheseweg._inchikey(C): 50.0})
    assert not begrenzt and [s.e for s in stufen] == [r1, r2]
    s1, s2 = stufen
    assert s2.faktor == pytest.approx(5)
    o2 = dict(zip((r.name for r in s2.rows), kern.rechne(s2.rows).rows))
    assert o2["B"].n == pytest.approx(10) and o2["B"].mass == pytest.approx(1060)
    assert o2["Y"].n == pytest.approx(20) and o2["Y"].volume == pytest.approx(8)  # 20 mmol / 2,5 mol/L
    assert o2["THF"].volume == pytest.approx(20)
    assert s2.hinweise == []  # genau 5-mal ist noch nicht „mehr als 5-mal“
    # Stufe 1: B 10 mmol nötig, 80 % aus der eigenen Ausbeute: Faktor = 10 / (0,8 · 5) = 2,5
    assert s1.ausbeute == pytest.approx(80) and s1.noetig == pytest.approx(10) and s1.faktor == pytest.approx(2.5)
    o1 = dict(zip((r.name for r in s1.rows), kern.rechne(s1.rows).rows))
    assert o1["A"].n == pytest.approx(12.5) and o1["A"].mass == pytest.approx(1350)
    assert o1["X"].n == pytest.approx(18.75) and o1["X"].mass == pytest.approx(1875)  # 18,75 · 50 / 0,5
    assert o1["Kat"].n == pytest.approx(0.625) and o1["Kat"].eq == pytest.approx(0.05)  # 5 mol-% bleiben 5 mol-%
    assert o1["Toluol"].volume == pytest.approx(25)
    # Vorlagen unverändert
    assert r1.rows[0].value == 540 and r2.rows[0].value == 212 and r2.rows[1].value == 2
    # Anlegen: zwei neue geplante Reaktionen im selben Projekt, Ergebnisfelder leer
    neue = planen.lege_an(j, stufen, r2.projekt)
    assert [x.status for x in neue] == [kern.STATUS[0]] * 2 and {x.projekt for x in neue} == {r2.projekt}
    assert neue[0].rows[0].value == pytest.approx(1350) and neue[1].rows[0].value == pytest.approx(1060)
    assert neue[1].rows[-1].value is None and neue[1].rows[1].value == 2


def test_lies_ziel_und_hinweise(tmp_path):
    assert planen.lies_ziel("2 mmol", None) == 2 and planen.lies_ziel("1 g", 100.0) == 10 and planen.lies_ziel("", 5.0) == 0
    with pytest.raises(ValueError):
        planen.lies_ziel("viel", 100.0)
    with pytest.raises(ValueError, match="Molmasse"):
        planen.lies_ziel("5 mg", None)
    j, r1, r2 = beispiel(tmp_path)
    netz = syntheseweg.Netz(syntheseweg.baum(j, r2.projekt))
    klein = planen.plane(netz, r1, 4, 0.0005, [])[0][-1]  # 0,5 µmol
    assert any("kaum genau wägbar" in h and "Kat" in h for h in klein.hinweise)
    gross = planen.plane(netz, r1, 4, 400, [])[0][-1]  # 100-mal größer
    assert any("Kühlung" in h for h in gross.hinweise)
    ohne = planen.plane(netz, r1, 4, 4, [], ausbeuten={syntheseweg._inchikey(B): None})[0][-1]
    assert "Ausbeute" in ohne.fehler and ohne.faktor is None
    r2.rows[0].value = None  # Vorlage ohne Menge
    assert "fehlen Mengen" in planen.plane(netz, r2, 3, 1, [], aus={syntheseweg._inchikey(B)}, ausbeuten={syntheseweg._inchikey(C): 50.0})[0][-1].fehler


def test_zwischenprodukt_da_kreis_und_konvergent(tmp_path):
    j, r1, r2 = beispiel(tmp_path)
    netz = syntheseweg.Netz(syntheseweg.baum(j, r2.projekt))
    k = syntheseweg._inchikey(B)
    stufen, _ = planen.plane(netz, r2, 3, 5, [], aus={k}, ausbeuten={syntheseweg._inchikey(C): 50.0})
    assert [s.mitplanen for s in stufen] == [False, True] and stufen[0].noetig == pytest.approx(10) and stufen[0].faktor is None
    # Kreis C → A (Reaktion 3): endet, ohne Endlosschleife
    j.neu("Kreis", r2.projekt, rows=[stoff("C", E, 122.0, C, ref=True, given="mg", value=122), stoff("A", P, 108.0, A)])
    netz = syntheseweg.Netz(syntheseweg.baum(j, r2.projekt))
    assert len(planen.plane(netz, r2, 3, 5, [])[0]) == 3
    # Konvergent: B wird in einer zweiten Reaktion noch einmal gebraucht, die Mengen addieren sich (B zweimal als Edukt in Stufe 2)
    r2.rows.insert(1, stoff("B2", E, 106.0, B, given="eq", value=1))
    netz = syntheseweg.Netz(syntheseweg.baum(j, r2.projekt))
    b = [s for s in planen.plane(netz, r2, 4, 1, [], ausbeuten={syntheseweg._inchikey(C): 100.0})[0] if s.schluessel == k][0]
    assert b.noetig == pytest.approx(2)  # 1 mmol C bei 100 %: Vorlage liefert höchstens 2 mmol, Faktor 0,5; B 1 mmol + B2 1 mmol


def test_dialog_und_fenster(w, monkeypatch):  # noqa: F811
    j = w.journal
    p = kern.Projekt("P")
    j.projekte.append(p)
    r = j.neu("Einzeln", p.id, rows=[stoff("A", E, 108.0, A, ref=True, given="mg", value=540),
                                     stoff("B", P, 106.0, B, given="mg", value=424)], status=kern.STATUS[2])
    w._zeige_liste()

    def tippen(d):
        d.menge.setText("212 mg")  # 2 mmol B bei 80 % aus der Vorlage: Faktor 2 / 4 = 0,5
        assert d.stufen[0].faktor == pytest.approx(0.5) and d.anlegen.isEnabled()
        return True

    monkeypatch.setattr(planen.Dialog, "exec", tippen)
    w.plane_ansatz(r)
    neu = w.e
    assert neu is not r and neu.rows[0].value == pytest.approx(270) and r.rows[0].value == 540 and neu.status == kern.STATUS[0]


def test_zwei_stufen_anlegen(w, monkeypatch):  # noqa: F811
    r1 = w.journal.neu("Eins", rows=[stoff("A", E, 108.0, A, ref=True, given="mg", value=540), stoff("B", P, 106.0, B, given="mg", value=424)])
    r2 = w.journal.neu("Zwei", rows=[stoff("B", E, 106.0, B, ref=True, given="mg", value=212), stoff("C", P, 122.0, C, given="mg", value=122)])
    w._zeige_liste()
    w._oeffne(r2.id)
    monkeypatch.setattr(planen.Dialog, "exec", lambda d: d.menge.setText("61 mg") or True)  # 0,5 mmol C / 50 % = 1 mmol B / 80 % = 1,25 mmol A
    w.plane_ansatz(r2)
    neu = [x for x in w.journal.experimente.values() if x not in (r1, r2)]
    assert [x.rows[0].value for x in neu] == [pytest.approx(135), pytest.approx(106)] and w.e is None
    w._oeffne(r2.id)  # die Vorlage lässt sich gleich wieder öffnen
    assert w.e is r2
