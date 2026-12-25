# Laborjournal

Elektronisches Laborjournal für die Chemie (Windows). Aufbau angelehnt an Chemotion. Eigenständiges Programm;
Struktureditor, Ansatzrechnung und Spektrenansichten sind Bausteine aus dem Quelltext von
[Peakwerk](https://github.com/wrdmra/Peakwerk).

## Installieren

`laborjournal-setup.exe` von der Seite **Releases** starten. Weitere Programme sind nicht nötig.

Danach aktualisiert sich das Programm selbst: Beim Start fragt es bei GitHub nach einer neueren Version und zeigt links unten
**Auf Version … aktualisieren**. Von Hand geht es über **Menü → Nach Updates suchen**. Das Repository muss dafür öffentlich sein.

## Bedienung

1. Links **Neues Projekt …** anlegen (z. B. „Praktikum X“). Über **+** am Projekt kommen Unterprojekte (z. B. „Versuch 1“)
   und Reaktionen hinein, beliebig tief. Verschieben durch Ziehen, Umbenennen und Löschen per Rechtsklick. Gespeichert
   wird laufend von selbst. Beim Start und über **Zuletzt bearbeitet** erscheinen die letzten 15 Reaktionen mit
   Schema, ein Klick öffnet sie. Ein Klick auf ein Projekt schließt die offene Reaktion und zeigt die Reaktionen darin.
2. In der Reaktion **+ Edukt**, **+ Reagenz**, **+ Produkt** … anklicken und Name, CAS-Nummer, PubChem-CID, SMILES oder
   Summenformel eingeben oder die Struktur zeichnen. Bei Namen und Nummern wird nur dieser Text an PubChem gesendet; kennt
   PubChem einen deutschen Namen wie „Essigsäure“ nicht, wird er bei Wikidata nachgeschlagen.
   Schon verwendete Stoffe stehen darunter zur Auswahl, auch Lösungen mit ihrer Konzentration.
   Bei **+ Lösungsmittel** steht dort stattdessen eine Vorauswahl der üblichen Lösungsmittel mit Dichte, die schon benutzten oben.
   Fehlt der Name, etwa nach dem Zeichnen, wird er von selbst bei PubChem geholt (gesendet wird nur der InChIKey, bei
   anorganischen Stoffen die Formel). Antwortet PubChem nicht oder kennt es den Stoff nicht, fragt das Programm **CACTUS**, das
   Verzeichnis des US-Krebsinstituts; von dort kommt auch die CAS-Nummer, wenn sie bei PubChem fehlt. Wie weit die Suche ist, steht beim Stoff: Sind beide nicht erreichbar,
   versucht es das Programm jede Minute wieder; kennen beide den Stoff nicht,
   bildet das Programm den Namen ohne Netz selbst aus der Struktur (NISPO, englisch nach den IUPAC-Regeln). Beim Stoff steht dann
   „Name automatisch aus der Struktur gebildet“, bis du ihn änderst. Geht auch das nicht (z. B. bei mehr als 70 Atomen ohne H),
   bleibt die Summenformel stehen, bis du einen Namen einträgst.
3. Zeilen lassen sich zwischen den Gruppen ziehen. Das Schema entsteht von selbst.
4. Mengenfeld anklicken und eintragen, was zugegeben wurde: `1,2 g`, `250 µL`, `5 mmol`, `1,1` (Äq.) oder `5 mol-%`. Die eigene Eingabe steht
   fett, der Rest wird berechnet. Eine Zahl ohne Einheit behält
   die Einheit, die im Feld steht. Das erste Edukt ist fest 1 Äquivalent (geschlossenes Schloss; ein Klick auf das offene Schloss bei einem anderen Stoff setzt die 1 dorthin): Ändert sich seine Menge, rechnen sich die
   anderen Stoffe um. Weitere Edukte beginnen ebenfalls mit 1 Äquivalent. Beim Produkt ergibt die isolierte Masse die Ausbeute.
   **Stoffdaten von PubChem:** Setzt du eine Flüssigkeit ohne Dichte ein, holt das Programm sie selbst und ergänzt Siedepunkt,
   Schmelzpunkt laut Literatur und eine eindeutige CAS-Nummer. Feststoffe und Gase bekommen kein automatisches Volumen.
   Woher die Dichte stammt, steht beim Zeigen auf Name oder Volumen. Unter Doppelklick → **Von PubChem …** wählst du die
   Angaben selbst aus; schon Eingetragenes bleibt, wenn du nichts anderes wählst. Dein gemessener Schmelzpunkt am Produkt
   wird nie von selbst ausgefüllt.
5. **Lösungen** wie n-BuLi 2,5 M in Hexan: Doppelklick auf den Stoff, Konzentration und Lösungsmittel eintragen, dann
   die Äquivalente. Das nötige Volumen wird berechnet, und die Lösung wird beim nächsten Mal vorgeschlagen.
   Unter der Tabelle steht die **Konzentration** des Ansatzes: Stoffmenge des Stoffs mit 1 Äquivalent durch die Volumen aller
   Lösungsmittel und Lösungen (reine flüssige Stoffe zählen nicht). Die Rechnung zeigt sich beim Zeigen mit der Maus.
6. **Durchführung** folgt direkt auf die Stoffe. Zieht man eine Datei in das Textfeld, landet sie bei der Analytik.
   **Textbausteine** fügt häufige Sätze an der Schreibmarke ein; der erste Platzhalter „…“ ist gleich markiert. Markierter
   Text lässt sich als eigener Baustein speichern, Bausteine umbenennen und löschen (Datei `bausteine.json` im Journal).
   **+ DC**, **+ Zeitschritt** und **+ Aufreinigung** darunter blenden die Abschnitte erst bei Bedarf ein; mit Einträgen sind sie
   immer sichtbar. Zeitschritt: aus der Liste wählen (Rühren, Refluxieren …) oder eintippen, Temperatur dazu, **Timer starten**,
   später **Stopp**. Bleiben **Temperatur** und **Zeit** oben leer, kommen sie aus den Schritten (grau, z. B. „−78 °C → 0 °C“
   und die Summe der beendeten Schritte; Entgasen, Kristallisieren, Destillieren und Trocknen zählen nicht) und stehen auch am
   Reaktionspfeil. Eigene Eingaben gehen vor. Zeiten lassen sich nachträglich ändern, mehrere Timer laufen gleichzeitig und auch bei geschlossenem
   Programm weiter. Aufreinigung: Art wählen (Säulenchromatographie, Umkristallisation, Destillation, Extraktion, Filtration,
   Sublimation, Sonstige), die passenden Angaben und eine Bemerkung eintragen. Beim Wechsel der Art bleibt Eingetragenes erhalten.
7. **Analytik:** Messdateien oder Bruker-Ordner ablegen oder über **Ordner hinzufügen …** wählen, mehrere auf einmal mit
   Strg oder Umschalt. Ein Klick zeigt das Spektrum, PDF oder Bild direkt im
   Laborjournal: NMR, IR, Raman, MS, UV/Vis, Fluoreszenz, Lebensdauer, CD, HPLC/GC, TGA/DSC, PXRD, CV, EPR, DLS, Kristallstrukturen
   (CIF, SHELX) und Molfiles, als Gerätedatei oder Tabelle (CSV, TXT, Excel). Zu sehen sind zunächst Graph und Kennwerte. Sagt die Überschrift
   einer Tabelle nicht, was gemessen wurde, fragt das Programm einmal nach der Methode. Notizen und unbekannte Formate öffnet Windows.
   Alle NMR-Spektren der Reaktion (¹H, ¹³C, 2D …) stehen dabei zusammen links in der Liste. Verarbeitung
   und Text für den Experimentalteil blendet **Seitenleiste** ein. Die Struktur des Produkts steht bei NMR schon im
   SMILES-Feld, **Molekül und Signale …** vergleicht sie mit dem Spektrum. Peaks, Integrale und Zuordnungen werden bei der Reaktion gespeichert, die Rohdaten nicht verändert.
   Lösungsmittel, Heizrate und andere **Messbedingungen**, die nicht in der Datei stehen, kommen erst in den Text, wenn sie über dem
   Diagramm bestätigt sind. **Messungen vergleichen …** legt Messungen derselben Art übereinander, auch aus anderen Reaktionen
   (NMR nur innerhalb einer Reaktion).
8. **Duplizieren …** (oben oder per Rechtsklick auf die Reaktion) legt einen neuen Ansatz an: Ordner wählen und
   entweder nur die Reaktion oder alles mit Einwaagen, Aufreinigung und Durchführung übernehmen. Ausbeute, Uhrzeiten und Messdaten
   bleiben beim alten Ansatz; übernommene Zeitschritte beginnen mit **Starten**.
9. **Literatur** steht oben: DOI, Link oder freie Angabe in die Zeile **+ Literatur** einfügen und Enter drücken. Zu einer
   DOI holt das Programm Autoren, Titel und Zeitschrift von Crossref; ein Klick öffnet die Arbeit.
10. **Wecker nach …** beim Timer: `30 min` oder `1,5 h` (höchstens 30 Tage). Das Programm meldet sich, solange es offen ist.
11. **+ DC:** Laufmittel, Detektion, Rf-Werte, Ergebnis. Fotos in die Analytik ziehen oder mit **Bild einfügen** aus der
    Zwischenablage holen; sie erscheinen klein auf der Seite und im Bericht.
    **Platte …** zeichnet die DC: Klick setzt einen Fleck, Ziehen verschiebt, Rechtsklick entfernt; die Bahnen (E, Co, R)
    lassen sich umbenennen und ergänzen. Die Rf-Werte stehen dann im Feld **Rf-Werte**; was dort von Hand steht, bleibt.
    Unter **Hintergrund** lässt sich ein Foto der Platte wählen: Start, Front und Bahnnamen darauf ziehen, Flecken
    anklicken (die Platte sollte im Foto gerade liegen). Die gezeichnete Platte erscheint klein im Bericht.
12. **Skalieren …** vervielfacht alle eingetragenen Mengen. Aussehen und Schmelzpunkt des Produkts sowie Hersteller und
    Charge stehen unter **Bearbeiten …**.
13. **Menü → Frühere Stände …** zeigt ältere Fassungen einer Reaktion (etwa alle 30 Minuten eine) und holt sie zurück.
    **Menü → Ansatzzettel drucken …** (Strg+P) öffnet ein A4-Blatt für den Abzug als PDF: Schema, Einwaagen mit Spalte
    „tatsächlich“ und Kästchen zum Abhaken, Durchführung und Linien für Notizen. Gedruckt wird im PDF-Programm.
14. **Menü → Bericht** als Word, PDF oder Markdown. Was in der Spektrenansicht ausgewertet ist, steht unter „Analytik“ als
    fertige Zeile (¹H NMR … δ …). Auf Wunsch kommen die Spektren als Bild dazu (Haken beim Erstellen). Bei IR-, MS- und
    UV-Auswertungen aus früheren Versionen das Spektrum einmal öffnen und mit **Zurück** schließen.
15. **Status** (unter dem Suchfeld) zeigt nur geplante, laufende, abgeschlossene oder fehlgeschlagene Reaktionen. Ein
    gelber Kasten nennt, wonach gefiltert ist; **Alle anzeigen** hebt alles auf. Die offene Reaktion bleibt immer in der Liste.
16. In der Übersicht steht bei jeder Reaktion die isolierte **Ausbeute**, sobald die Masse des Produkts eingetragen ist.
17. **Struktursuche** neben dem Suchfeld durchsucht das Journal nach einem gezeichneten Molekül: Molekül oder Teilstruktur
    zeichnen, **Suchen** drücken. Die Übersicht zeigt alle Reaktionen, in denen
    sie vorkommt, mit der Rolle (Edukt, Produkt …), genaue Treffer zuerst. Stereochemie zählt dabei nicht; Stoffe ohne
    Struktur (nur Summenformel) werden nicht gefunden. **Struktursuche beenden** steht im gelben Kasten.
18. **Vergleichen:** in der Übersicht mit Strg- oder Umschalt-Klick mehrere Reaktionen markieren und **Vergleichen**
    drücken, oder per Rechtsklick auf eine Reaktion **Mit ähnlichen Ansätzen vergleichen** (gleiches Produkt). Die Tabelle
    färbt Unterschiede gelb, ein Klick auf eine Spaltenüberschrift öffnet die Reaktion.
19. **Ganze Arbeit abgeben:** Rechtsklick auf ein Projekt → **Projektbericht** (alle Reaktionen samt Unterprojekten, je
    Reaktion eine neue Seite) oder **Experimentalteil als Word** wie in Abschlussarbeit oder Publikation; diesen gibt es auch
    im **Menü** für eine einzelne Reaktion. Fehlgeschlagene Reaktionen und solche ohne Produkt lässt er aus und nennt sie.
    **Supporting Information (Spektren) als PDF …** im selben Menü sammelt alle Spektren, nach Stoffnummern sortiert.
20. **Tastenkürzel** (stehen auch im Menü): **Strg+N** neue Reaktion im aktuellen Projekt, **Strg+F** Suchfeld,
    **Strg+D** duplizieren, **Alt+Links** zurück (Spektrum → Reaktion → Übersicht). **Esc** tut dasselbe, außer beim Tippen
    und im Spektrum (dort schaltet es auf Zoom zurück).
21. **Menü → Papierkorb …** zeigt gelöschte Reaktionen und entfernte Messungen; **Zurückholen** legt sie wieder an ihren
    Platz. Überschrieben wird dabei nichts: Ist die Nummer oder der Dateiname inzwischen vergeben, gibt es eine neue bzw.
    „(2)“. Gibt es das Projekt nicht mehr, liegt die Reaktion ohne Projekt.
22. Ohne eigenen Namen heißt eine Reaktion in den Listen und Berichten nach dem Produkt („Synthese von …“), sonst nach dem
    Edukt. Im Namensfeld steht das grau als Vorschlag; gespeichert wird nur, was du eintippst.
23. **Umsatz aus NMR …** (unter der Analytik, sobald ein ¹H-Spektrum ausgewertet ist): je ein Signal von Edukt und
    Produkt wählen und die Zahl der H angeben. Umsatz = (P/nP) / (P/nP + E/nE); das gilt für 1:1-Umsetzungen ohne
    Nebenprodukte. Mit internem Standard (Menge in mmol) kommt die **NMR-Ausbeute** dazu; sie ist keine isolierte
    Ausbeute. Das Ergebnis steht bei der Reaktion und im Bericht unter „Analytik“.
24. **Passt zum Produkt?** (unter der Analytik) vergleicht die gespeicherten Auswertungen – ¹H-Integrale, ¹³C-Signale
    (zusammen mit IR), IR-Gruppen und HRMS (m/z mit mindestens drei Nachkommastellen) – mit der Struktur des Produkts:
    **Passt**, **Hinweis** oder **Widerspruch**. Das ist ein Hinweis, kein Beweis, und steht nicht im Bericht.
25. **Syntheseweg …** (Rechtsklick auf ein Projekt oder eine Reaktion): Ist das Produkt einer Reaktion Edukt einer anderen
    im selben obersten Projekt (gleiche Struktur, der Name zählt nicht), stehen die Stufen untereinander mit Schema,
    Ausbeute und **Gesamtausbeute** (Produkt der Stufenausbeuten; fehlt eine, wird sie genannt). Bei mehreren Ansätzen
    einer Stufe zählt zunächst der mit der besten Ausbeute, der nicht fehlgeschlagen ist; die Wahl lässt sich ändern und
    wird nicht gespeichert. Bei verzweigten Wegen zählt die längste lineare Folge. Ein Klick öffnet die Reaktion.
26. **Säule …** (bei einer Aufreinigung „Säulenchromatographie“): Masse des Rohprodukts eintragen und den Produktfleck der
    letzten DC wählen; vorgeschlagen werden Kieselgel, Säulendurchmesser, Fraktionsgröße und Laufmittelmenge. Das sind
    Startwerte nach Still (J. Org. Chem. 1978, 43, 2923) für Flash-Säulen mit 15 cm Kieselgel, keine Garantie. Darunter
    stehen die Fraktionen mit Inhalt und Masse; sie kommen in den Bericht, mit der Summe gegen das Rohprodukt.
27. **Versuchsreihe anlegen …** (Rechtsklick auf eine Reaktion oder **Menü**): legt bis zu 24 Ansätze nach dieser Vorlage in ein
    neues Unterprojekt. Unter **+ Was soll sich ändern?** wählen, was variiert (Stoff austauschen, Menge, Temperatur, Zeit);
    Graues kommt aus der Vorlage. Beim Austauschen bleiben die Äquivalente gleich, beim Lösungsmittel das Volumen, beim
    Stoff mit 1 Äquivalent die Stoffmenge. Der Text der Durchführung wird unverändert übernommen.
    **Ergebnistabelle** (Rechtsklick auf ein Projekt oder auf markierte Reaktionen in der Übersicht) zeigt die
    unterschiedlichen Bedingungen mit Ausbeute und NMR-Umsatz, auch **Als Word**.
28. **Handyfotos …** (bei der Analytik): beim ersten Mal den Ordner wählen, in den das Handy seine Fotos lädt (z. B. OneDrive →
    Bilder → Eigene Aufnahmen). Der Knopf nennt, wie viele Fotos der letzten 24 Stunden noch nicht im Journal sind; Fotos
    anklicken und übernehmen kopiert sie in die offene Reaktion. Am iPhone unter Einstellungen → Kamera → Formate „Maximale
    Kompatibilität“ wählen, HEIC-Bilder lassen sich nicht anzeigen.
29. **Messungen vom Gerät …** (bei der Analytik): beim ersten Mal den Ordner wählen, in dem ein Messgerät seine Dateien ablegt
    (Netzlaufwerk, OneDrive); unter **Ordner** lassen sich weitere hinzufügen und entfernen. Der Knopf nennt, wie viele
    Messungen der letzten 24 Stunden noch nicht im Journal sind; anklicken und übernehmen kopiert sie in die offene Reaktion.
    Ein NMR-Probenordner erscheint als eine Messung. Was in den letzten zwei Minuten geschrieben wurde, kommt erst danach.
    Die Ordner der Geräte werden nie verändert.
30. **Fertig zum Abgeben? …** (Rechtsklick auf ein Projekt): eine Zeile je Reaktion samt Unterprojekten mit
    Produktstruktur, Ausbeute, ¹H- und ¹³C-NMR, HRMS, IR, Schmelzpunkt und Durchführung: **✓** vorhanden, **✗ fehlt**
    oder **nicht ausgewertet** (Datei da, aber nichts gespeichert). Ein PDF mit „HRMS“, „1H-NMR“ usw. im Namen zählt als vorhanden. IR zählt nicht für „vollständig“; bei Ölen und
    Flüssigkeiten wird kein Schmelzpunkt verlangt, bei unbekanntem Aussehen steht „fehlt?“. Fehlgeschlagene Reaktionen
    zählen nicht mit. **Nur unvollständige zeigen** blendet den Rest aus, ein Klick auf eine Zeile öffnet die Reaktion.
31. **Erwartete Massen …** (bei der Analytik) zeigt für jedes Produkt die exakten Massen [M+H]+, [M+Na]+, [M+K]+,
    [M+NH4]+, [M−H]− und M auf vier Nachkommastellen; ein Klick auf die Zeile kopiert die Zahl. Unter **Gefundene Masse**
    sagt das Fenster, zu welchem Ion sie passt (bis 5 ppm) und ob das noch ein Edukt ist. Bei Salzen und Komplexen
    zählt der größte Teil. Nichts davon wird gespeichert oder steht im Bericht.
32. **Stoffnummern …** (Rechtsklick auf ein Projekt): Edukte und Produkte der ganzen Arbeit (oberstes Projekt mit allen
    Unterprojekten) bekommen Nummern wie 1, 2, 3a, S1 oder rac-4. **Automatisch nummerieren** füllt nur leere Felder, in
    der Reihenfolge der Synthese; ein leeres Feld beim Speichern heißt keine Nummer. Gleiche Struktur ist gleicher Stoff,
    auch unter anderem Namen (ohne Struktur zählen Formel und Name); wird die Struktur geändert, ist die Nummer neu zu
    vergeben. Die Nummern stehen in Schemata und Berichten, die Suche findet eine genaue Nummer. Eine einzelne Reaktion in
    einer anderen Arbeit übernimmt die dortigen Nummern; ein verschobenes Projekt nimmt seine Nummern mit, soweit frei.
33. **Ansatz planen …** (Rechtsklick auf eine Reaktion): Benötigte Menge Produkt (z. B. „500 mg“ oder „2 mmol“) und erwartete
    Ausbeute eingeben, die neuen Einwaagen erscheinen sofort (Lösungsmittel mit, Äquivalente, Mol-%, Lösungen und Gehalt
    stimmen). Der Vorschlag für die Ausbeute kommt aus dieser Reaktion oder der besten ähnlichen und wird benannt; gibt es
    keine, bleibt das Feld leer. Gibt es Vorstufen (Syntheseweg), stehen die Stufen untereinander, jede mit eigener Ausbeute;
    mit dem Haken lässt sich eine Stufe auslassen, wenn das Zwischenprodukt schon da ist. Es werden höchstens 10 Stufen geplant.
    **Anlegen** erzeugt je Stufe eine neue geplante Reaktion im Projekt der Vorlage; die Vorlagen bleiben unverändert.
34. **Filter …** (neben der Struktursuche) sucht nach Eigenschaften, z. B. alle Reaktionen mit Pd-Katalysator und ab 70 %
    Ausbeute: Ausbeute, NMR-Umsatz, enthaltener Stoff oder Element (mit Rolle), Temperatur, Datum. Alles Ausgefüllte muss
    zutreffen, die Trefferzahl steht gleich im Fenster; zusammen mit Suchfeld, Status und Struktursuche. Bei mehreren
    Produkten genügt eines. Ohne Angabe (z. B. keine Ausbeute) ist eine Reaktion kein Treffer. Bei der Temperatur zählt jede
    genannte, auch aus den Zeitschritten (RT = 20–25 °C). Bekannte Lösungsmittel und Kürzel wie DCM finden genau
    diesen Stoff, sonst genügt ein Teil des Namens. **Filter aufheben** steht im gelben Kasten.

Katalysatoren gehören in ihre eigene Gruppe: Edukte und Reagenzien bestimmen die limitierende Komponente und damit die
theoretische Ausbeute.

**Sprache / Language** (ganz unten im **Menü**): das Programm auf Deutsch oder Englisch (gilt nach einem Neustart) und,
getrennt davon, die Sprache der Berichte, Ansatzzettel und Tabellen (gilt sofort; ohne eigene Wahl wie das Programm). Gespeichert
wird im Journal immer gleich, egal in welcher Sprache.

## Ablage und Backup

Alles liegt in `Dokumente/Laborjournal`: je Reaktion ein Ordner mit `reaktion.json` und den Messdaten. Gelöschtes wandert
in den Unterordner `Papierkorb`.

**Menü → Backup-Ordner (Cloud) wählen …**: einen Ordner angeben, den OneDrive, Google Drive, Dropbox oder Nextcloud
abgleicht. Dorthin schreibt das Programm einmal am Tag eine ZIP-Datei; die letzten 14 bleiben erhalten. **Backup
wiederherstellen …** entpackt in einen leeren Ordner, das bisherige Journal bleibt bestehen.

## Entwickeln

```
git clone --recurse-submodules https://github.com/wrdmra/Laborjournal
pip install -e vendor/peakwerk nispo==0.2.2 pytest
python -m laborjournal
pytest
```

`kern.py` Daten und Ablage, `papierkorb.py` Zurückholen, `stoffdaten.py` Stoffdaten von PubChem, `suche.py` Struktursuche und Vergleich (Seite: `vergleich.py`), `filter.py` Suche nach Eigenschaften (Dialog: `filterdialog.py`), `umsatz.py` und `passt.py` Auswerten (Oberfläche: `auswerten.py`), `syntheseweg.py` (Seite: `syntheseseite.py`), `abgabe.py` „Fertig zum Abgeben?“, `massen.py` erwartete Massen, `nummern.py` Stoffnummern, `planen.py` Ansatz planen, `bericht.py` Export, `dcplatte.py` DC-Platte, `saeule.py` Säule, `reihe.py` Versuchsreihen, `fotos.py` Handyfotos, `geraete.py` Messordner, `update.py` Aktualisierung, `fenster.py` Oberfläche, `messung.py` Spektren. Peakwerk liegt als Submodul mit festem Stand in
`vendor/peakwerk`; dort nichts ändern. Release: Version in
`laborjournal/__init__.py` erhöhen und in `main` übernehmen; veröffentlicht wird dann von selbst.
