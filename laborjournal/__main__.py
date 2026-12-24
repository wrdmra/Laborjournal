"""Start: ``laborjournal`` öffnet das Journal, ``laborjournal --peakwerk Datei`` eine Messung in Peakwerk."""

import os
import sys
import tempfile
import traceback
from pathlib import Path


def main() -> None:
    if sys.argv[1:2] == ["--peakwerk"]:
        del sys.argv[1]
        from peakwerk.app import main as peakwerk

        peakwerk()
        return
    from PySide6 import QtCore, QtGui, QtWidgets
    from peakwerk import style

    from . import fenster

    QtCore.QCoreApplication.setOrganizationName("laborjournal")
    QtCore.QCoreApplication.setApplicationName("laborjournal")
    app = QtWidgets.QApplication(sys.argv)
    app.setWindowIcon(QtGui.QIcon(str(Path(__file__).with_name("icon.png"))))
    style.apply(app)
    deutsch = QtCore.QTranslator(app)
    if deutsch.load("qtbase_de", QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(deutsch)

    def fehler(typ, wert, spur) -> None:
        text = "".join(traceback.format_exception(typ, wert, spur))
        if sys.stderr:
            sys.stderr.write(text)
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Critical, "Laborjournal", f"Das hat nicht geklappt:\n{wert}",
                                    parent=app.activeWindow())
        box.setDetailedText(text)
        box.exec()

    rauchtest = os.environ.get("LABORJOURNAL_SMOKE")
    if rauchtest:
        QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
        QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, tempfile.mkdtemp())
        ordner = Path(tempfile.mkdtemp())
    else:
        sys.excepthook = fehler
        dokumente = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DocumentsLocation)
        ordner = Path(fenster.einstellungen().value("journal", "") or Path(dokumente) / "Laborjournal")
    try:
        w = fenster.Hauptfenster(ordner)
    except OSError as e:  # schon offen oder Laufwerk fehlt
        QtWidgets.QMessageBox.critical(None, "Laborjournal", str(e))
        sys.exit(1)
    style.sheet(app, w)
    app.setStyleSheet(app.styleSheet() + fenster.STIL)
    w._zeige()  # Höhen der Tabellen mit der endgültigen Schrift messen
    w.show()
    if rauchtest:  # Build-Prüfung: Editor, Bericht und Backup laufen auch im gebauten Programm
        from peakwerk.mol.editor import EditorDialog

        from . import bericht, kern

        EditorDialog(w)
        w.neue_reaktion()
        w.tabelle.setze_ein(kern.Stoff(name="Ethanol", formula="C2H6O", smiles="CCO", given="g", value=1.0), kern.EDUKT)
        w.tabelle.setze_ein(kern.Stoff(name="Acetaldehyd", formula="C2H4O", smiles="CC=O"), kern.PRODUKT)
        bericht.schreibe_word(w.e, [], ordner / "bericht.docx")
        w.close()
        sys.exit(0 if (ordner / "bericht.docx").stat().st_size > 5000 else 1)
    QtCore.QTimer.singleShot(5000, w, w.backup_wenn_faellig)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
