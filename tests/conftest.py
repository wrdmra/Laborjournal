import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.name == "nt":  # ohne Fenster findet Qt unter Windows sonst keine Schrift, und PDFs blieben leer
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ["WINDIR"], "Fonts"))
from PySide6 import QtCore, QtWidgets  # noqa: E402

import pytest  # noqa: E402

QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, tempfile.mkdtemp())
QtCore.QStandardPaths.setTestModeEnabled(True)


@pytest.fixture(scope="session")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
