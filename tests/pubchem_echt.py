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
sys.exit(falsch > 0)
