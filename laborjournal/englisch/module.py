"""Auswerten, Säule, Planen, Filter und die übrigen Fenster."""

EN: dict[str, str] = {
    # mehrfach gebraucht
    "Abbrechen": "Cancel", "Speichern": "Save", "Schließen": "Close", "Fertig": "Done", "Übernehmen": "Apply",
    "Geplant": "Planned", "Läuft": "Running", "Abgeschlossen": "Completed", "Fehlgeschlagen": "Failed",
    "Ansatz": "Reaction", "Produkt": "Product", "Ausbeute": "Yield", "Temperatur": "Temperature", "Stoff": "Compound",
    "Element": "Element", "Masse": "Mass", "Volumen": "Volume", "Äquivalente": "Equivalents", "{y} %": "{y}%",
    # auswerten.py
    "Umsatz aus NMR": "Conversion from NMR", "Umsatz aus NMR …": "Conversion from NMR…", "Spektrum": "Spectrum",
    "Anzahl H: {titel}": "Number of H: {titel}", "Signal des Edukts": "Starting material signal",
    "Signal des Produkts": "Product signal", "Signal des Standards": "Standard signal",
    "H: wie viele H-Atome im Molekül dieses Signal erzeugen. Der Vorschlag stammt aus dem Integral und kann in einem Gemisch "
    "falsch sein – bitte an der Struktur nachzählen.":
        "H: how many H atoms in the molecule give rise to this signal. The suggestion comes from the integral and may be wrong "
        "in a mixture – please count them on the structure.",
    "Mit internem Standard (ergibt zusätzlich die NMR-Ausbeute)": "With internal standard (also gives the NMR yield)",
    "z. B. 0,5": "e.g. 0.5", "Menge des Standards in mmol": "Amount of standard in mmol", "Ausbeute für": "Yield of",
    "{name}   Integral {integral}": "{name}   integral {integral}", "Bitte die Signale wählen.": "Please choose the signals.",
    "Umsatz aus zwei Integralen eines ausgewerteten ¹H-Spektrums, auf Wunsch mit internem Standard":
        "Conversion from two integrals of a processed ¹H spectrum, optionally with an internal standard",
    "Ergebnis entfernen": "Remove result", "Passt zum Produkt?": "Matches product?",
    "Gespeicherte Auswertungen (NMR, IR, HRMS) mit der Struktur des Produkts vergleichen":
        "Compare the saved analyses (NMR, IR, HRMS) with the product structure",
    # passt.py
    "Passt": "Matches", "Hinweis": "Note", "Widerspruch": "Conflict",
    "„{name}“ ließ sich nicht lesen ({err}).": "“{name}” could not be read ({err}).",
    "„{name}“ ließ sich nicht prüfen ({err}).": "“{name}” could not be checked ({err}).",
    "Die ¹H-Integrale ergeben {gemessen} H, nach der Struktur sind {sichtbar} zu erwarten":
        "The ¹H integrals add up to {gemessen} H; {sichtbar} are expected from the structure",
    "{satz} (dazu {aus} an O oder N, die fehlen können)": "{satz} (plus {aus} on O or N, which may be missing)",
    "{satz} – das passt nicht (Reste von Edukt oder Lösungsmittel mitgezählt?).":
        "{satz} – this does not match (leftover starting material or solvent included?).",
    "{satz} – das passt nicht (Signale nicht integriert oder ein anderer Stoff?).":
        "{satz} – this does not match (signals not integrated, or a different compound?).",
    "IR und ¹H-NMR sprechen beide für eine O–H- oder N–H-Gruppe.": "IR and ¹H NMR both indicate an O–H or N–H group.",
    "Das IR zeigt eine O–H- oder N–H-Bande, im ¹H-NMR fehlt ein passendes breites Signal (es kann im Lösungsmittel verschwinden).":
        "The IR shows an O–H or N–H band, but the ¹H NMR has no matching broad signal (it can disappear in the solvent).",
    "IR und ¹H-NMR zeigen beide einen Aromaten.": "IR and ¹H NMR both show an aromatic ring.",
    "Das IR zeigt einen Aromaten, im ¹H-NMR liegt aber nichts bei 6,5–8,5 ppm.":
        "The IR shows an aromatic ring, but there is nothing at 6.5–8.5 ppm in the ¹H NMR.",
    "Das ¹H-NMR hat Signale bei 6,5–8,5 ppm, im IR ist kein Aromat erkennbar (die Banden können schwach sein).":
        "The ¹H NMR has signals at 6.5–8.5 ppm, but no aromatic ring is apparent in the IR (the bands can be weak).",
    "IR und ¹³C-NMR zeigen beide eine {gruppe}-Gruppe.": "IR and ¹³C NMR both show a {gruppe} group.",
    "Das IR zeigt eine {gruppe}-Bande, im ¹³C-NMR fehlt aber ein Signal bei {bereich} ppm.":
        "The IR shows a {gruppe} band, but the ¹³C NMR has no signal at {bereich} ppm.",
    "Im ¹³C-NMR liegt ein Signal bei {bereich} ppm, im IR fehlt aber die {gruppe}-Bande.":
        "The ¹³C NMR has a signal at {bereich} ppm, but the {gruppe} band is missing in the IR.",
    "Das IR deutet auf „{gruppe}“ hin, die Struktur des Produkts hat diese Gruppe nicht.":
        "The IR suggests “{gruppe}”, but the product structure does not contain this group.",
    "Ob die erwartete Gruppe „{gruppe}“ im IR zu sehen ist, lässt sich nicht sicher sagen.":
        "It is unclear whether the expected group “{gruppe}” is visible in the IR.",
    "Die Gruppe „{gruppe}“ der Struktur wurde im IR nicht erkannt (ihre Bande kann schwach oder verdeckt sein).":
        "The group “{gruppe}” in the structure was not detected in the IR (its band may be weak or hidden).",
    "Im MS-Reiter steht die Formel {formel}, die Struktur des Produkts hat {soll}.":
        "The MS tab gives the formula {formel}, but the product structure has {soll}.",
    "Die gemessene Masse {masse} passt zu {ion} von {formel} (Abweichung {ppm} ppm, erlaubt ±{toleranz} ppm).":
        "The measured mass {masse} matches {ion} of {formel} (deviation {ppm} ppm, allowed ±{toleranz} ppm).",
    "Die gemessene Masse {masse} passt nicht zu {ion} von {formel} (Abweichung {ppm} ppm, erlaubt ±{toleranz} ppm).":
        "The measured mass {masse} does not match {ion} of {formel} (deviation {ppm} ppm, allowed ±{toleranz} ppm).",
    "Das IR zeigt, was nach der Struktur zu erwarten ist: {gruppen}.": "The IR shows what is expected from the structure: {gruppen}.",
    "Die geprüften Punkte passen": "The checked points match", "{kopf} – Vergleich mit {name}:": "{kopf} – comparison with {name}:",
    "Für {name} gibt es noch nichts zu vergleichen.": "There is nothing to compare yet for {name}.",
    "¹H-NMR": "¹H NMR", "¹³C-NMR": "¹³C NMR", "{art} „{name}“": "{art} “{name}”", "Verwendet: {liste}.": "Used: {liste}.",
    "¹³C-NMR wird nur zusammen mit einem IR verglichen.": "¹³C NMR is only compared together with an IR.",
    "Keine Auswertung, also nicht geprüft: {liste}.": "No analysis, so not checked: {liste}.",
    "Automatischer Vergleich mit groben Regeln: ein Hinweis, kein Beweis.": "Automatic comparison using rough rules: a hint, not proof.",
    # abgabe.py
    "IR\n(freiwillig)": "IR\n(optional)", "Schmelz-\npunkt": "Melting\npoint", "Durch-\nführung": "Proce-\ndure",
    "✗ fehlt": "✗ missing", "✗ fehlt?": "✗ missing?", "✗ nicht\nausgewertet": "✗ not\nanalyzed", "– flüssig": "– liquid",
    "✗ nicht\nlesbar": "✗ not\nreadable", "– fehlt": "– missing",
    "Ob das Produkt fest oder flüssig ist, ist nicht bekannt. Bitte Aussehen oder Schmelzpunkt beim Produkt eintragen.":
        "It is not known whether the product is a solid or a liquid. Please enter its appearance or melting point.",
    "Eine Datei ist da, aber keine gespeicherte Auswertung (NMR: Signale; HRMS: Formel und m/z mit drei Nachkommastellen).":
        "There is a file but no saved analysis (NMR: signals; HRMS: formula and m/z with three decimal places).",
    "Die gespeicherte Datei lässt sich nicht lesen.": "The saved file cannot be read.",
    "Flüssiges Produkt, kein Schmelzpunkt nötig.": "Liquid product, no melting point needed.",
    "Nur unvollständige zeigen": "Show incomplete only", "Zurück zur Übersicht": "Back to overview",
    "Wird zusammengestellt …": "Compiling…", "Die Übersicht ließ sich nicht erstellen: {err}": "The overview could not be created: {err}",
    "In diesem Projekt gibt es keine Reaktion zum Abgeben.": "This project has no reaction to submit.",
    "{voll} von 1 Reaktion ist vollständig.": "{voll} of 1 reaction is complete.",
    "{voll} von {n} Reaktionen ist vollständig.": "{voll} of {n} reactions is complete.",
    "{voll} von {n} Reaktionen sind vollständig.": "{voll} of {n} reactions are complete.",
    "Fehlgeschlagene Reaktionen zählen nicht mit: {liste}.": "Failed reactions are not counted: {liste}.",
    "Status: {status}": "Status: {status}", "{ansatz}\nKlick öffnet die Reaktion": "{ansatz}\nClick to open the reaction",
    # massen.py
    "Die Summenformel fehlt. Bitte Struktur oder Formel eintragen.": "The molecular formula is missing. Please enter a structure or formula.",
    "Die Summenformel „{formel}“ ist nicht lesbar.": "The molecular formula “{formel}” cannot be read.",
    "Salz oder Komplex: gerechnet ist nur der größte Teil ({formel}), ohne Gegenion und Kristallwasser.":
        "Salt or complex: only the largest part ({formel}) is calculated, without counterion or water of crystallization.",
    "Bitte die Masse mit mindestens drei Nachkommastellen eingeben, z. B. 195,0877.":
        "Please enter the mass with at least three decimal places, e.g. 195.0877.",
    "Es gibt nichts zu vergleichen: Bei Produkt und Edukten fehlt die Summenformel.":
        "Nothing to compare: the products and starting materials have no molecular formula.",
    "{ion} von {name}, Abweichung {ppm} ppm": "{ion} of {name}, deviation {ppm} ppm",
    "Passt zum Produkt: {produkt}. Achtung, auch ein Edukt passt ({edukt}): Die Masse allein unterscheidet sie nicht.":
        "Matches the product: {produkt}. Caution, a starting material matches too ({edukt}): the mass alone cannot tell them apart.",
    "Passt zum Produkt: {produkt}.": "Matches the product: {produkt}.",
    "Das ist noch Edukt: {edukt}.": "This is still starting material: {edukt}.",
    "Passt zu keinem Ion von Produkt oder Edukt (erlaubt ±{toleranz} ppm). Am nächsten: {satz}.":
        "Matches no ion of a product or starting material (allowed ±{toleranz} ppm). Closest: {satz}.",
    "Erwartete Massen": "Expected masses", "Ion": "Ion", "exakte Masse (m/z)": "Exact mass (m/z)",
    "M (neutral, monoisotopisch)": "M (neutral, monoisotopic)", "Klick auf eine Zeile kopiert die Masse.": "Click a row to copy the mass.",
    "Noch kein Produkt eingetragen.": "No product entered yet.", "z. B. 195,0877": "e.g. 195.0877", "Gefundene Masse": "Mass found",
    "{masse} kopiert.": "{masse} copied.",
    # planen.py
    "Die Molmasse des Produkts fehlt, deshalb lässt sich keine Masse umrechnen. Bitte mmol angeben.":
        "The molar mass of the product is missing, so a mass cannot be converted. Please enter mmol.",
    "Nicht lesbar: „{wort}“ (Beispiele: 500 mg, 2 mmol)": "Cannot read “{wort}” (examples: 500 mg, 2 mmol)",
    "Menge noch unbekannt, weil eine spätere Stufe noch nicht berechnet werden kann.":
        "Amount not yet known because a later step cannot be calculated yet.",
    "Bitte die erwartete Ausbeute eintragen.": "Please enter the expected yield.",
    "Der Vorlage fehlt die Molmasse des Produkts (Formel eintragen).": "The template has no molar mass for the product (enter a formula).",
    "Der Vorlage {id} fehlen Mengen: Der Bezug (1,00 Äq.) braucht eine Einwaage.":
        "Template {id} lacks amounts: the reference (1.00 equiv) needs an amount weighed.",
    "Die Vorlage {id} hat keine Stöchiometrie, aus der sich das Produkt berechnen lässt (Edukt mit Menge nötig).":
        "Template {id} has no stoichiometry from which to calculate the product (a starting material with an amount is needed).",
    "{name}: {masse} sind kaum genau wägbar, Stammlösung?": "{name}: {masse} is hard to weigh accurately – use a stock solution?",
    "Der Ansatz ist {n}-mal größer als die Vorlage: Kühlung und Zugabe bedenken.":
        "This is a {n}-fold scale-up of the template: consider cooling and addition.",
    "aus der Ausbeute von {id}": "yield of {id}", "beste Ausbeute einer ähnlichen Reaktion ({id})": "best yield of a similar reaction ({id})",
    "Ansatz planen": "Plan reaction", "z. B. 500 mg oder 2 mmol": "e.g. 500 mg or 2 mmol", "Anlegen": "Create",
    "Legt die berechneten Stufen als neue geplante Reaktionen an": "Creates the calculated steps as new planned reactions",
    "<b>{name}</b> ({id}) als Vorlage. Die Vorlage bleibt unverändert.": "<b>{name}</b> ({id}) is the template. It will not be changed.",
    "Benötigte Menge Produkt": "Amount of product needed",
    "Bitte die benötigte Menge Produkt eintragen.": "Please enter the amount of product you need.",
    "Stufe {i} von {n}: {name}": "Step {i} of {n}: {name}",
    "Diese Stufe mitplanen (aus: Zwischenprodukt ist schon da)": "Include this step (off: the intermediate is already available)",
    "ohne Ausbeute": "no yield", " · fehlgeschlagen": " · failed", "Ansatz {id}": "Reaction {id}", "z. B. 85": "e.g. 85",
    "Erwartete Ausbeute (%)": "Expected yield (%)",
    "Mehr als {n} Stufen werden nicht geplant: Der Weg ist hier abgeschnitten.":
        "No more than {n} steps are planned: the route is cut off here.",
    "Vorschlag: {herkunft}": "Suggested: {herkunft}", "Keine Ausbeute bekannt.": "No yield known.",
    "{n} Reaktionen anlegen": "Create {n} reactions", "Ist schon da: gebraucht werden {n} mmol.": "Already available: {n} mmol needed.",
    "Ist schon da.": "Already available.", "Faktor gegenüber {id}: {faktor}": "Scale factor relative to {id}: {faktor}",
    ", Gehalt {x} %": ", purity {x}%", "erwartet {y} %": "expected {y}%", " (Ziel)": " (target)",
    # filter.py, filterdialog.py
    "als Edukt": "as starting material", "(Edukt)": "(starting material)", "als Reagenz": "as reagent", "(Reagenz)": "(reagent)",
    "als Katalysator": "as catalyst", "(Katalysator)": "(catalyst)", "als Lösungsmittel": "as solvent",
    "(Lösungsmittel)": "(solvent)", "als Produkt": "as product", "(Produkt)": "(product)",
    "„{wort}“ ist keine Zahl.": "“{wort}” is not a number.",
    "„{wort}“ ist kein Datum (TT.MM.JJJJ).": "“{wort}” is not a date (YYYY-MM-DD or DD.MM.YYYY).",
    "„{wort}“ ist kein Elementsymbol (z. B. Pd, B, F).": "“{wort}” is not an element symbol (e.g. Pd, B, F).",
    "{was} {von} bis {bis}{einheit}": "{was} {von} to {bis}{einheit}", "{was} ab {von}{einheit}": "{was} from {von}{einheit}",
    "{was} bis {bis}{einheit}": "{was} up to {bis}{einheit}", "\u00a0%": "%", "NMR-Umsatz": "NMR conversion",
    "{was} „{wert}“": "{was} “{wert}”", "angelegt": "created", "Angelegt": "Created", "Filter": "Filter",
    "Zeigt Reaktionen, die alles Ausgefüllte erfüllen. Leere Felder zählen nicht.":
        "Shows reactions that meet everything you fill in. Empty fields are ignored.",
    "Rolle egal": "Any role", "Ausbeute in %": "Yield in %", "NMR-Umsatz in %": "NMR conversion in %",
    "von, z. B. 70": "from, e.g. 70", "von": "from", "bis": "to", "Enthält Stoff": "Contains compound",
    "Name, Formel, z. B. DCM": "Name or formula, e.g. DCM", "Enthält Element": "Contains element", "z. B. Pd": "e.g. Pd",
    "Temperatur in °C": "Temperature in °C", "von, z. B. -78": "from, e.g. -78", "%d.%m.%Y": "%Y-%m-%d",
    "von TT.MM.JJJJ": "from YYYY-MM-DD", "bis TT.MM.JJJJ": "to YYYY-MM-DD", "Außerdem filtert schon: {dazu}": "Also filtering: {dazu}",
    "Anzeigen": "Show", "Felder leeren": "Clear fields", "{titel}: „von“ liegt über „bis“.": "{titel}: “from” is greater than “to”.",
    "<b>1 Reaktion</b>": "<b>1 reaction</b>", "<b>{n} Reaktionen</b>": "<b>{n} reactions</b>",
    # saeule.py
    "Bitte mit Einheit eintragen, z. B. {wort} g oder {wort} mg.": "Please include a unit, e.g. {wort} g or {wort} mg.",
    "„{wort}“ ist kein Rf-Wert (0 bis 1, z. B. 0,35).": "“{wort}” is not an Rf value (0 to 1, e.g. 0.35).",
    "Ohne beide Rf-Werte ist vorsichtig mit einer schwierigen Trennung gerechnet.":
        "Without both Rf values, a difficult separation is assumed to be on the safe side.",
    "Die Flecken liegen sehr dicht beieinander (ΔRf unter 0,1). Besser erst ein anderes Laufmittel suchen.":
        "The spots are very close together (ΔRf below 0.1). It is better to look for another eluent first.",
    "Das Produkt läuft weit. Ein unpolareres Laufmittel mit Rf um 0,35 trennt meist besser.":
        "The product runs high. A less polar eluent giving Rf around 0.35 usually separates better.",
    "Das Produkt läuft kaum. Ein polareres Laufmittel mit Rf um 0,35 spart Zeit und Lösungsmittel.":
        "The product hardly moves. A more polar eluent giving Rf around 0.35 saves time and solvent.",
    "So große Mengen sind nur hochgerechnet; mehrere kleinere Säulen sind oft einfacher.":
        "Values for amounts this large are only extrapolated; several smaller columns are often easier.",
    "Zusammen {summe}": "Total {summe}",
    "Zusammen {summe} von {roh} Rohprodukt ({prozent} %)": "Total {summe} from {roh} crude product ({prozent}%)",
    "Säule": "Column", "z. B. 1,2 g": "e.g. 1.2 g", "bitte wählen": "please choose", "z. B. 0,35": "e.g. 0.35",
    "z. B. 0,60": "e.g. 0.60", "Rohprodukt": "Crude product", "Produktfleck auf der DC": "Product spot on TLC",
    "Rf Produkt": "Product Rf", "Rf nächster Fleck": "Rf of nearest spot", "Vorschlag übernehmen": "Apply suggestion",
    "Trägt Kieselgel, Durchmesser und Fraktionsgröße ein, dazu das Laufmittel der DC, wenn noch keines dasteht":
        "Fills in silica gel, diameter and fraction size, plus the TLC eluent if none is entered yet",
    "Kieselgel": "Silica gel", "Ø innen": "Inner Ø", "je Fraktion": "per fraction", "Fraktionen": "Fractions", "Inhalt": "Contents",
    "Säule planen": "Plan column", "Verwendet": "Used",
    "Trage die Masse des Rohprodukts ein, dann erscheint hier ein Vorschlag.":
        "Enter the mass of the crude product to get a suggestion here.",
    "Vorschlag: {kieselgel} Kieselgel, Säule mit {durchmesser} Innendurchmesser, Fraktionen zu {fraktion}, "
    "etwa {laufmittel} Laufmittel.":
        "Suggestion: {kieselgel} silica gel, column with {durchmesser} inner diameter, {fraktion} fractions, "
        "about {laufmittel} of eluent.",
    "Faustregel für Flash-Säulen (15 cm Kieselgel, 40–63 µm): ein Startwert, keine Garantie.":
        "Rule of thumb for flash columns (15 cm silica gel, 40–63 µm): a starting point, not a guarantee.",
    "z. B. 12–20": "e.g. 12–20", "z. B. Produkt, farbloses Öl": "e.g. product, colorless oil", "z. B. 850 mg": "e.g. 850 mg",
    # fotos.py
    "Handyfotos übernehmen": "Import phone photos", "\nschon im Journal": "\nalready in notebook",
    "Ordner: {ordner}\nAnklicken, was zu dieser Reaktion gehört. Die Fotos werden kopiert, die Originale bleiben.":
        "Folder: {ordner}\nClick the photos that belong to this reaction. They are copied; the originals stay.",
    "In diesem Ordner sind noch keine Fotos.": "There are no photos in this folder yet.",
    "{n} neues Foto liegt im iPhone-Format HEIC vor, das sich hier nicht anzeigen lässt.":
        "{n} new photo is in the iPhone HEIC format, which cannot be shown here.",
    "{n} neue Fotos liegen im iPhone-Format HEIC vor, das sich hier nicht anzeigen lässt.":
        "{n} new photos are in the iPhone HEIC format, which cannot be shown here.",
    "Am iPhone unter Einstellungen → Kamera → Formate „Maximale Kompatibilität“ wählen, dann kommen neue Fotos als JPG.":
        "On the iPhone, choose Settings → Camera → Formats → Most Compatible; new photos will then be saved as JPG.",
    "Gezeigt sind die neuesten {n} von {alle} Fotos.": "Showing the newest {n} of {alle} photos.",
    "Anderer Ordner …": "Other folder…", "1 Foto übernehmen": "Import 1 photo", "{n} Fotos übernehmen": "Import {n} photos",
    # geraete.py
    "Kristallstruktur": "Crystal structure", "Tabelle": "Table", "Spektrum": "Spectrum",
    "Messungen übernehmen": "Import measurements", "Name": "Name", "Zeit": "Time", "Ort": "Location", "Art": "Type",
    "{art}, {n} Experimente": "{art}, {n} experiments", "{name} (schon im Journal)": "{name} (already in notebook)",
    "Anklicken, was zu dieser Reaktion gehört. Es wird kopiert, die Ordner der Geräte bleiben unverändert.":
        "Click what belongs to this reaction. It is copied; the instrument folders stay unchanged.",
    "Zurzeit nicht erreichbar: {ordner}": "Cannot be reached at the moment: {ordner}",
    "Noch nicht dabei, weil gerade erst geschrieben: {n}. In ein paar Minuten noch einmal nachsehen.":
        "Not yet listed because only just written: {n}. Look again in a few minutes.",
    "Sehr viele Dateien: Es wurde nicht alles durchgesehen. Bitte einen Unterordner wählen.":
        "Very many files: not everything was searched. Please choose a subfolder.",
    "Keine Messungen gefunden.": "No measurements found.",
    "Gezeigt sind die neuesten {n} von {alle} Messungen.": "Showing the newest {n} of {alle} measurements.",
    "Ordner hinzufügen …": "Add folder…", "Nicht mehr überwachen: {ordner}": "Stop watching: {ordner}", "Ordner": "Folders",
    "1 Messung übernehmen": "Import 1 measurement", "{n} Messungen übernehmen": "Import {n} measurements",
    "Messungen vom Gerät …": "From instruments…",
    "Neue Dateien aus den Ordnern übernehmen, in denen die Messgeräte ablegen": "Import new files from the folders your instruments save to",
    "Neue Messungen ({neu}) …": "New measurements ({neu})…",
    "Ordner wählen, in dem ein Messgerät seine Dateien ablegt": "Choose a folder that an instrument saves its files to",
    "Messungen werden gesucht …": "Searching for measurements…",
    "Die Messungen ließen sich nicht suchen: {fehler}": "Could not search for measurements: {fehler}",
    "Nicht übernommen, weil sich gerade etwas ändert: {namen}": "Not imported because something is still changing: {namen}",
    # ueberlagern.py
    "Messungen vergleichen …": "Compare measurements…", "Messungen vergleichen": "Compare measurements",
    "Mehrere Messungen derselben Art in einem Diagramm, auch aus anderen Reaktionen":
        "Several measurements of the same kind in one graph, also from other reactions",
    "Auch aus anderen Reaktionen: Nummer, Name oder Bezeichnung suchen": "Also from other reactions: search number, name or label",
    "Vergleichen": "Compare",
    "Mindestens zwei Messungen derselben Art ankreuzen, z. B. zwei IR-Spektren.":
        "Tick at least two measurements of the same kind, e.g. two IR spectra.",
    "nicht vergleichbar": "cannot be compared",
    "NMR-Spektren lassen sich hier nicht vergleichen. Innerhalb einer Reaktion geht es so: ein NMR-Spektrum "
    "öffnen und in der Liste links mit Strg weitere anklicken.":
        "NMR spectra cannot be compared here. Within one reaction: open an NMR spectrum and Ctrl-click further ones in the list "
        "on the left.",
    "Diese Dateien lassen sich nicht vergleichen: {namen}": "These files cannot be compared: {namen}",
    "Bitte nur Messungen derselben Art wählen. Angekreuzt sind: {arten}":
        "Please choose measurements of one kind only. Ticked: {arten}",
    "Versetzt untereinander": "Offset (stacked)",
    "Vergleich": "Comparison", "Vergleich: {art}": "Comparison: {art}",
    "Gezeigt sind die Messdaten selbst, ohne die Bearbeitungen aus der Auswertung. Es wird nichts verändert.":
        "Shown is the measured data itself, without the edits from the analysis. Nothing is changed.",
}

EN.update({  # bedingungen.py
    "Lösungsmittel": "Solvent", "Schichtdicke (cm)": "Path length (cm)", "Atmosphäre": "Atmosphere",
    "Heizrate (K/min)": "Heating rate (K/min)", "Laser (nm)": "Laser (nm)", "Temperatur (°C)": "Temperature (°C)",
    "Streuwinkel (°)": "Scattering angle (°)", "Wellenlänge (nm)": "Wavelength (nm)", "Viskosität (mPa·s)": "Viscosity (mPa·s)",
    "Brechungsindex": "Refractive index", "Mikrowellenfrequenz (GHz)": "Microwave frequency (GHz)", "Strahlung": "Radiation",
    "Bezugselektrode": "Reference electrode", "Vorschub (mV/s)": "Scan rate (mV/s)", "Methode": "Method",
    "Ionisation": "Ionization", "Ion": "Ion", "Zeiteinheit": "Time unit", "Messbedingungen:": "Measurement conditions:",
    "Übernehmen": "Apply",
    "Noch keine Zeile: bitte Messbedingungen bestätigen ({was}).": "No line yet: please confirm the measurement conditions ({was}).",
    "Nicht bestätigte Voreinstellungen: {was}": "Unconfirmed default settings: {was}",
    "„{name}“: Die Zeile fehlt im Bericht, bitte beim Spektrum die Messbedingungen bestätigen ({was}).":
        "“{name}”: its line is missing from the report; please confirm the measurement conditions for the spectrum ({was}).",
})
