"""Englische Texte, je Programmteil eine Datei: deutscher Text → englischer Text."""

from . import eingabe, fenster, kern, module

EN: dict[str, str] = {**module.EN, **eingabe.EN, **fenster.EN, **kern.EN}
