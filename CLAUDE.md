# Laborjournal – Hinweise für Claude

Elektronisches Laborjournal für Chemie unter Windows (PySide6, RDKit). Bedienung und Aufbau: `README.md`.

## Mit wem du arbeitest
Chemiker:in, keine Programmiererfahrung. Auf Deutsch und ohne Fachjargon antworten, Ergebnisse mit Bildern zeigen.

## Regeln
- Kommentare, Oberfläche und Commit-Texte auf Deutsch. Kleinste vollständige Änderung; Grenzen als `# shortcut: …` markieren.
- `vendor/peakwerk` (Submodul) nie ändern. Das Laborjournal läuft unabhängig von einem installierten Peakwerk.
- Tests und Probeläufe nie mit dem echten Journal (`Dokumente/Laborjournal`), sondern mit einem leeren Ordner.
- Vor jedem Commit alle Tests grün.
- Neue Version: `laborjournal/__init__.py` erhöhen und in `main` übernehmen. GitHub baut, prüft und veröffentlicht sie, und
  installierte Programme bieten sie an. Deshalb nur Geprüftes und nur nach Rückfrage in `main`.

## Entschieden
- Schlankes Aussehen, alle Atome schwarz, Spektren öffnen im Programm selbst.
- Der Bericht zeigt, was gemacht wurde und was herauskam: keine H- und P-Sätze.
- Schrittliste beim Timer nur mit Schritten, deren Dauer zählt.
- Erstes Edukt ist fest 1 Äquivalent, bis es geändert wird.

## Lokal unter Windows (PowerShell)
```
git submodule update --init
py -m venv .venv
.venv\Scripts\pip install -e vendor/peakwerk nispo==0.2.2 pytest
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m laborjournal   # öffnet das zuletzt benutzte, also echte Journal: nur ansehen
```
Programmdatei und Installer: Schritte aus `.github/workflows/windows.yml`.

## Noch nie von Hand geprüft
Ton des Weckers, Stoffsuche über Name/CAS (aus der Cloud weist PubChem sie oft ab), Aktualisierung mit einem echten Release.
