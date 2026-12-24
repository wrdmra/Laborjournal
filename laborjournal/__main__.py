"""Programmstart. ``LABORJOURNAL_SMOKE=<Messung>``: Selbsttest des gebauten Programms."""

import os
import sys
import tempfile
import traceback
from pathlib import Path


def main() -> None:
    from PySide6 import QtCore, QtGui, QtPdf, QtWidgets
    from peakwerk import style

    from . import fenster, sprache
    from .sprache import t

    QtCore.QCoreApplication.setOrganizationName("laborjournal")
    QtCore.QCoreApplication.setApplicationName("laborjournal")
    app = QtWidgets.QApplication(sys.argv)
    app.setWindowIcon(QtGui.QIcon(str(Path(__file__).with_name("icon.png"))))
    style.apply(app)
    def fehler(typ, wert, spur) -> None:
        text = "".join(traceback.format_exception(typ, wert, spur))
        if sys.stderr:
            sys.stderr.write(text)
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Critical, "Laborjournal", t("Das hat nicht geklappt:\n{wert}", wert=wert),
                                    parent=app.activeWindow())
        box.setDetailedText(text)
        box.exec()

    rauchtest = os.environ.get("LABORJOURNAL_SMOKE")
    if rauchtest:
        QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
        QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, tempfile.mkdtemp())
        ordner = Path(tempfile.mkdtemp(prefix="rauchtest-"))
    else:
        sys.excepthook = fehler
        dokumente = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DocumentsLocation)
        ordner = Path(fenster.einstellungen().value("journal", "") or Path(dokumente) / "Laborjournal")
    sprache.setze(fenster.einstellungen().value("sprache", "de"))  # vor dem ersten Fenster
    qt = QtCore.QTranslator(app)  # Qts eigene Knöpfe und Menüs; im Englischen stimmen sie schon
    if sprache.deutsch() and qt.load("qtbase_de", QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(qt)
    try:
        w = fenster.Hauptfenster(ordner)
    except OSError as e:  # schon offen oder Laufwerk fehlt
        QtWidgets.QMessageBox.critical(None, "Laborjournal", str(e))
        sys.exit(1)
    style.sheet(app, w)
    app.setStyleSheet(app.styleSheet() + fenster.STIL)
    w._zeige()  # Höhen der Tabellen mit der endgültigen Schrift messen
    w.show()
    if rauchtest:  # Build-Prüfung: Editor, Spektrum und Bericht laufen auch im gebauten Programm
        from peakwerk.mol.editor import EditorDialog

        from . import auswertung, bericht, kern

        EditorDialog(w)
        w.neue_reaktion()
        w.haenge_an([Path(rauchtest)])
        w.oeffne_datei(w.journal.dateien(w.e)[0])
        spektren = len(w.messung.inhalt.views[0].sets)
        w._zur_reaktion()
        w.tabelle.setze_ein(kern.Stoff(name="Ethanol", formula="C2H6O", smiles="CCO", given="g", value=1.0), kern.EDUKT)
        w.tabelle.setze_ein(kern.Stoff(name="Acetaldehyd", formula="C2H4O", smiles="CC=O"), kern.PRODUKT)
        dateien = w.journal.dateien(w.e)
        bilder = auswertung.spektrenbilder(dateien, {}, ordner, [], set())
        for datei in ("bericht.docx", "bericht.pdf"):
            bericht.schreibe(bericht.bloecke(w.e, dateien, [], bilder), ordner / datei)
        w.close()
        pdf = QtPdf.QPdfDocument(None)
        pdf.load(str(ordner / "bericht.pdf"))
        sys.exit(0 if (ordner / "bericht.docx").stat().st_size > 5000 and spektren and bilder
                 and "Ethanol" in pdf.getAllText(0).text()
                 and kern.bilde_name(kern.Stoff(smiles="CC(S)CC(S)c1ccccc1")) == "1-phenylbutane-1,3-dithiol" else 1)
    QtCore.QTimer.singleShot(1000, w, w.lade_vor)
    QtCore.QTimer.singleShot(5000, w, w.backup_wenn_faellig)
    if getattr(sys, "frozen", False):  # nur das installierte Programm aktualisiert sich
        QtCore.QTimer.singleShot(3000, w, w.suche_update)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
