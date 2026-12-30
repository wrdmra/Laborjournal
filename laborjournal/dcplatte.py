"""DC-Platte zu einem DC-Eintrag: zeichnen (auch über einem Foto), Rf-Werte ablesen, kleines Bild für den Bericht.

Gespeichert werden nur Verhältnisse: je Fleck ``[Bahn, Rf, x]`` (``x`` als Anteil der Fotobreite, -1 = mitten in der Bahn),
``linien`` = [Front, Start] als Anteil der Fotohöhe von oben, ``bahn_x`` = Lage der Bahnen auf dem Foto."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets
from peakwerk import ui

from . import kern, sprache
from .sprache import t

Qt = QtCore.Qt
BAHNEN = (sprache.merke("E"), sprache.merke("Co"), sprache.merke("R"))  # Edukt, Co-Spot, Reaktion
LINIEN = (0.1, 0.85)  # Front und Start der gezeichneten Platte
NAH = 9  # Bildpunkte: so genau muss man einen Fleck oder eine Linie treffen


def namen(d: kern.DC) -> list[str]:
    return d.bahnen or list(BAHNEN)


def anzeige(bahn: str) -> str:
    """Die vorgegebenen Namen werden deutsch gespeichert und übersetzt, eigene bleiben, wie sie sind."""
    return t(bahn) if bahn in BAHNEN else bahn


def zahl(rf: float) -> str:
    return sprache.komma(f"{rf:.2f}")


def rf_text(d: kern.DC) -> str:
    """„E 0,60; Co 0,60/0,35; R 0,35“; leer ohne Flecken."""
    teile = []
    for i, n in enumerate(namen(d)):
        if werte := sorted((f[1] for f in d.flecken if f[0] == i), reverse=True):
            teile.append(f"{anzeige(n)} {'/'.join(map(zahl, werte))}".strip())
    return "; ".join(teile)


def von_der_platte(d: kern.DC) -> bool:
    """Rf-Feld leer oder so, wie die Platte es in einer der beiden Sprachen geschrieben hat."""
    if not d.rf:
        return True
    for code in sprache.SPRACHEN:
        with sprache.fuer_bericht(code):
            if d.rf == rf_text(d):
                return True
    return False


def rf_aus(y: float, linien) -> float:
    front, start = linien
    return round(min(1.0, max(0.0, (start - y) / (start - front))), 3)


def _bahn_x(d: kern.DC, foto: bool) -> list[float]:
    n = len(namen(d))
    return d.bahn_x if foto and len(d.bahn_x) == n else [(i + 0.5) / n for i in range(n)]


def _linien(d: kern.DC, foto: bool):
    return d.linien if foto and len(d.linien) == 2 else LINIEN


def fleck_ort(d: kern.DC, f: list, flaeche: QtCore.QRectF, foto: bool) -> QtCore.QPointF:
    front, start = _linien(d, foto)
    x = f[2] if foto and f[2] >= 0 else _bahn_x(d, foto)[f[0]]
    return QtCore.QPointF(flaeche.left() + x * flaeche.width(), flaeche.top() + (start - f[1] * (start - front)) * flaeche.height())


def male(p: QtGui.QPainter, d: kern.DC, flaeche: QtCore.QRectF, foto: QtGui.QImage | None = None, mit_rf: bool = True) -> None:
    hat_foto = foto is not None
    p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    if hat_foto:
        p.drawImage(flaeche, foto)
    else:
        p.fillRect(flaeche, QtGui.QColor("white"))
        p.setPen(QtGui.QPen(QtGui.QColor("#777777"), 1))
        p.drawRect(flaeche)
    schrift = QtGui.QFont("Arial")
    schrift.setPixelSize(12)
    p.setFont(schrift)

    def schild(mitte: QtCore.QPointF, text: str, breite: float = 80) -> None:
        text = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(breite))
        kasten = QtCore.QRectF(0, 0, p.fontMetrics().horizontalAdvance(text) + 6, 15)
        kasten.moveCenter(mitte)
        if hat_foto:
            p.fillRect(kasten, QtGui.QColor(255, 255, 255, 215))
        p.setPen(QtGui.QColor("black"))
        p.drawText(kasten, Qt.AlignmentFlag.AlignCenter, text)

    linien = _linien(d, hat_foto)
    for anteil, art, titel in zip(linien, (Qt.PenStyle.DashLine, Qt.PenStyle.SolidLine), (t("Front"), t("Start"))):
        y = flaeche.top() + anteil * flaeche.height()
        # auf dem Foto in Farbe mit weißem Rand, sonst auf dunklen Platten unsichtbar
        for farbe, dicke, stil in ([("white", 3, Qt.PenStyle.SolidLine), ("#1f6c9f", 1.5, art)] if hat_foto else [("black", 1, art)]):
            p.setPen(QtGui.QPen(QtGui.QColor(farbe), dicke, stil))
            p.drawLine(QtCore.QPointF(flaeche.left(), y), QtCore.QPointF(flaeche.right(), y))
        schild(QtCore.QPointF(flaeche.left() + 20, y - 9), titel)
    start_y = flaeche.top() + linien[1] * flaeche.height()
    for x, n in zip(_bahn_x(d, hat_foto), namen(d)):
        px = flaeche.left() + x * flaeche.width()
        p.setPen(QtGui.QPen(QtGui.QColor("black"), 1))
        p.drawLine(QtCore.QPointF(px, start_y - 4), QtCore.QPointF(px, start_y + 4))
        schild(QtCore.QPointF(px, start_y + 15), anzeige(n), flaeche.width() / len(namen(d)) - 6)
    for f in d.flecken:
        ort = fleck_ort(d, f, flaeche, hat_foto)
        if hat_foto:  # nur ein Ring, damit der echte Fleck sichtbar bleibt
            p.setBrush(Qt.BrushStyle.NoBrush)
            for farbe, dicke in (("white", 4), ("#1f6c9f", 2)):
                p.setPen(QtGui.QPen(QtGui.QColor(farbe), dicke))
                p.drawEllipse(ort, 7, 6)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor("#333333"))
            p.drawEllipse(ort, 7, 5)
        if mit_rf:
            schild(ort + QtCore.QPointF(24, 0), zahl(f[1]))
        p.setBrush(Qt.BrushStyle.NoBrush)


def bild(d: kern.DC) -> QtGui.QImage:
    """Kleines Bild der gezeichneten Platte für den Bericht, dreifach aufgelöst; Größe in Punkten = Bildpunkte / 3."""
    b, h = 80 * max(2, len(namen(d))), 210  # je Bahn Platz für den Rf-Wert daneben
    img = QtGui.QImage(3 * (b + 2), 3 * (h + 2), QtGui.QImage.Format.Format_RGB32)
    img.setDevicePixelRatio(3)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    male(p, d, QtCore.QRectF(1, 1, b, h))
    p.end()
    img.setDevicePixelRatio(1)
    return img


class Platte(QtWidgets.QWidget):
    """Klick setzt einen Fleck, Ziehen verschiebt, Rechtsklick entfernt. Auf dem Foto lassen sich auch Linien und Bahnen ziehen."""

    geaendert = QtCore.Signal()

    def __init__(self, d: kern.DC) -> None:
        super().__init__()
        self.d, self.foto, self._zug, self._frei = d, None, None, True
        self.setMinimumSize(440, 440)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def flaeche(self) -> QtCore.QRectF:
        platz = QtCore.QRectF(self.rect()).adjusted(8, 8, -8, -8)
        if self.foto is None:
            b = min(platz.width(), max(220, 90 * len(namen(self.d))))
            return QtCore.QRectF(platz.center().x() - b / 2, platz.top(), b, platz.height())
        g = QtCore.QSizeF(self.foto.size()).scaled(platz.size(), Qt.AspectRatioMode.KeepAspectRatio)
        r = QtCore.QRectF(QtCore.QPointF(), g)
        r.moveCenter(platz.center())
        return r

    def paintEvent(self, _) -> None:
        male(QtGui.QPainter(self), self.d, self.flaeche(), self.foto)

    def vorher(self) -> None:
        """Vor jeder Änderung: Ist das Rf-Feld leer oder stammt es von der Platte, darf es mitgehen."""
        self._frei = von_der_platte(self.d)
        self.d.bahnen = list(namen(self.d))

    def nachher(self) -> None:
        if self._frei:
            self.d.rf = rf_text(self.d)
        self.update()
        self.geaendert.emit()

    def _anteil(self, punkt: QtCore.QPointF) -> tuple[float, float]:
        r = self.flaeche()
        return (min(1.0, max(0.0, (punkt.x() - r.left()) / r.width())), min(1.0, max(0.0, (punkt.y() - r.top()) / r.height())))

    def _fleck(self, punkt: QtCore.QPointF) -> list | None:
        r, hat_foto = self.flaeche(), self.foto is not None
        abstand = [(QtCore.QLineF(punkt, fleck_ort(self.d, f, r, hat_foto)).length(), i) for i, f in enumerate(self.d.flecken)]
        kleinster = min(abstand, default=(NAH + 1, 0))
        return self.d.flecken[kleinster[1]] if kleinster[0] <= NAH else None

    def _setze(self, f: list, punkt: QtCore.QPointF) -> None:
        x, y = self._anteil(punkt)
        hat_foto = self.foto is not None
        lagen = _bahn_x(self.d, hat_foto)
        f[:] = [min(range(len(lagen)), key=lambda i: abs(lagen[i] - x)), rf_aus(y, _linien(self.d, hat_foto)),
                round(x, 3) if hat_foto else -1]

    def mousePressEvent(self, e) -> None:
        punkt, links = e.position(), e.button() == Qt.MouseButton.LeftButton
        self._zug = None
        f, r = self._fleck(punkt), self.flaeche()
        if e.button() == Qt.MouseButton.RightButton:
            if f is not None:
                self.vorher()
                self.d.flecken.remove(f)
                self.nachher()
            return
        if not links:
            return
        if f is not None:
            self._zug = ("fleck", f)
            return
        if self.foto is not None:
            linien = _linien(self.d, True)
            start_y = r.top() + linien[1] * r.height()
            for i, x in enumerate(_bahn_x(self.d, True)):  # Bahnname unter der Startlinie
                if abs(punkt.x() - r.left() - x * r.width()) <= 2 * NAH and NAH < punkt.y() - start_y <= 26:
                    self._zug = ("bahn", i)
                    return
            for i, anteil in enumerate(linien):
                if abs(punkt.y() - r.top() - anteil * r.height()) <= NAH:
                    # erst die Bewegung entscheidet: ziehen verschiebt die Linie, bloßes Klicken setzt einen Fleck darauf
                    orte = [(f, fleck_ort(self.d, f, r, True)) for f in self.d.flecken if f[2] >= 0]
                    self._zug = ("linie", i, punkt, orte)
                    return
        if r.contains(punkt):
            self._neu(punkt)

    def _neu(self, punkt: QtCore.QPointF) -> None:
        self.vorher()
        f: list = []
        self._setze(f, punkt)
        self.d.flecken.append(f)
        self._zug = ("fleck", f)
        self.nachher()

    def mouseMoveEvent(self, e) -> None:
        if not self._zug:
            return
        art, was, punkt = self._zug[0], self._zug[1], e.position()
        x, y = self._anteil(punkt)
        if art == "linie" and len(self._zug) == 4 and abs(punkt.y() - self._zug[2].y()) < QtWidgets.QApplication.startDragDistance():
            return
        self.vorher()
        if art == "fleck":
            self._setze(was, punkt)
        elif art == "bahn":
            self.d.bahn_x = list(_bahn_x(self.d, True))
            self.d.bahn_x[was] = round(x, 3)
        else:
            _, i, _, orte = self._zug
            self._zug = ("linie", i, QtCore.QPointF(-1e6, -1e6), orte)  # ab jetzt wird gezogen
            linien = list(_linien(self.d, True))
            # Front bleibt über dem Start, sonst gäbe es keinen Rf-Wert
            linien[i] = round(min(y, linien[1] - 0.05) if i == 0 else max(y, linien[0] + 0.05), 3)
            self.d.linien = linien
            for f, ort in orte:  # Flecken bleiben auf dem Foto liegen, ihr Rf-Wert ändert sich
                f[1] = rf_aus(self._anteil(ort)[1], linien)
        self.nachher()

    def mouseReleaseEvent(self, e) -> None:
        if self._zug and self._zug[0] == "linie" and self._zug[2].x() > -1e6:
            self._neu(self._zug[2])
        self._zug = None


class PlattenDialog(QtWidgets.QDialog):
    """Ändert den Eintrag sofort; gespeichert wird wie überall von selbst."""

    geaendert = QtCore.Signal()

    def __init__(self, parent, d: kern.DC, fotos: list[Path]) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("DC-Platte"))
        self.d, self.fotos = d, {p.name: p for p in fotos}
        self.platte = Platte(d)
        self.platte.geaendert.connect(self._geaendert)
        self.hintergrund = QtWidgets.QComboBox()
        self.hintergrund.addItem(t("Gezeichnete Platte"), "")
        for n in self.fotos:
            self.hintergrund.addItem(t("Foto: {name}", name=n), n)
        self.hintergrund.setCurrentIndex(max(0, self.hintergrund.findData(d.foto)))
        self.hintergrund.currentIndexChanged.connect(self._waehle_foto)
        self.hilfe = QtWidgets.QLabel(objectName="muted", wordWrap=True)
        self.bahnzeile = QtWidgets.QHBoxLayout()
        self.ergebnis = QtWidgets.QLabel(wordWrap=True, textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse,
                                         textFormat=Qt.TextFormat.PlainText)
        self.ergebnis.setMinimumHeight(3 * self.fontMetrics().lineSpacing())  # sonst springt die Platte beim Klicken
        self.uebernehmen = ui.button(t("Werte der Platte übernehmen"), self._uebernimm, t("Ersetzt den Text im Feld Rf-Werte"))
        fertig = ui.button(t("Fertig"), self.accept, primary=True)
        lay = QtWidgets.QVBoxLayout(self)
        kopf = ui.row(QtWidgets.QLabel(t("Hintergrund")), self.hintergrund)
        kopf.addStretch(1)
        lay.addLayout(kopf)
        lay.addWidget(self.hilfe)
        lay.addWidget(self.platte, 1)
        lay.addLayout(self.bahnzeile)
        lay.addWidget(self.ergebnis)
        unten = QtWidgets.QHBoxLayout()
        unten.addWidget(self.uebernehmen)
        unten.addStretch(1)
        unten.addWidget(fertig)
        lay.addLayout(unten)
        self._zeige_bahnen()
        for knopf in self.findChildren(QtWidgets.QPushButton):
            knopf.setAutoDefault(False)  # Eingabetaste im Bahnnamen soll das Fenster nicht schließen
        self._lade_foto()
        self.resize(560, 700)

    def _lade_foto(self) -> None:
        from . import bericht

        pfad = self.fotos.get(self.d.foto)
        bild_ = bericht.lade_bild(pfad, 1400, 1400) if pfad else None
        self.platte.foto = None if bild_ is None or bild_.isNull() else bild_
        # shortcut: Platte im Foto gerade angenommen (Linien waagerecht), Entzerren erst, wenn schiefe Fotos stören
        self.hilfe.setText(t("Klick setzt einen Fleck, Ziehen verschiebt, Rechtsklick entfernt.")
                           + (" " + t("Startlinie, Front und die Namen der Bahnen auf das Foto ziehen.") if self.platte.foto else ""))
        self.platte.update()
        self._zeige_rf()

    def _waehle_foto(self) -> None:
        self.d.foto = self.hintergrund.currentData()
        self._lade_foto()
        self.geaendert.emit()

    def _zeige_bahnen(self) -> None:
        while item := self.bahnzeile.takeAt(0):
            if w := item.widget():
                w.hide()
                w.deleteLater()
        self.bahnzeile.addWidget(QtWidgets.QLabel(t("Bahnen")))
        self.felder = []
        for i, n in enumerate(namen(self.d)):
            feld = QtWidgets.QLineEdit(anzeige(n))
            feld.setMinimumWidth(30)
            feld.textEdited.connect(lambda text, i=i: self._benenne(i, text))
            self.bahnzeile.addWidget(feld, 1)
            self.felder.append(feld)
        for text, fn, tipp in (("+", self._mehr, t("Bahn hinzufügen")), ("−", self._weniger, t("Letzte Bahn entfernen"))):
            knopf = ui.button(text, fn, tipp)
            knopf.setAutoDefault(False)
            knopf.setAccessibleName(tipp)
            self.bahnzeile.addWidget(knopf)

    def _benenne(self, i: int, text: str) -> None:
        self.platte.vorher()
        self.d.bahnen[i] = next((b for b in BAHNEN if text.strip() == t(b)), text.strip())
        self.platte.nachher()

    def _mehr(self) -> None:
        if len(namen(self.d)) >= 8:
            return
        self.platte.vorher()
        if len(self.d.bahn_x) == len(self.d.bahnen):
            self.d.bahn_x.append(min(0.97, round(self.d.bahn_x[-1] + 0.1, 3)))
        self.d.bahnen.append(str(len(self.d.bahnen) + 1))
        self.platte.nachher()
        self._zeige_bahnen()

    def _weniger(self) -> None:
        letzte = len(namen(self.d)) - 1
        if not letzte or any(f[0] == letzte for f in self.d.flecken) and QtWidgets.QMessageBox.question(
                self, t("Bahn entfernen"), t("Die letzte Bahn samt ihren Flecken entfernen?")) != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        self.platte.vorher()
        self.d.flecken[:] = [f for f in self.d.flecken if f[0] != letzte]
        del self.d.bahnen[letzte], self.d.bahn_x[letzte:]
        self.platte.nachher()
        self._zeige_bahnen()

    def _geaendert(self) -> None:
        self._zeige_rf()
        self.geaendert.emit()

    def _zeige_rf(self) -> None:
        text = rf_text(self.d)
        von_hand = not von_der_platte(self.d)
        self.ergebnis.setText(t("Im Feld Rf-Werte steht von Hand: „{hand}“ (bleibt so). Von der Platte: {platte}", hand=self.d.rf, platte=text or "–")
                              if von_hand else t("Rf-Werte: {werte}", werte=text or "–"))
        self.uebernehmen.setVisible(von_hand and bool(text))

    def _uebernimm(self) -> None:
        self.d.rf = rf_text(self.d)
        self._geaendert()
