"""Daten, Berichte, Vergleich."""

EN: dict[str, str] = {
    "CAS-Nummer (von CACTUS)": "CAS number (from CACTUS)",
    # Gruppen, Status, Rollen
    "Edukte": "Starting materials", "Reagenzien": "Reagents", "Katalysatoren": "Catalysts", "Produkte": "Products",
    "Edukt": "Starting material", "Reagenz": "Reagent", "Katalysator": "Catalyst", "Lösungsmittel": "Solvent", "Produkt": "Product",
    "Geplant": "Planned", "Läuft": "Running", "Abgeschlossen": "Completed", "Fehlgeschlagen": "Failed",
    "Tabellenwert, etwa 20 °C": "Table value, approx. 20 °C",

    # Einlesen
    "Nicht lesbar: „{eingabe}“ (Beispiel: {beispiel})": "Cannot read “{eingabe}” (example: {beispiel})",
    "Dauer nicht lesbar: „{eingabe}“ (Beispiele: 30 min, 1,5 h, 1 h 30 min)": "Cannot read the duration “{eingabe}” (examples: 30 min, 1.5 h, 1 h 30 min)",
    "Wecker höchstens 30 Tage: „{eingabe}“": "The alarm can be at most 30 days: “{eingabe}”",
    "{n} mmol {name} (1 Äq.) in {volumen}: {summe}": "{n} mmol {name} (1 equiv) in {volumen}: {summe}",

    # Zeitschritte
    "Rühren": "Stirring", "Refluxieren": "Reflux", "Erhitzen": "Heating", "Abkühlen lassen": "Cooling",
    "Kühlen im Eisbad": "Cooling in ice bath", "Auftauen lassen": "Warming up", "Zutropfen": "Dropwise addition",
    "Entgasen": "Degassing", "Kristallisieren lassen": "Crystallization", "Destillieren": "Distillation",
    "Trocknen im Vakuum": "Drying in vacuo",

    # Aufreinigung
    "Säulenchromatographie": "Column chromatography", "Umkristallisation": "Recrystallization", "Destillation": "Distillation",
    "Extraktion": "Extraction", "Filtration": "Filtration", "Sublimation": "Sublimation", "Sonstige": "Other",
    "Kieselgel": "Silica gel", "Laufmittel": "Eluent", "Temperatur": "Temperature", "Siedepunkt": "Boiling point",
    "Druck": "Pressure", "Wie oft": "Repetitions", "Volumen": "Volume",
    "Rohprodukt": "Crude product", "Säule Ø": "Column Ø", "Fraktionen zu": "Fraction size",

    # Textbausteine
    "Vorlegen unter Schutzgas": "Charge under inert gas",
    "Im ausgeheizten Kolben wurde … unter …-Atmosphäre in trockenem … (… mL) vorgelegt.":
        "A flame-dried flask was charged with … in dry … (… mL) under … atmosphere.",
    "Zutropfen unter Eiskühlung": "Dropwise addition with ice cooling",
    "Unter Eiskühlung (0 °C) wurde … über … min zugetropft.": "… was added dropwise over … min with ice cooling (0 °C).",
    "Die Reaktionsmischung wurde … h bei … gerührt.": "The reaction mixture was stirred at … for … h.",
    "Quenchen mit NH₄Cl": "Quench with NH₄Cl",
    "Die Reaktion wurde vorsichtig durch Zugabe von ges. wässriger NH₄Cl-Lösung (… mL) beendet.":
        "The reaction was carefully quenched with saturated aqueous NH₄Cl solution (… mL).",
    "Extrahieren": "Extraction",
    "Die Phasen wurden getrennt und die wässrige Phase …-mal mit … (je … mL) extrahiert.":
        "The phases were separated, and the aqueous phase was extracted … times with … (… mL each).",
    "Trocknen und Einengen": "Drying and concentration",
    "Die vereinigten organischen Phasen wurden über Na₂SO₄ getrocknet, filtriert und unter vermindertem Druck eingeengt.":
        "The combined organic phases were dried over Na₂SO₄, filtered, and concentrated under reduced pressure.",
    "Säule": "Column",
    "Das Rohprodukt wurde säulenchromatographisch an Kieselgel (Laufmittel …) gereinigt.":
        "The crude product was purified by column chromatography on silica gel (eluent …).",
    "Absaugen und Trocknen": "Suction filtration and drying",
    "Der Feststoff wurde abfiltriert, mit … gewaschen und im Vakuum getrocknet.":
        "The solid was collected by filtration, washed with …, and dried in vacuo.",

    # Journal
    "Synthese von {stoff}": "Synthesis of {stoff}", "Umsetzung von {stoff}": "Reaction of {stoff}", "Ohne Namen": "Untitled",
    "{datei} ist beschädigt und wird nicht überschrieben.": "{datei} is damaged and will not be overwritten.",
    "Dieser Ordner enthält das Laborjournal selbst.": "This folder contains the Laborjournal notebook itself.",
    "Der Backup-Ordner darf nicht im Journal-Ordner liegen.": "The backup folder must not be inside the notebook folder.",
    "Bitte einen leeren Ordner wählen, damit nichts überschrieben wird.": "Please choose an empty folder so that nothing is overwritten.",
    "Diese ZIP-Datei ist kein Laborjournal-Backup.": "This ZIP file is not a Laborjournal backup.",

    # Suche, Vergleich
    "Genau dieses Molekül: {liste}": "Exactly this molecule: {liste}", "Enthält die Struktur: {liste}": "Contains the structure: {liste}",
    "Ausbeute {werte}": "Yield {werte}", "ja": "yes", "keine Angabe": "not given", "Zeit": "Time", "Status": "Status",
    "Ausbeute": "Yield", "Ausbeute: {name}": "Yield: {name}",
    "Klick öffnet die Reaktion": "Click to open the reaction", "Zurück zur Übersicht": "Back to overview",
    "Gelb und „≠“: unterschiedlich. Ein Klick auf eine Überschrift öffnet die Reaktion.":
        "Yellow and “≠”: different. Click a column heading to open the reaction.",
    "Schema": "Scheme",

    # Analytik
    "{name} ist keine Auswertung.": "{name} is not an analysis file.",
    "Eine NMR-Zeile fehlt, bitte das Spektrum einmal öffnen ({fehler}).": "An NMR line is missing; please open the spectrum once ({fehler}).",
    "„{name}“: Auswertung nicht lesbar ({fehler}).": "“{name}”: analysis file cannot be read ({fehler}).",
    "„{name}“: Für die Zeile im Bericht das Spektrum einmal öffnen und mit „Zurück“ schließen.":
        "“{name}”: to get its line into the report, open the spectrum once and close it with “Back”.",
    "„{name}“: Für das Bild im Bericht die Messung einmal öffnen und ihre Art wählen.":
        "“{name}”: for the image in the report, open the measurement once and choose its type.",
    "„{name}“: kein Bild möglich ({fehler}).": "“{name}”: no image possible ({fehler}).",

    # Syntheseweg
    "Stufe {i} ({id}) ist als fehlgeschlagen markiert": "step {i} ({id}) is marked as failed",
    "bei Stufe {i} ({id}) fehlt die Ausbeute": "step {i} ({id}) has no yield",
    "Keine Gesamtausbeute: {gruende}.": "No overall yield: {gruende}.",
    "Gesamtausbeute über {n} Stufe: {prozent}": "Overall yield over {n} step: {prozent}",
    "Gesamtausbeute über {n} Stufen: {prozent}": "Overall yield over {n} steps: {prozent}",
    "Zielprodukt": "Target product", "{name} ({n} Stufe)": "{name} ({n} step)", "{name} ({n} Stufen)": "{name} ({n} steps)",
    "Keine Vorstufe gefunden. Verbunden wird, wenn das Produkt einer Reaktion im selben Projekt mit gleicher Struktur als Edukt "
    "einer anderen eingetragen ist.": "No precursor step found. Steps are linked when the product of one reaction is entered with "
                                      "the same structure as a starting material of another reaction in the same project.",
    "Stufe {i}: {name}": "Step {i}: {name}", "ohne Ausbeute": "no yield", "fehlgeschlagen": "failed", "Ausbeute fehlt": "Yield missing",
    "Ansatz": "Reaction", "Reaktion öffnen": "Open reaction",
    "Auch selbst hergestellt, hier nicht mitgerechnet (zweiter Zweig): {liste}":
        "Also prepared in this project, not included here (second branch): {liste}",

    # Umsatz
    "Anzahl H {wessen}: eine ganze Zahl ab 1 eintragen.": "Number of H {wessen}: enter a whole number of 1 or more.",
    "beim Edukt": "for the starting material", "beim Produkt": "for the product", "beim Standard": "for the standard",
    "Für Edukt, Produkt und Standard je ein eigenes Signal wählen.": "Choose a different signal for starting material, product and standard.",
    "Das Integral von {name} ist nicht größer als 0. Bitte im Spektrum prüfen.":
        "The integral of {name} is not greater than 0. Please check it in the spectrum.",
    "Menge des Standards in mmol eintragen, z. B. 0,5.": "Enter the amount of standard in mmol, e.g. 0.5.",
    "Für die NMR-Ausbeute fehlt die theoretische Stoffmenge. Bitte erst beim Produkt eine Struktur oder Formel und beim ersten "
    "Edukt die eingesetzte Menge eintragen.": "The NMR yield needs the theoretical amount. Please enter a structure or formula for "
                                              "the product and the amount used for the first starting material.",
    "Umsatz laut ¹H-NMR: {umsatz}": "Conversion by ¹H NMR: {umsatz}",
    "NMR-Ausbeute {name}: {ausbeute} (nicht isoliert)": "NMR yield of {name}: {ausbeute} (not isolated)",
    " – über 100 %, bitte Signale und Mengen prüfen": " – above 100%, please check signals and amounts",
    "{rolle} {name}, Integral {integral}, {h} H": "{rolle} {name}, integral {integral}, {h} H",
    "Umsatz laut ¹H-NMR: {umsatz} (Spektrum {spektrum}; {edukt}; {produkt}).":
        "Conversion by ¹H NMR: {umsatz} (spectrum {spektrum}; {edukt}; {produkt}).",
    "NMR-Ausbeute {name}: {ausbeute} (nicht isoliert; {standard}, {mmol} mmol; theoretisch {theo} mmol Produkt).":
        "NMR yield of {name}: {ausbeute} (not isolated; {standard}, {mmol} mmol; theoretical {theo} mmol of product).",
    "interner Standard": "Internal standard",

    # Stoffdaten
    "Die Struktur (SMILES) ist nicht lesbar.": "The structure (SMILES) cannot be read.",
    "Dafür braucht es eine Struktur, eine CAS-Nummer oder einen Namen.": "This needs a structure, a CAS number or a name.",
    "PubChem und CACTUS wurden durchsucht: PubChem führt diese Struktur nicht, CACTUS kennt sie, nennt aber keine "
    "CAS-Nummer. Die Stoffdaten bitte selbst eintragen.":
        "Searched PubChem and CACTUS: PubChem does not list this structure; CACTUS knows it but gives no CAS number. "
        "Please enter the compound data yourself.",
    "PubChem führt diese Struktur nicht, und CACTUS antwortet gerade nicht. Bitte später noch einmal versuchen.":
        "PubChem does not list this structure, and CACTUS is not responding. Please try again later.",
    "PubChem und CACTUS wurden durchsucht: Diese Struktur steht in keinem der beiden Verzeichnisse. Name und Stoffdaten "
    "bitte selbst eintragen; Summenformel und Molmasse kommen aus der Struktur.":
        "Searched PubChem and CACTUS: neither lists this structure. Please enter the name and compound data yourself; the "
        "molecular formula and molar mass come from the structure.",
    "PubChem kennt diesen Stoff nicht eindeutig. Mit Struktur oder CAS-Nummer klappt es eher.":
        "PubChem cannot identify this compound unambiguously. A structure or CAS number works better.",
    "Angaben von PubChem": "Data from PubChem", "Temperatur nicht genannt": "temperature not stated", "Dichte": "Density",
    "Schmelzpunkt": "Melting point", "CAS-Nummer": "CAS number", "Übernehmen": "Apply", "Abbrechen": "Cancel",
    "Literaturwerte aus PubChem. Bei der Dichte die Temperatur beachten.":
        "Literature values from PubChem. For the density, note the temperature.",
    "Lösung: Hier zählt die Dichte der Lösung, die PubChem nicht kennt.":
        "Solution: what counts here is the density of the solution, which PubChem does not know.",
    "behalten: {wert}": "keep: {wert}", "nicht übernehmen": "do not apply",

    # Stoffnummern
    "Stoffnummern – {name}": "Compound numbers – {name}", "Nummer": "Number", "Struktur": "Structure", "Name": "Name",
    "Kommt vor in": "Occurs in",
    "Die Nummern gelten für das ganze Projekt mit allen Unterprojekten und stehen in Schemata und Berichten. Frei eintragbar "
    "(3a, S1, rac-4); ein leeres Feld heißt: keine Nummer.": "The numbers apply to the whole project including all subprojects and "
                                                            "appear in schemes and reports. Any entry is allowed (3a, S1, rac-4); "
                                                            "an empty field means no number.",
    "Noch keine Edukte oder Produkte in diesem Projekt.": "No starting materials or products in this project yet.",
    "Automatisch nummerieren": "Number automatically", "Speichern": "Save",
    "Nicht gespeichert. Diese Nummern sind an verschiedene Stoffe vergeben: {namen} (rot markiert).":
        "Not saved. These numbers are assigned to different compounds: {namen} (marked in red).",

    # Versuchsreihe
    "Äq.": "equiv", "Mol-%": "mol%",
    "Nicht lesbar: „{eingabe}“ (Beispiele: 1,5 Äq., 5 mol-%, 200 mg, 10 mL)": "Cannot read “{eingabe}” (examples: 1.5 equiv, 5 mol%, 200 mg, 10 mL)",
    "Versuchsreihe anlegen": "New reaction series", "Reihe {name}": "Series {name}", "+ Was soll sich ändern?": "+ What should vary?",
    "Vorlage: {id} {name}": "Template: {id} {name}", "Neues Unterprojekt": "New subproject", "Zahl der Ansätze": "Number of entries",
    "Menge von {name}": "Amount of {name}", "{rolle} {name} austauschen": "Replace {rolle} {name}",
    "Ansatz{nr}": "Entry{nr}",
    "Klick wählt einen anderen Stoff, Rechtsklick nimmt wieder den der Vorlage":
        "Click to choose another compound, right-click to go back to the template’s",
    "{n} Ansatz anlegen": "Create {n} entry", "{n} Ansätze anlegen": "Create {n} entries",
    "Wähle zuerst, was sich von Ansatz zu Ansatz ändern soll. Es darf auch mehreres sein.":
        "First choose what should vary from entry to entry. It may be more than one thing.",
    "Grau kommt aus der Vorlage. Durchführung und Mengen werden übernommen; beim Austauschen bleiben die Äquivalente gleich.":
        "Grey values come from the template. Procedure and amounts are copied; when a compound is replaced, the equivalents stay the same.",
    "Achtung: Edukt geändert, Produkt nicht. Entsteht ein anderes Produkt, tausche es auch aus, sonst stimmt die Ausbeute nicht.":
        "Note: starting material changed but not the product. If a different product forms, replace it too, otherwise the yield is wrong.",
    "Umsatz (NMR)": "Conversion (NMR)", "NMR-Ausbeute": "NMR yield", "Als Word speichern …": "Save as Word…",
    "Gezeigt werden nur Bedingungen, die sich unterscheiden. Ein Klick öffnet die Reaktion.":
        "Only conditions that differ are shown. Click to open the reaction.",

    # Bericht
    "Für das Schema braucht es mindestens ein Edukt oder Produkt.": "The scheme needs at least one starting material or product.",
    "Bild konnte nicht gespeichert werden: {datei}": "The image could not be saved: {datei}",
    "Smp. {wert}": "mp {wert}", "Eingesetzte Stoffe": "Reagents and amounts", "Rolle": "Role", "Stoff": "Compound", "Masse": "Mass",
    "Konzentration: {wert} ({rechnung})": "Concentration: {wert} ({rechnung})",
    "Theoretisch": "Theoretical", "Isoliert": "Isolated", "Zeitschritte": "Timed steps", "Schritt": "Step", "Start": "Start",
    "Ende": "End", "Dauer (h:min:s)": "Duration (h:min:s)", "läuft": "running", "Dünnschichtchromatographie": "Thin-layer chromatography",
    "Zeitpunkt": "Time", "Detektion": "Visualization", "Rf-Werte": "Rf values", "Ergebnis": "Result", "DC": "TLC",
    "Aufreinigung": "Purification", "Art": "Method", "Angaben": "Details", "Bemerkung": "Note", "Fraktionen": "Fractions",
    "Inhalt": "Content", "Durchführung": "Procedure", "Analytik": "Analytical data", "Messung": "Measurement", "Datei": "File",
    "Literatur": "References", "Temperatur: {temperatur}      Zeit: {zeit}": "Temperature: {temperatur}      Time: {zeit}",
    "tatsächlich": "actual", "Notizen": "Notes",
    "Schema: {id}. Aufgeführt sind nur Bedingungen, die sich unterscheiden.": "Scheme: {id}. Only conditions that differ are listed.",
    "ohne Produkt": "no product", " und ": " and ", "Einsatz: {stoffe}.": "Amounts: {stoffe}.",
    "Aufreinigung: {liste}.": "Purification: {liste}.", "Ausbeute: {liste}": "Yield: {liste}", "Reaktionsschema": "Reaction scheme",
}
