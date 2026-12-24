"""Probe mit dem echten PubChem (kein Test für pytest, weil PubChem oft überlastet ist): python tests/pubchem_echt.py"""

import sys
import time

from laborjournal import fenster, kern, stoffdaten

# Dichte in g/mL bei Raumtemperatur; None = Feststoff oder Gas, darf nichts eintragen
STOFFE = {"o-Xylol": ("Cc1ccccc1C", 0.88), "Triethylamin": ("CCN(CC)CC", 0.727), "Benzaldehyd": ("O=Cc1ccccc1", 1.045),
          "Brombenzol": ("Brc1ccccc1", 1.495), "Salicylsäure": ("O=C(O)c1ccccc1O", None), "Butan": ("CCCC", None)}

sys.stdout.reconfigure(encoding="utf-8")
falsch = 0
for name, (smiles, soll) in STOFFE.items():
    s = kern.Stoff(name=name, smiles=smiles)
    for _ in range(4):
        try:
            d = stoffdaten.hole(s, fenster.fetch_text)
            break
        except ConnectionError as err:
            d = None
            print(name, err)
            time.sleep(5)
    if d is None:
        continue
    neu = stoffdaten.automatisch(s, d)
    ist = neu.get("density")
    ok = ist is None if soll is None else ist is not None and abs(ist - soll) <= 0.02
    falsch += not ok
    print("ok  " if ok else "FEHLT" if ist is None else "FALSCH", name, neu)
    if not ok:
        print("   ", [e.text for e in d["density"]])
# Namen zu gezeichneten Strukturen; das Dithiol stammt aus einer Rückmeldung, dort fehlte der Name
for smiles in ("CC(NC)c1ccccc1", "COc1ccc(Br)cc1", "CC(S)CC(S)c1ccccc1"):
    s = kern.Stoff(smiles=smiles)
    try:
        print("Name", smiles, kern.hole_name(s, kern.namensfrage(s), fenster.fetch_text), kern.cactus(s, "cas", fenster.fetch_text))
    except (LookupError, ConnectionError) as err:
        print("Name", smiles, type(err).__name__, err)
sys.exit(falsch > 0)
