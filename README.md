# Laborjournal

Elektronisches Laborjournal für die Chemie (Windows). Aufbau angelehnt an Chemotion, Aussehen, Struktureditor,
Ansatzrechnung und Spektrenansichten aus [Peakwerk](https://github.com/wrdmra/Peakwerk).

## Installieren

`laborjournal-setup.exe` aus dem letzten Lauf von **Actions → Windows-Build** (Artefakt `laborjournal-setup`) oder aus
einem Release starten. Peakwerk ist enthalten und muss nicht extra installiert sein.

## Bedienung

1. Links **Neues Projekt …** anlegen (z. B. „Praktikum X“). Über **+** am Projekt kommen Unterprojekte (z. B. „Versuch 1“)
   und Reaktionen hinein, beliebig tief. Verschieben durch Ziehen, Umbenennen und Löschen per Rechtsklick. Gespeichert
   wird laufend von selbst.
2. Rechts **Moleküle** hinzufügen: Name, CAS-Nummer, PubChem-CID, SMILES oder Summenformel eingeben oder **Zeichnen …**.
   Bei Namen und Nummern wird nur dieser Text an PubChem gesendet.
3. Molekül in die Tabelle ziehen: Edukt, Reagenz, Katalysator, Lösungsmittel oder Produkt. Zeilen lassen sich ebenso
   zwischen den Gruppen verschieben. Das Schema entsteht von selbst.
4. Mengen direkt in die Zelle schreiben: `1,2 g`, `250 µL`, `5 mmol`, `1,1` (Äq.) oder `5 mol-%`. Die eigene Eingabe steht
   fett, der Rest wird berechnet. Beim Produkt ergibt die isolierte Masse die Ausbeute.
5. **Lösungen** wie n-BuLi 2,5 M in Hexan: Doppelklick auf den Stoff, Konzentration und Lösungsmittel eintragen, dann
   die Äquivalente. Das nötige Volumen wird berechnet. In der Molekülliste eingetragen gilt es für alle neuen Reaktionen.
6. **Protokoll:** Schritt und Temperatur eintragen, **Timer starten**, später **Stopp**. Zeiten lassen sich nachträglich
   ändern, mehrere Timer laufen gleichzeitig und auch bei geschlossenem Programm weiter.
7. **Analytik:** Messdateien oder Bruker-Ordner ablegen. Ein Klick öffnet das Spektrum in Peakwerk.
8. **Literatur:** DOI, Link oder freie Angabe eintragen. Zu einer DOI holt das Programm Autoren, Titel und Zeitschrift von
   Crossref; ein Klick öffnet die Arbeit.
9. **Menü → Bericht** als Word oder Markdown.

Katalysatoren gehören in ihre eigene Gruppe: Edukte und Reagenzien bestimmen die limitierende Komponente und damit die
theoretische Ausbeute.

## Ablage und Backup

Alles liegt in `Dokumente/Laborjournal`: je Reaktion ein Ordner mit `reaktion.json` und den Messdaten. Gelöschtes wandert
in den Unterordner `Papierkorb`.

**Menü → Backup-Ordner (Cloud) wählen …**: einen Ordner angeben, den OneDrive, Google Drive, Dropbox oder Nextcloud
abgleicht. Dorthin schreibt das Programm einmal am Tag eine ZIP-Datei; die letzten 14 bleiben erhalten. **Backup
wiederherstellen …** entpackt in einen leeren Ordner, das bisherige Journal bleibt bestehen.

## Entwickeln

```
git clone --recurse-submodules https://github.com/wrdmra/Laborjournal
pip install -e vendor/peakwerk pytest
python -m laborjournal
pytest
```

`kern.py` Daten und Ablage, `bericht.py` Export, `fenster.py` Oberfläche. Peakwerk liegt als Submodul mit festem Stand in
`vendor/peakwerk`; dort nichts ändern. Release: Version in `laborjournal/__init__.py`, dann Tag `v…`.
