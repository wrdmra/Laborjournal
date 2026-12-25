"""Was aus der Spektrenansicht in den Bericht kommt: Zeilen für den Experimentalteil und Spektren als Bild.

NMR-Zeilen entstehen beim Erstellen des Berichts aus der gespeicherten Auswertung (nie veraltet, auch bei früheren Versionen);
die Zeilen der anderen Methoden legt die Spektrenansicht beim Speichern mit in der Auswertung ab."""

from __future__ import annotations

import json
from pathlib import Path

from peakwerk.fileio import write_text

from . import bedingungen, sprache
from .kern import NMR_AUSWERTUNG
from .sprache import t

SCHLUESSEL = "experimentalzeile"
BESTAETIGT = "bestaetigt"  # vom Menschen bestätigte Messbedingungen je Ansicht
UNBESTAETIGT = "unbestaetigt"  # Bedingungen, ohne die es noch keine Zeile gibt


def _lies(datei: Path) -> dict:
    d = json.loads(datei.read_text(encoding="utf-8"))
    if not isinstance(d, dict):
        raise ValueError(t("{name} ist keine Auswertung.", name=datei.name))
    return d


def fehlt(datei: Path) -> bool:
    """Auswertung aus einer früheren Version: ohne abgelegte Zeile oder ohne Angabe, was bestätigt ist."""
    try:
        d = _lies(datei)
    except (OSError, ValueError):
        return False
    return not d.get("nmr") and (SCHLUESSEL not in d or BESTAETIGT not in d)


def ablegen(w, datei: Path) -> None:
    """Fertige Zeilen der aufgebauten Reiter in die eben gespeicherte Auswertung schreiben."""
    if datei.name == NMR_AUSWERTUNG:
        return
    zeilen, bestaetigt, fehlen = [], {}, []
    for v in w.views[1:]:
        if hasattr(v, "stand") or not getattr(v, "path", None):  # Platzhalter oder nichts geladen
            continue
        if hasattr(v, "bestaetigt"):
            zeile, brauche = bedingungen.berichtszeile(v)
            zeilen.append(zeile)
            fehlen += brauche
            bestaetigt[type(v).__name__] = v.bestaetigt
        elif hasattr(v, "exp_line"):
            zeilen.append(v.exp_line())
        if hasattr(v, "ea_line"):  # MS
            zeilen.append(v.ea_line() if v._ea_found() else "")
    write_text(datei, json.dumps({**_lies(datei), SCHLUESSEL: [z for z in zeilen if z], BESTAETIGT: bestaetigt,
                                  UNBESTAETIGT: fehlen}, ensure_ascii=False, indent=1))


def lade_spektrum(pfad: Path, eintrag: dict):
    """Das Spektrum zu einem gespeicherten NMR-Eintrag, so verarbeitet wie bei der Auswertung."""
    from peakwerk.nmr import core

    return (core.read_jcamp(pfad) if core.is_nmr_jcamp(pfad)
            else core.load(pfad, from_fid=eintrag["from_fid"], lb=eintrag.get("lb"), proc=eintrag.get("proc")))


def nmr_eintraege(dateien: list[Path], hinweise: list[str]) -> list[tuple[Path, str, dict]]:
    """Gespeicherte 1D-NMR-Auswertungen der Reaktion als (Spektrum, Name der Messung, Eintrag)."""
    if not dateien:
        return []
    experiment = dateien[0].parents[1]  # …/LJ-001/Daten/<Messung>
    ablage, namen = experiment / "Auswertung", {p.name for p in dateien}
    out = []
    gemeinsam = ablage / NMR_AUSWERTUNG
    for datei in [gemeinsam] if gemeinsam.exists() else [ablage / f"{p.name}.aprog" for p in dateien]:
        if not datei.exists():
            continue
        try:
            d = _lies(datei)
            alt = Path(d.get("base", ablage)).parent  # das Journal kann seither umgezogen sein
            for x in d.get("nmr") or []:
                if x.get("type") != "1d":
                    continue
                rel = Path(x["path"]).relative_to(alt)
                if len(rel.parts) < 2 or rel.parts[1] not in namen or not (experiment / rel).exists():
                    continue  # Messung wurde entfernt
                out.append((experiment / rel, rel.parts[1], x))
        except Exception as err:  # noqa: BLE001 – eine kaputte Datei darf den Bericht nicht verhindern
            hinweise.append(t("Eine NMR-Zeile fehlt, bitte das Spektrum einmal öffnen ({fehler}).", fehler=err))
    return out


def _nmr_zeile(pfad: Path, eintrag: dict) -> str:
    """Nur was ausgewertet wurde: 1H aus den Multipletts, andere Kerne aus den gepickten Peaks."""
    from peakwerk.nmr import core

    mults = [core.Multiplet(**m) for m in eintrag["mults"]]
    peaks = [core.Peak(*x) for x in eintrag["peaks"]]
    if not (mults or peaks):
        return ""
    spec = lade_spektrum(pfad, eintrag)
    if peaks and spec.nucleus != "1H":
        return core.peak_report(spec, peaks)
    return core.report(spec, mults) if mults else ""


def zeilen(dateien: list[Path], hinweise: list[str]) -> list[str]:
    """Zeilen für den Experimentalteil zu den Messdateien einer Reaktion, NMR zuerst (1H, 13C, weitere)."""
    if not dateien:
        return []
    ablage = dateien[0].parents[1] / "Auswertung"
    nmr, andere = [], []
    for pfad, _, eintrag in nmr_eintraege(dateien, hinweise):
        try:
            if zeile := _nmr_zeile(pfad, eintrag):
                nmr.append(zeile)
        except Exception as err:  # noqa: BLE001
            hinweise.append(t("Eine NMR-Zeile fehlt, bitte das Spektrum einmal öffnen ({fehler}).", fehler=err))
    for p in dateien:
        datei = ablage / f"{p.name}.aprog"
        if not datei.exists():
            continue
        try:
            d = _lies(datei)
        except (OSError, ValueError) as err:
            hinweise.append(t("„{name}“: Auswertung nicht lesbar ({fehler}).", name=p.name, fehler=err))
            continue
        if d.get("nmr"):
            continue
        if SCHLUESSEL in d and (BESTAETIGT in d or not bedingungen.alte_zeile_unsicher(d)):
            andere += d[SCHLUESSEL]
            if d.get(UNBESTAETIGT):
                hinweise.append(t("„{name}“: Die Zeile fehlt im Bericht, bitte beim Spektrum die Messbedingungen bestätigen ({was}).",
                                  name=p.name, was=", ".join(map(t, d[UNBESTAETIGT]))))
        else:
            hinweise.append(t("„{name}“: Für die Zeile im Bericht das Spektrum einmal öffnen und mit „Zurück“ schließen.", name=p.name))
    reihenfolge = lambda z: 0 if z.startswith("¹H") else 1 if z.startswith("¹³C") else 2  # noqa: E731
    return sorted(nmr, key=reihenfolge) + andere


def spektrenbilder(dateien: list[Path], analysen: dict[str, str], ordner: Path, hinweise: list[str],
                   nicht: set[str]) -> list[tuple[Path, str]]:
    """Jedes Spektrum mit seiner gespeicherten Auswertung als PNG (nur das Diagramm). ``nicht``: Endungen ohne Spektrum."""
    from PySide6 import QtCore, QtGui, QtWidgets
    from peakwerk import abbildung, i18n

    from .messung import STRUKTUREN, KeineMessung, Messung, ist_nmr

    nmr = [p for p in dateien if ist_nmr(p)]
    andere = [p for p in dateien if p not in nmr and p.suffix.lower() not in nicht | STRUKTUREN]
    if not (nmr or andere):
        return []
    # Achsen in der Sprache des Berichts; Peakwerks Fenster stellte beim Aufbau sonst seine eigene ein
    vorher, stelle, out = i18n.LANG, i18n.set_language, []
    stelle("de" if sprache.deutsch() else "en")
    i18n.set_language = lambda _: None
    try:
        m = Messung()
        m.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)  # Plots brauchen eine Größe, aber kein Fenster
        m.resize(1400, 900)
        m.show()

        stil = abbildung.Stil(breite=165, hoehe=80, dpi=300)  # shortcut: eng liegende Peakzahlen blendet Peakwerk aus, vollständig stehen sie in der Textzeile

        def male(plot, titel: str) -> None:
            # schon in Bildgröße anzeigen: die Beschriftung verteilt sich nach der angezeigten Breite und überlappte sonst
            plot.setFixedSize(*(round(mm * stil.einheit / 25.4) for mm in (stil.breite, stil.hoehe)))
            for _ in range(2):  # erst die neue Größe, dann die Beschriftung dazu
                QtWidgets.QApplication.processEvents()
            ziel = ordner / f"spektrum-{len(list(ordner.glob('spektrum-*.png'))) + 1}.png"
            if hasattr(plot, "getPlotItem") or hasattr(plot, "ci"):
                ziel.write_bytes(abbildung.rendern([plot.ci if hasattr(plot, "ci") else plot.getPlotItem()], stil, "png"))
            else:  # Kristallstruktur: gezeichnet, kein Diagramm
                bild = QtGui.QImage(plot.size() * 3, QtGui.QImage.Format.Format_RGB32)
                bild.setDevicePixelRatio(3)
                bild.fill(QtCore.Qt.GlobalColor.white)
                plot.render(bild)
                bild.save(str(ziel))
            out.append((ziel, titel))

        for p in nmr[:1] + andere:  # die NMR-Spektren einer Reaktion öffnen sich gemeinsam
            try:
                if not m.oeffne(p, analysen, fragen=False):
                    hinweise.append(t("„{name}“: Für das Bild im Bericht die Messung einmal öffnen und ihre Art wählen.", name=p.name))
                    continue
                m.uhr.stop()  # nur ansehen, nichts speichern
                if p in nmr:
                    v = m.inhalt.views[0]
                    for i in sorted(range(v.list.count()), key=lambda i: not v.list.item(i).text().startswith("1H")):  # 1H zuerst
                        v.list.setCurrentRow(i, QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
                        male(v.panel2d.center if v.center.currentIndex() == 1 else v.plot, v.list.item(i).text())
                else:
                    male(m.inhalt.tabs.currentWidget().plot, analysen.get(p.name) or p.name)
            except KeineMessung:
                continue
            except Exception as err:  # noqa: BLE001 – z. B. eine Datei ohne Spektrum
                hinweise.append(t("„{name}“: kein Bild möglich ({fehler}).", name=p.name, fehler=err))
        m.schliesse()
        m.deleteLater()
    finally:
        i18n.set_language = stelle
        stelle(vorher)
    return out
