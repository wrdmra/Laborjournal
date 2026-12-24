"""Gefahrenhinweise (GHS/CLP): Abruf bei PubChem und deutscher Wortlaut der H-Sätze."""

from __future__ import annotations

import json
import re
import string

URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/data/compound/{}/JSON?heading=GHS+Classification"
KEINE = "PubChem ohne Einstufung"
_H = r"(?:EUH|H)\d{3}[A-Za-z]*"
_P = r"P\d{3}"

PIKTOGRAMME = {"GHS01": "Explodierende Bombe", "GHS02": "Flamme", "GHS03": "Flamme über Kreis", "GHS04": "Gasflasche",
               "GHS05": "Ätzwirkung", "GHS06": "Totenkopf", "GHS07": "Ausrufezeichen", "GHS08": "Gesundheitsgefahr",
               "GHS09": "Umwelt"}

H_SAETZE = {
    "H200": "Instabil, explosiv.",
    "H201": "Explosiv, Gefahr der Massenexplosion.",
    "H202": "Explosiv; große Gefahr durch Splitter, Spreng- und Wurfstücke.",
    "H203": "Explosiv; Gefahr durch Feuer, Luftdruck oder Splitter, Spreng- und Wurfstücke.",
    "H204": "Gefahr durch Feuer oder Splitter, Spreng- und Wurfstücke.",
    "H205": "Gefahr der Massenexplosion bei Feuer.",
    "H206": "Gefahr durch Feuer, Druckstoß oder Sprengstücke; erhöhte Explosionsgefahr, wenn das Desensibilisierungsmittel reduziert wird.",
    "H207": "Gefahr durch Feuer oder Sprengstücke; erhöhte Explosionsgefahr, wenn das Desensibilisierungsmittel reduziert wird.",
    "H208": "Gefahr durch Feuer; erhöhte Explosionsgefahr, wenn das Desensibilisierungsmittel reduziert wird.",
    "H220": "Extrem entzündbares Gas.",
    "H221": "Entzündbares Gas.",
    "H222": "Extrem entzündbares Aerosol.",
    "H223": "Entzündbares Aerosol.",
    "H224": "Flüssigkeit und Dampf extrem entzündbar.",
    "H225": "Flüssigkeit und Dampf leicht entzündbar.",
    "H226": "Flüssigkeit und Dampf entzündbar.",
    "H228": "Entzündbarer Feststoff.",
    "H229": "Behälter steht unter Druck: Kann bei Erwärmung bersten.",
    "H230": "Kann auch in Abwesenheit von Luft explosionsartig reagieren.",
    "H231": "Kann auch in Abwesenheit von Luft bei erhöhtem Druck und/oder erhöhter Temperatur explosionsartig reagieren.",
    "H232": "Kann sich bei Kontakt mit Luft spontan entzünden.",
    "H240": "Erwärmung kann Explosion verursachen.",
    "H241": "Erwärmung kann Brand oder Explosion verursachen.",
    "H242": "Erwärmung kann Brand verursachen.",
    "H250": "Entzündet sich in Berührung mit Luft von selbst.",
    "H251": "Selbsterhitzungsfähig; kann in Brand geraten.",
    "H252": "In großen Mengen selbsterhitzungsfähig; kann in Brand geraten.",
    "H260": "In Berührung mit Wasser entstehen entzündbare Gase, die sich spontan entzünden können.",
    "H261": "In Berührung mit Wasser entstehen entzündbare Gase.",
    "H270": "Kann Brand verursachen oder verstärken; Oxidationsmittel.",
    "H271": "Kann Brand oder Explosion verursachen; starkes Oxidationsmittel.",
    "H272": "Kann Brand verstärken; Oxidationsmittel.",
    "H280": "Enthält Gas unter Druck; kann bei Erwärmung explodieren.",
    "H281": "Enthält tiefgekühltes Gas; kann Kälteverbrennungen oder -verletzungen verursachen.",
    "H290": "Kann gegenüber Metallen korrosiv sein.",
    "H300": "Lebensgefahr bei Verschlucken.",
    "H301": "Giftig bei Verschlucken.",
    "H302": "Gesundheitsschädlich bei Verschlucken.",
    "H304": "Kann bei Verschlucken und Eindringen in die Atemwege tödlich sein.",
    "H310": "Lebensgefahr bei Hautkontakt.",
    "H311": "Giftig bei Hautkontakt.",
    "H312": "Gesundheitsschädlich bei Hautkontakt.",
    "H314": "Verursacht schwere Verätzungen der Haut und schwere Augenschäden.",
    "H315": "Verursacht Hautreizungen.",
    "H317": "Kann allergische Hautreaktionen verursachen.",
    "H318": "Verursacht schwere Augenschäden.",
    "H319": "Verursacht schwere Augenreizung.",
    "H330": "Lebensgefahr bei Einatmen.",
    "H331": "Giftig bei Einatmen.",
    "H332": "Gesundheitsschädlich bei Einatmen.",
    "H334": "Kann bei Einatmen Allergie, asthmaartige Symptome oder Atembeschwerden verursachen.",
    "H335": "Kann die Atemwege reizen.",
    "H336": "Kann Schläfrigkeit und Benommenheit verursachen.",
    "H340": "Kann genetische Defekte verursachen.",
    "H341": "Kann vermutlich genetische Defekte verursachen.",
    "H350": "Kann Krebs erzeugen.",
    "H350i": "Kann bei Einatmen Krebs erzeugen.",
    "H351": "Kann vermutlich Krebs erzeugen.",
    "H360": "Kann die Fruchtbarkeit beeinträchtigen oder das Kind im Mutterleib schädigen.",
    "H360F": "Kann die Fruchtbarkeit beeinträchtigen.",
    "H360D": "Kann das Kind im Mutterleib schädigen.",
    "H360FD": "Kann die Fruchtbarkeit beeinträchtigen. Kann das Kind im Mutterleib schädigen.",
    "H360Fd": "Kann die Fruchtbarkeit beeinträchtigen. Kann vermutlich das Kind im Mutterleib schädigen.",
    "H360Df": "Kann das Kind im Mutterleib schädigen. Kann vermutlich die Fruchtbarkeit beeinträchtigen.",
    "H361": "Kann vermutlich die Fruchtbarkeit beeinträchtigen oder das Kind im Mutterleib schädigen.",
    "H361f": "Kann vermutlich die Fruchtbarkeit beeinträchtigen.",
    "H361d": "Kann vermutlich das Kind im Mutterleib schädigen.",
    "H361fd": "Kann vermutlich die Fruchtbarkeit beeinträchtigen. Kann vermutlich das Kind im Mutterleib schädigen.",
    "H362": "Kann Säuglinge über die Muttermilch schädigen.",
    "H370": "Schädigt die Organe.",
    "H371": "Kann die Organe schädigen.",
    "H372": "Schädigt die Organe bei längerer oder wiederholter Exposition.",
    "H373": "Kann die Organe schädigen bei längerer oder wiederholter Exposition.",
    "H400": "Sehr giftig für Wasserorganismen.",
    "H410": "Sehr giftig für Wasserorganismen mit langfristiger Wirkung.",
    "H411": "Giftig für Wasserorganismen, mit langfristiger Wirkung.",
    "H412": "Schädlich für Wasserorganismen, mit langfristiger Wirkung.",
    "H413": "Kann für Wasserorganismen schädlich sein, mit langfristiger Wirkung.",
    "H420": "Schädigt die öffentliche Gesundheit und die Umwelt durch Ozonabbau in der äußeren Atmosphäre.",
    "EUH014": "Reagiert heftig mit Wasser.",
    "EUH018": "Kann bei Verwendung explosionsfähige/entzündbare Dampf/Luft-Gemische bilden.",
    "EUH019": "Kann explosionsfähige Peroxide bilden.",
    "EUH029": "Entwickelt bei Berührung mit Wasser giftige Gase.",
    "EUH031": "Entwickelt bei Berührung mit Säure giftige Gase.",
    "EUH032": "Entwickelt bei Berührung mit Säure sehr giftige Gase.",
    "EUH044": "Explosionsgefahr bei Erhitzen unter Einschluss.",
    "EUH066": "Wiederholter Kontakt kann zu spröder oder rissiger Haut führen.",
    "EUH070": "Giftig bei Berührung mit den Augen.",
    "EUH071": "Wirkt ätzend auf die Atemwege.",
}


def codes(text: str, art: str = "H") -> str:
    """Nur die Kennungen, durch Leerzeichen getrennt: „H225, h319; H300+H310“ → „H225 H319 H300+H310“."""
    muster = _H if art == "H" else _P
    text = re.sub(r"\b(euh|h|p)(?=\d)", lambda m: m[0].upper(), text)
    return " ".join(dict.fromkeys(re.sub(r"\s", "", c) for c in re.findall(rf"\b{muster}(?:\s*\+\s*{muster})*", text)))


def wortlaut(code: str) -> str:
    """Deutscher Satz; leer bei unbekannter Kennung."""
    return " ".join(H_SAETZE.get(c) or H_SAETZE.get(c.rstrip(string.ascii_letters), "") for c in code.split("+")).strip()


def lies(antwort: str) -> dict:
    """PubChem-Antwort → Felder für ``Stoff``. PubChem mischt viele Quellen, darunter weit abweichende Einzelmeldungen; hier
    zählen nur die harmonisierte EU-Einstufung und die Sammelmeldung der ECHA (ab 10 % der Meldungen)."""
    record = json.loads(antwort)["Record"]
    namen = {r["ReferenceNumber"]: r.get("SourceName", "") for r in record.get("Reference", [])}
    quellen: dict[int, dict[str, list]] = {}

    def sammle(teil) -> None:
        for info in teil.get("Information", []):
            quellen.setdefault(info.get("ReferenceNumber"), {}).setdefault(info.get("Name", ""), []).extend(
                info.get("Value", {}).get("StringWithMarkup", []))
        for t in teil.get("Section", []):
            sammle(t)

    sammle(record)
    mit = [n for n, q in quellen.items() if q.get("GHS Hazard Statements")]
    eu = [n for n in mit if "1272/2008" in namen.get(n, "")][:1] + [n for n in mit if "ECHA" in namen.get(n, "")][:1]
    gewaehlt = eu or mit[:1]
    h, p, bilder, signale = [], [], set(), set()
    for q in (quellen[n] for n in gewaehlt):
        for s in q["GHS Hazard Statements"]:
            m = re.match(rf"({_H}(?:\+{_H})*)\s*(?:\((?:[<>]=?\s*)?([\d.]+)%\))?", s.get("String", ""))
            if m and (m[2] is None or float(m[2]) >= 10):
                h.append(m[1])
        for s in q.get("Precautionary Statement Codes", []):
            p += codes(s.get("String", ""), "P").split()
        signale |= {s.get("String") for s in q.get("Signal", [])}
        for s in q.get("Pictogram(s)", []):
            bilder |= {m[0] for k in s.get("Markup", []) if (m := re.search(r"GHS\d\d", k.get("URL", "")))}
    if not h:
        return dict(gefahr_quelle=KEINE)
    return dict(h=" ".join(sorted(set(h))), p=" ".join(sorted(set(p))), piktogramme=" ".join(sorted(bilder)),
                signal="Gefahr" if "Danger" in signale else "Achtung" if "Warning" in signale else "",
                gefahr_quelle="PubChem: " + " und ".join("EU-Einstufung" if "1272" in namen.get(n, "") else
                                                        "ECHA-Meldungen" if "ECHA" in namen.get(n, "") else namen.get(n, "?") for n in gewaehlt))


def hole(cid: int, fetch) -> dict:
    try:
        return lies(fetch(URL.format(cid)))
    except LookupError:  # kein Eintrag bei PubChem
        return dict(gefahr_quelle=KEINE)
    except (ValueError, KeyError, TypeError) as e:
        raise ConnectionError("Antwort von PubChem nicht lesbar") from e
