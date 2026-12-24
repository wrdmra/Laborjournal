"""Menü „Papierkorb“: gelöschte Reaktionen und entfernte Messungen zurückholen. Endgültig gelöscht wird hier nichts."""

from __future__ import annotations

import json
import os
import re
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6 import QtCore, QtWidgets
from peakwerk import ui
from peakwerk.fileio import write_text

from . import bericht, kern, sprache
from .kern import MARKE, NMR_AUSWERTUNG, Experiment, Journal
from .sprache import t

_MESSKORB = re.compile(r"(LJ-\d+)-Daten-(\d{8}-\d{6})-\d+")
BILD = QtCore.QSize(520, 130)


@dataclass
class Eintrag:
    korb: Path
    zeit: datetime
    e: Experiment | None  # die gelöschte Reaktion bzw. die, zu der die Messung gehört (None: liegt selbst im Papierkorb)
    nummer: str
    datei: Path | None = None  # None: der Eintrag ist eine ganze Reaktion
    bezeichnung: str = ""


def _json(datei: Path) -> dict:
    try:
        d = json.loads(datei.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _zeit(marke: dict, sonst: datetime) -> datetime:
    try:
        return datetime.fromisoformat(marke["zeit"]).replace(tzinfo=None)
    except (KeyError, TypeError, ValueError):  # vor dieser Version gelöscht
        return sonst


def eintraege(journal: Journal) -> list[Eintrag]:
    """Neuestes zuerst; nicht Lesbares bleibt unangetastet liegen und fehlt in der Liste."""
    liste = []
    for korb in (journal.ordner / "Papierkorb").glob("*"):
        marke = _json(korb / MARKE)
        if m := _MESSKORB.fullmatch(korb.name):
            dateien = [p for p in korb.iterdir() if p.name not in (MARKE, NMR_AUSWERTUNG)
                       and not (p.suffix == ".aprog" and p.with_suffix("").exists())]
            if not dateien:  # schon zurückgeholt
                continue
            # nach dem Anlegedatum: eine zurückgeholte Reaktion kann eine neue Nummer haben
            passend = sorted((e for e in journal.experimente.values() if e.angelegt == marke.get("angelegt")),
                             key=lambda e: e.id != m[1])
            e = passend[0] if passend else None if marke else journal.experimente.get(m[1])
            liste.append(Eintrag(korb, _zeit(marke, datetime.strptime(m[2], "%Y%m%d-%H%M%S")), e,
                                 e.id if e else m[1], dateien[0], marke.get("bezeichnung", "")))
        elif (korb / "reaktion.json").is_file():
            try:
                e = Experiment.from_dict(json.loads((korb / "reaktion.json").read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError, AttributeError):
                continue
            e.id = korb.name
            liste.append(Eintrag(korb, _zeit(marke, datetime.fromtimestamp(korb.stat().st_mtime)), e, e.id))
    return sorted(liste, key=lambda x: x.zeit, reverse=True)


def hole_zurueck(journal: Journal, x: Eintrag) -> tuple[Experiment, str]:
    """Die betroffene Reaktion und, falls etwas anders liegt als früher, ein Hinweis dazu."""
    return _messung(journal, x) if x.datei else _reaktion(journal, x)


def _reaktion(journal: Journal, x: Eintrag) -> tuple[Experiment, str]:
    e, hinweise = x.e, []
    if e.id in journal.experimente or (journal._basis / e.id).exists():
        e.id = journal.freie_nummer()
        hinweise.append(t("Die Nummer {alt} ist inzwischen vergeben, die Reaktion heißt jetzt {neu}.", alt=x.nummer, neu=e.id))
    os.rename(x.korb, journal._basis / e.id)
    journal.experimente[e.id] = e
    (journal._basis / e.id / MARKE).unlink(missing_ok=True)
    # bei beschädigter projekte.json ist das Projekt nicht wirklich weg
    if e.projekt and not journal.pfad(e.projekt) and "projekte.json" not in journal._beschaedigt:
        e.projekt = ""
        journal.speichere(e)
        hinweise.append(t("Ihr Projekt gibt es nicht mehr, die Reaktion liegt jetzt ohne Projekt."))
    return e, " ".join(hinweise)


def _umbenannt(wert, alt: Path, neu: Path):
    """Alle Pfade in einer Auswertung, die auf die Messung ``alt`` zeigen, auf ``neu`` umschreiben."""
    if isinstance(wert, dict):
        return {k: _umbenannt(v, alt, neu) for k, v in wert.items()}
    if isinstance(wert, list):
        return [_umbenannt(v, alt, neu) for v in wert]
    if isinstance(wert, str) and Path(wert).is_relative_to(alt):
        return str(neu / Path(wert).relative_to(alt))
    return wert


def _auswertung_zurueck(korb: Path, ablage: Path, alt: str, neu: str) -> None:
    def lies(datei: Path) -> tuple[dict, Path]:
        d = json.loads(datei.read_text(encoding="utf-8"))
        return d, Path(d.get("base", ablage)).parent  # Ordner der Reaktion, als gespeichert wurde

    def schreibe(datei: Path, d: dict) -> None:
        ablage.mkdir(exist_ok=True)
        write_text(datei, json.dumps(d, ensure_ascii=False, indent=1))

    einzeln, ziel = korb / f"{alt}.aprog", ablage / f"{neu}.aprog"
    if einzeln.exists() and not ziel.exists():
        d, ordner = lies(einzeln)
        schreibe(ziel, _umbenannt(d, ordner / "Daten" / alt, ordner / "Daten" / neu))
        einzeln.unlink()
    gemeinsam, ziel = korb / NMR_AUSWERTUNG, ablage / NMR_AUSWERTUNG
    if not gemeinsam.exists():
        return
    d, ordner = lies(gemeinsam)
    meine = [s for s in d.get("nmr") or [] if Path(s["path"]).is_relative_to(ordner / "Daten" / alt)]
    if not meine:
        return
    if not ziel.exists():
        schreibe(ziel, _umbenannt(d, ordner / "Daten" / alt, ordner / "Daten" / neu))
        return
    jetzt, heute = lies(ziel)  # nur ergänzen: die übrigen Spektren sind seither vielleicht weiter ausgewertet
    meine = _umbenannt(meine, ordner / "Daten" / alt, heute / "Daten" / neu)
    da = {s["path"] for s in jetzt["nmr"]}
    jetzt["nmr"] += [s for s in meine if s["path"] not in da]
    schreibe(ziel, jetzt)


def _messung(journal: Journal, x: Eintrag) -> tuple[Experiment, str]:
    e, hinweise = x.e, []
    daten = journal.daten(e)
    daten.mkdir(exist_ok=True)
    ziel = kern.freier_name(daten, x.datei.name, x.datei.is_dir())
    if ziel.name != x.datei.name:
        hinweise.append(t("„{alt}“ gibt es inzwischen wieder, die zurückgeholte Messung heißt „{neu}“.", alt=x.datei.name, neu=ziel.name))
    os.rename(x.datei, ziel)
    try:
        _auswertung_zurueck(x.korb, daten.parent / "Auswertung", x.datei.name, ziel.name)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        hinweise.append(t("Die Auswertung ließ sich nicht übernehmen, sie liegt noch in {ordner} ({fehler}).", ordner=x.korb, fehler=err))
    if x.bezeichnung:
        e.analysen[ziel.name] = x.bezeichnung
        journal.speichere(e)
    with suppress(OSError):
        (x.korb / MARKE).unlink(missing_ok=True)
        x.korb.rmdir()  # nur wenn leer
    return e, " ".join(hinweise)


class PapierkorbDialog(QtWidgets.QDialog):
    """Auswählen, was zurückkommen soll (``eintrag``). ``schema``: zeichnet das Reaktionsschema."""

    def __init__(self, parent, journal: Journal, schema) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Papierkorb"))
        self.eintraege, self.schema = eintraege(journal), schema
        self.liste = QtWidgets.QListWidget()
        self.liste.setStyleSheet("QListWidget::item { padding: 6px; }")
        for x in self.eintraege:
            wann = t("gelöscht am {zeit}", zeit=bericht.zeitpunkt(x.zeit.isoformat()))
            if x.datei:
                von = f"{kern.anzeigename(x.e)} ({x.nummer})" if x.e else x.nummer
                titel = " – ".join(filter(None, (x.bezeichnung, x.datei.name)))
                text = t("Messung: {titel}\naus {von} · {wann}", titel=titel, von=von, wann=wann)
                if not x.e:
                    text += "\n" + t("Zuerst die Reaktion zurückholen.")
            else:
                text = t("{name}\nReaktion {nr} · {wann}", name=kern.anzeigename(x.e), nr=x.nummer, wann=wann)
            self.liste.addItem(text)
        self.bild = QtWidgets.QLabel(alignment=QtCore.Qt.AlignmentFlag.AlignCenter, minimumSize=BILD)
        box = QtWidgets.QDialogButtonBox()
        self.knopf = box.addButton(t("Zurückholen"), box.ButtonRole.AcceptRole)
        box.addButton(t("Schließen"), box.ButtonRole.RejectRole)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(ui.muted(t("Gelöschte Reaktionen und entfernte Messungen. Sie bleiben hier, bis du sie zurückholst."
                                 if self.eintraege else "Der Papierkorb ist leer.")))
        lay.addWidget(self.liste, 1)
        lay.addWidget(self.bild)
        lay.addWidget(box)
        self.liste.currentRowChanged.connect(self._zeige)
        self.resize(600, 560)
        self.liste.setCurrentRow(0)
        self._zeige(self.liste.currentRow())

    @property
    def eintrag(self) -> Eintrag:
        return self.eintraege[self.liste.currentRow()]

    def _zeige(self, zeile: int) -> None:
        x = self.eintraege[zeile] if zeile >= 0 else None
        self.knopf.setEnabled(bool(x and x.e))
        if x and x.e and not x.datei:
            self.bild.setPixmap(self.schema(x.e, BILD))
        else:
            self.bild.clear()
