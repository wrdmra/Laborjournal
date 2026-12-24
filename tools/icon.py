"""Programmsymbol zeichnen: laborjournal/icon.png und tools/icon.ico."""
from pathlib import Path

from PySide6 import QtCore, QtGui, QtSvg

SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="8" y="4" width="48" height="56" rx="7" fill="#1f6c9f"/><rect x="8" y="4" width="9" height="56" rx="4" fill="#164f75"/>
<path d="M32 16h10M34 16v12L25.500 45a3 3 0 0 0 2.700 4.400h17.600a3 3 0 0 0 2.700-4.400L40 28V16" fill="none" stroke="#fff"
 stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><path d="M30 39h14l3 7H27z" fill="#e1f3fe"/></svg>"""
wurzel = Path(__file__).parents[1]
app = QtGui.QGuiApplication([])
bild = QtGui.QImage(256, 256, QtGui.QImage.Format.Format_ARGB32)
bild.fill(QtCore.Qt.GlobalColor.transparent)
maler = QtGui.QPainter(bild)
QtSvg.QSvgRenderer(SVG).render(maler)
maler.end()
assert bild.save(str(wurzel / "laborjournal/icon.png")) and bild.save(str(wurzel / "tools/icon.ico"))
