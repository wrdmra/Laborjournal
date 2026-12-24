"""Ansatzzettel zum Ausdrucken und gezeichnete DC-Platte."""

from dataclasses import asdict

from PySide6 import QtCore, QtGui, QtPdf, QtTest
from test_fenster import w  # noqa: F401 – Fixture

from laborjournal import bericht, dcplatte, fenster, kern
from laborjournal.kern import Stoff

Q = QtCore.Qt


def test_ansatzzettel_schneidet_nichts_ab(w, monkeypatch):  # noqa: F811
    geoeffnet = []
    monkeypatch.setattr(fenster.QtGui.QDesktopServices, "openUrl", lambda url: geoeffnet.append(url.toLocalFile()) or True)
    w.neue_reaktion()
    w.titel.setText("Veresterung")
    w.tabelle.setze_ein(Stoff(name="Salicylsäure", formula="C7H6O3", given="g", value=1.0), kern.EDUKT)

    def seiten():
        w.drucke_zettel()
        doc = QtPdf.QPdfDocument(None)
        doc.load(geoeffnet[-1])
        return [doc.getAllText(i).text() for i in range(doc.pageCount())]

    [s] = seiten()
    assert "Veresterung" in s and "tatsächlich" in s and "1,00 g" in s and "Notizen" in s and "Durchführung" not in s
    for i in range(30):
        w.tabelle.setze_ein(Stoff(name=f"Reagenz{i:02d}", formula="H2O", given="g", value=1.0), kern.REAGENZ)
    w.text.setPlainText("\n".join(f"Zeile{i:03d}" for i in range(80)))
    # shortcut: QtPdf liest auf Folgeseiten nicht allen Text zurück, deshalb Inhalt am Zettel und nur die Seitenzahl am PDF
    b = bericht.ansatzzettel(w.e)
    tabelle = next(a[0] for art, *a in b if art == "tabelle")
    assert len(tabelle) == 32 and ("text", w.e.text) in b and b[-1] == ("linien",)
    assert len(seiten()) > 1


def test_platte_klicken_ziehen_entfernen(app):
    d = kern.DC()
    p = dcplatte.Platte(d)
    p.resize(440, 440)

    def ort(bahn, rf):
        return dcplatte.fleck_ort(d, [bahn, rf, -1], p.flaeche(), False).toPoint()

    QtTest.QTest.mouseClick(p, Q.MouseButton.LeftButton, pos=ort(0, 0.6))
    QtTest.QTest.mouseClick(p, Q.MouseButton.LeftButton, pos=ort(1, 0.6))
    QtTest.QTest.mouseClick(p, Q.MouseButton.LeftButton, pos=ort(1, 0.35))
    assert [f[0] for f in d.flecken] == [0, 1, 1] and abs(d.flecken[2][1] - 0.35) < 0.01
    assert d.rf == dcplatte.rf_text(d) and d.rf.startswith("E 0,6") and "Co 0,6" in d.rf
    QtTest.QTest.mouseClick(p, Q.MouseButton.RightButton, pos=ort(1, d.flecken[2][1]))
    assert len(d.flecken) == 2
    # unter dem Start und über der Front bleibt Rf zwischen 0 und 1
    QtTest.QTest.mouseClick(p, Q.MouseButton.LeftButton, pos=QtCore.QPoint(ort(2, 0).x(), 12))
    assert d.flecken[-1][1] == 1.0
    d.rf = "von Hand 0,5"
    QtTest.QTest.mouseClick(p, Q.MouseButton.LeftButton, pos=ort(2, 0.2))
    assert d.rf == "von Hand 0,5"


def test_platte_auf_foto_und_im_bericht(w, tmp_path):  # noqa: F811
    d = kern.DC(linien=[0.1, 0.9], foto="dc.png")
    p = dcplatte.Platte(d)
    p.foto = QtGui.QImage(400, 400, QtGui.QImage.Format.Format_RGB32)
    p.foto.fill(Q.GlobalColor.lightGray)
    p.resize(440, 440)  # 8 px Rand: das Foto füllt 424 × 424

    def punkt(x, y):
        return QtCore.QPoint(8 + round(x * 424), 8 + round(y * 424))

    QtTest.QTest.mouseClick(p, Q.MouseButton.LeftButton, pos=punkt(0.5, 0.5))
    [[bahn, rf, x]] = d.flecken  # (0,9 − 0,5) / (0,9 − 0,1); auf ganze Bildpunkte gerundet
    assert bahn == 1 and abs(rf - 0.5) < 0.005 and abs(x - 0.5) < 0.003
    QtTest.QTest.mousePress(p, Q.MouseButton.LeftButton, pos=punkt(0.3, 0.1))
    QtTest.QTest.mouseMove(p, punkt(0.3, 0.3))
    QtTest.QTest.mouseRelease(p, Q.MouseButton.LeftButton, pos=punkt(0.3, 0.3))
    assert d.linien == [0.3, 0.9] and len(d.flecken) == 1
    assert abs(d.flecken[0][1] - 0.667) < 0.006 and d.rf == "Co 0,67"  # Fleck bleibt liegen: 0,4 / 0,6
    # Klick ohne Ziehen auf die Startlinie setzt Rf 0
    QtTest.QTest.mouseClick(p, Q.MouseButton.LeftButton, pos=punkt(0.83, 0.9))
    assert d.flecken[-1][:2] == [2, 0.0]

    alt = kern.Experiment.from_dict({"id": "x", "dc": [{"rf": "0,4"}]})
    assert alt.dc[0].flecken == [] and alt.dc[0].rf == "0,4"
    assert kern.Experiment.from_dict(asdict(kern.Experiment("y", dc=[d]))).dc[0] == d

    w.neue_reaktion()
    w.e.dc.append(d)
    b = bericht.bloecke(w.e, [])
    assert [a[0] for art, *a in b if art == "platte"] == [d]
    for endung in ("pdf", "docx", "md"):
        bericht.schreibe(b, tmp_path / f"b.{endung}")
    assert "(<b-dc.png>)" in (tmp_path / "b.md").read_text(encoding="utf-8") and (tmp_path / "b-dc.png").stat().st_size > 500
