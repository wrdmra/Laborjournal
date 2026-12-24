"""Erwartete Massen"""

import pytest
from PySide6 import QtWidgets
from test_fenster import w  # noqa: F401 – Fixture

from laborjournal import kern, massen
from laborjournal.kern import Stoff

KOFFEIN = Stoff(name="Koffein", smiles="Cn1cnc2c1c(=O)n(C)c(=O)n2C", formula="C8H10N4O2", role=kern.PRODUKT)
THEOPHYLLIN = Stoff(name="Theophyllin", formula="C7H8N4O2", role=kern.EDUKT)


def test_koffein():
    """Von Hand: M = 8·12 + 10·1,0078250 + 4·14,0030740 + 2·15,9949146 = 194,0804; Elektron 0,00055."""
    m = massen.masse(KOFFEIN)
    assert m.formel == "C8H10N4O2"
    assert {i: round(v, 4) for i, v in m.ionen} == {"[M+H]+": 195.0877, "[M+Na]+": 217.0696, "[M+K]+": 233.0435,
                                                    "[M+NH4]+": 212.1142, "[M-H]-": 193.0731, "M": 194.0804}


def test_salze_und_fehlende_formel():
    salz = massen.masse(Stoff(name="x", formula="C8H10N4O2·HCl", role=kern.PRODUKT))
    assert salz.formel == "C8H10N4O2" and "Salz" in salz.hinweis
    assert massen.masse(Stoff(formula="CuSO4·5H2O")).formel == "CuO4S"
    [(ion, wert)] = massen.masse(Stoff(smiles="C[N+](C)(C)C.[I-]")).ionen  # 127 (I) ist schwerer als 74 (NMe4)
    assert ion == "M-" and wert == pytest.approx(126.9050, abs=1e-4)
    [(ion, wert)] = massen.masse(Stoff(smiles="CCCC[N+](CCCC)(CCCC)CCCC.[Cl-]")).ionen
    assert ion == "M+" and wert == pytest.approx(242.2842, abs=1e-4)
    assert not massen.masse(Stoff(name="leer")).ionen and "fehlt" in massen.masse(Stoff(name="leer")).hinweis
    assert "nicht lesbar" in massen.masse(Stoff(formula="R-OH")).hinweis


def test_zuordnung():
    m = [massen.masse(KOFFEIN), massen.masse(THEOPHYLLIN)]
    assert massen.zuordnung("195,0879", m).startswith("Passt zum Produkt: [M+H]+ von Koffein, Abweichung +")
    assert massen.zuordnung("181.0720", m).startswith("Das ist noch Edukt: [M+H]+ von Theophyllin")
    assert "Passt zu keinem" in massen.zuordnung("300,0000", m)
    assert "drei Nachkommastellen" in massen.zuordnung("195", m) and massen.zuordnung("", m) == ""
    gleich = [massen.masse(KOFFEIN), massen.masse(Stoff(name="Isomer", formula="C8H10N4O2", role=kern.EDUKT))]
    assert "auch ein Edukt passt" in massen.zuordnung("195,0877", gleich)


def test_knopf(w, monkeypatch):  # noqa: F811
    w.neue_reaktion()
    w.tabelle.setze_ein(KOFFEIN, kern.PRODUKT)
    offen = []

    def zeige(d):
        d.tabelle.cellClicked.emit(1, 0)
        offen.append(QtWidgets.QApplication.clipboard().text())

    monkeypatch.setattr(massen.Dialog, "exec", zeige)
    next(b for b in w.analytik.findChildren(QtWidgets.QPushButton) if b.text() == "Erwartete Massen …").click()
    assert offen == ["195,0877"]
