"""Ansatz planen: Aus der gewünschten Menge Produkt und der erwarteten Ausbeute die Einwaagen zurückrechnen, auch über
mehrere Stufen (Logik und Dialog). Gerechnet wird mit ``kern.rechne`` und ``kern.skaliere``; die Vorlagen bleiben unverändert."""

from __future__ import annotations

import html
from dataclasses import dataclass, field, replace

from peakwerk import ansatz, ui
from PySide6 import QtCore, QtWidgets

from . import kern, sprache, suche, syntheseweg
from .kern import Experiment, Stoff
from .sprache import t

Qt = QtCore.Qt
MAX_STUFEN = 10  # shortcut: mehr Stufen werden nicht geplant (ehrlich im Dialog gemeldet), erhöhen, wenn Wege länger sind
GROSS = 5  # ab so viel mal größer als die Vorlage kommt der Hinweis zu Kühlung und Zugabe


@dataclass
class Stufe:
    schluessel: str
    e: Experiment  # Vorlage
    zeile: int  # Index der Produktzeile in e.rows
    mitplanen: bool = True
    ausbeute: float | None = None  # erwartet, %
    herkunft: str = ""  # woher der Vorschlag für die Ausbeute stammt
    noetig: float | None = None  # mmol Produkt, die diese Stufe liefern muss
    faktor: float | None = None
    rows: list[Stoff] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)
    fehler: str = ""
    vorstufen: list[str] = field(default_factory=list)


def lies_ziel(text: str, molmasse: float | None) -> float:
    """„500 mg“ oder „2 mmol“ → mmol Produkt (leer: 0); ``ValueError`` mit verständlichem Text."""
    for groesse in ("masse", "n"):
        try:
            einheit, wert = kern.lies_menge(text, groesse)
        except ValueError:
            continue
        if wert is None:
            return 0.0
        if einheit == "n":
            return wert
        if not molmasse:
            raise ValueError(t("Die Molmasse des Produkts fehlt, deshalb lässt sich keine Masse umrechnen. Bitte mmol angeben."))
        return wert * (1000 if einheit == "g" else 1) / molmasse
    raise ValueError(t("Nicht lesbar: „{wort}“ (Beispiele: 500 mg, 2 mmol)", wort=text))


def skaliert(rows: list[Stoff], faktor: float) -> list[Stoff]:
    neu = [replace(r) for r in rows]
    kern.skaliere(neu, faktor)
    return neu


def rechne_stufe(s: Stufe) -> None:
    """Füllt ``faktor``, ``rows`` und ``hinweise`` oder ``fehler`` aus ``noetig`` und ``ausbeute``."""
    s.faktor, s.rows, s.hinweise, s.fehler = None, [], [], ""
    if s.noetig is None:
        s.fehler = t("Menge noch unbekannt, weil eine spätere Stufe noch nicht berechnet werden kann.")
        return
    if not s.ausbeute:
        s.fehler = t("Bitte die erwartete Ausbeute eintragen.")
        return
    res = kern.rechne(s.e.rows)
    produkt = res.rows[s.zeile]
    if not produkt.m:
        s.fehler = t("Der Vorlage fehlt die Molmasse des Produkts (Formel eintragen).")
    elif not res.n_ref:
        s.fehler = t("Der Vorlage {id} fehlen Mengen: Der Bezug (1,00 Äq.) braucht eine Einwaage.", id=s.e.id)
    elif not produkt.theo_n:
        s.fehler = t("Die Vorlage {id} hat keine Stöchiometrie, aus der sich das Produkt berechnen lässt (Edukt mit Menge nötig).", id=s.e.id)
    if s.fehler:
        return
    s.faktor = s.noetig / (s.ausbeute / 100 * produkt.theo_n)
    s.rows = skaliert(s.e.rows, s.faktor)
    for r, o in zip(s.rows, kern.rechne(s.rows).rows):
        if r.role not in (kern.PRODUKT, kern.LOESUNGSMITTEL) and r.conc is None and o.mass is not None and o.mass < 1:
            s.hinweise.append(t("{name}: {masse} sind kaum genau wägbar, Stammlösung?", name=sprache.label(r),
                                masse=ansatz.mass_text(o.mass, sprache.deutsch())))
    if s.faktor > GROSS:
        s.hinweise.append(t("Der Ansatz ist {n}-mal größer als die Vorlage: Kühlung und Zugabe bedenken.", n=f"{s.faktor:.0f}"))


def ausbeute_vorschlag(e: Experiment, zeile: int, andere: list[Experiment], schluessel: str) -> tuple[float | None, str]:
    """Tatsächliche Ausbeute dieser Reaktion, sonst die beste der anderen (nicht fehlgeschlagenen); ohne beides leer."""
    if (y := kern.rechne(e.rows).rows[zeile].yield_pct) is not None:
        return y, t("aus der Ausbeute von {id}", id=e.id)
    paare = [(y, x) for x in andere if x.status != kern.STATUS[3] and schluessel and (y := syntheseweg.ausbeute(x, schluessel)) is not None]
    if not paare:
        return None, ""
    y, x = max(paare, key=lambda p: p[0])
    return y, t("beste Ausbeute einer ähnlichen Reaktion ({id})", id=x.id)


def _schluessel(x: Experiment, z: int) -> str:
    return syntheseweg._inchikey(x.rows[z].smiles) if syntheseweg._mol(x.rows[z].smiles) is not None else f"ziel{z}"


def plane(netz: syntheseweg.Netz, e: Experiment, zeile: int, noetig: float | None, alle: list[Experiment],
          wahl: dict | None = None, aus: set | None = None, ausbeuten: dict | None = None) -> tuple[list[Stufe], bool]:
    """Stufen vom Anfang des Weges bis zu ``e`` und ob wegen ``MAX_STUFEN`` abgeschnitten wurde.
    ``wahl``: Schlüssel → gewählter Ansatz, ``aus``: nicht mitgeplante Zwischenprodukte, ``ausbeuten``: Schlüssel → % (von Hand)."""
    wahl, aus, ausbeuten = wahl or {}, aus or set(), ausbeuten or {}
    ziel = _schluessel(e, zeile)
    stufen: dict[str, Stufe] = {}
    nach: list[str] = []  # fertig durchlaufen, Vorstufen vor ihren Verbrauchern
    begrenzt = False

    def lege(k: str, x: Experiment, z: int) -> None:
        y, woher = ausbeute_vorschlag(x, z, alle if k == ziel else [v for v in netz.herstellung.get(k, []) if v is not x], k)
        stufen[k] = Stufe(k, x, z, k not in aus, ausbeuten.get(k, y), "" if k in ausbeuten else woher)

    def gehe(k: str, pfad: frozenset) -> None:
        nonlocal begrenzt
        st = stufen[k]
        if st.mitplanen:
            for v in syntheseweg.stoffe(st.e, kern.EDUKT):
                if v == k or v not in netz.herstellung or v in pfad:  # in pfad: Kreis, wird nicht noch einmal durchlaufen
                    continue
                if v not in stufen:
                    if len(stufen) >= MAX_STUFEN:
                        begrenzt = True
                        continue
                    x = wahl.get(v) or syntheseweg.vorschlag(netz.herstellung[v], v)
                    lege(v, x, next(i for i in range(len(x.rows)) if x.rows[i].role == kern.PRODUKT and _schluessel(x, i) == v))
                    gehe(v, pfad | {v})
                st.vorstufen.append(v)
        nach.append(k)

    lege(ziel, e, zeile)
    stufen[ziel].mitplanen = True
    gehe(ziel, frozenset({ziel}))
    bedarf = {ziel: noetig} if noetig else {}
    for k in reversed(nach):  # Verbraucher zuerst: ihre Mengen addieren sich bei den Vorstufen
        st = stufen[k]
        st.noetig = bedarf.get(k)
        if not st.mitplanen:
            continue
        rechne_stufe(st)
        for r, o in zip(st.rows, kern.rechne(st.rows).rows if st.rows else []):
            v = syntheseweg._inchikey(r.smiles) if syntheseweg._mol(r.smiles) is not None else ""
            if r.role == kern.EDUKT and o.n and v in st.vorstufen:
                bedarf[v] = bedarf.get(v, 0.0) + o.n
    return [stufen[k] for k in nach], begrenzt


def lege_an(journal: kern.Journal, stufen: list[Stufe], projekt: str) -> list[Experiment]:
    """Je berechneter Stufe eine neue geplante Reaktion mit den neuen Mengen; zuerst die erste Stufe."""
    neue = []
    for st in stufen:
        if st.mitplanen and st.faktor:
            neu = journal.dupliziere(st.e, projekt, True)
            neu.rows[:] = skaliert(neu.rows, st.faktor)
            journal.speichere(neu)
            neue.append(neu)
    return neue


# ------------------------------------------------------------------ Dialog
def _prozent_text(y: float | None) -> str:
    return "" if y is None else sprache.komma(f"{y:.1f}".rstrip("0").rstrip("."))


class Dialog(QtWidgets.QDialog):
    """Menge und erwartete Ausbeute eingeben; die Einwaagen erscheinen sofort. ``stufen`` und ``projekt`` gelten nach ``exec``."""

    def __init__(self, parent, e: Experiment, journal: kern.Journal) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Ansatz planen"))
        self.resize(820, 700)
        self.e, self.journal, self.stufen, self.projekt = e, journal, [], e.projekt
        self.netz = syntheseweg.Netz(syntheseweg.baum(journal, e.projekt))
        self.aehnliche = suche.aehnliche(e, journal.experimente.values())
        self.wahl: dict[str, Experiment] = {}
        self.aus: set[str] = set()
        self.ausbeuten: dict[str, float | None] = {}
        self.karten: dict[str, dict] = {}
        self.produkte = [i for i, r in enumerate(e.rows) if r.role == kern.PRODUKT]
        self.produkt = QtWidgets.QComboBox()
        for i in self.produkte:
            self.produkt.addItem(sprache.label(e.rows[i]), i)
        self.produkt.currentIndexChanged.connect(self._neu_beginnen)
        self.menge = QtWidgets.QLineEdit(placeholderText=t("z. B. 500 mg oder 2 mmol"))
        self.menge.textChanged.connect(self._fuelle)
        self.meldung = QtWidgets.QLabel(wordWrap=True)
        self.inhalt = QtWidgets.QVBoxLayout()
        blatt = QtWidgets.QWidget(objectName="blatt")
        QtWidgets.QVBoxLayout(blatt).addLayout(self.inhalt)
        rolle = QtWidgets.QScrollArea(widgetResizable=True)
        rolle.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        rolle.setWidget(blatt)
        self.grenze = ui.muted("")
        self.anlegen = ui.button(t("Anlegen"), self.accept, t("Legt die berechneten Stufen als neue geplante Reaktionen an"), primary=True)
        knoepfe = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        knoepfe.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText(t("Abbrechen"))
        knoepfe.addButton(self.anlegen, QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        knoepfe.rejected.connect(self.reject)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel(t("<b>{name}</b> ({id}) als Vorlage. Die Vorlage bleibt unverändert.",
                                         name=html.escape(kern.anzeigename(e, e.id)), id=e.id), wordWrap=True))
        zeile = QtWidgets.QHBoxLayout()
        if len(self.produkte) > 1:
            zeile.addWidget(QtWidgets.QLabel(t("Produkt")))
            zeile.addWidget(self.produkt)
        zeile.addWidget(QtWidgets.QLabel(t("Benötigte Menge Produkt")))
        zeile.addWidget(self.menge, 1)
        lay.addLayout(zeile)
        lay.addWidget(self.meldung)
        lay.addWidget(rolle, 1)
        lay.addWidget(self.grenze)
        lay.addWidget(knoepfe)
        self._neu_beginnen()
        self.menge.setFocus()

    # -------------------------------------------------------------- Aufbau
    @property
    def zeile(self) -> int:
        return self.produkt.currentData()

    def _neu_beginnen(self) -> None:
        self.wahl, self.aus, self.ausbeuten = {}, set(), {}
        self._baue()

    def _noetig(self) -> float | None:
        """mmol Produkt aus dem Eingabefeld; ``None`` mit Meldung, solange nichts Brauchbares dasteht."""
        try:
            n = lies_ziel(self.menge.text(), kern.rechne(self.e.rows).rows[self.zeile].m)
        except ValueError as err:
            self.meldung.setText(f"<span style='color:#b00020'>{html.escape(str(err))}</span>")
            return None
        self.meldung.setText("" if n else t("Bitte die benötigte Menge Produkt eintragen."))
        return n or None

    def _plane(self, noetig: float | None) -> tuple[list[Stufe], bool]:
        return plane(self.netz, self.e, self.zeile, noetig, self.aehnliche, self.wahl, self.aus, self.ausbeuten)

    def _baue(self) -> None:
        """Karten neu aufbauen (nur wenn sich die Stufen ändern, nicht beim Tippen)."""
        while self.inhalt.count():
            if w := self.inhalt.takeAt(0).widget():
                w.deleteLater()
        self.karten = {}
        stufen, _ = self._plane(None)
        for i, st in enumerate(stufen):
            self.inhalt.addWidget(self._karte(i, len(stufen), st, st.schluessel == stufen[-1].schluessel))
        self.inhalt.addStretch(1)
        self._fuelle()

    def _karte(self, i: int, n: int, st: Stufe, ziel: bool) -> QtWidgets.QFrame:
        k = st.schluessel
        karte = QtWidgets.QFrame()
        karte.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        lay = QtWidgets.QVBoxLayout(karte)
        name = sprache.label(st.e.rows[st.zeile])
        lay.addWidget(QtWidgets.QLabel(t("Stufe {i} von {n}: {name}", i=i + 1, n=n, name=name) if n > 1 else name, objectName="paneTitle", wordWrap=True,
                                       textFormat=QtCore.Qt.TextFormat.PlainText))
        zeile = QtWidgets.QHBoxLayout()
        if not ziel:
            haken = QtWidgets.QCheckBox(t("Diese Stufe mitplanen (aus: Zwischenprodukt ist schon da)"), checked=st.mitplanen)
            haken.toggled.connect(lambda an, k=k: ((self.aus.discard(k) if an else self.aus.add(k)), self._baue()))
            zeile.addWidget(haken)
        ansaetze = self.netz.herstellung.get(k, [])
        if not ziel and len(ansaetze) > 1:
            wahl = QtWidgets.QComboBox()
            for x in ansaetze:
                y = syntheseweg.ausbeute(x, k)
                wahl.addItem(f"{x.id} · {kern.anzeigename(x)[:30]} · " + (t("ohne Ausbeute") if y is None else t("{y} %", y=f"{y:.0f}"))
                             + (t(" · fehlgeschlagen") if x.status == kern.STATUS[3] else ""))
            wahl.setCurrentIndex(ansaetze.index(st.e))
            wahl.currentIndexChanged.connect(lambda j, k=k, a=ansaetze: (self.wahl.__setitem__(k, a[j]), self.ausbeuten.pop(k, None),
                                                                         self._baue()))
            zeile.addWidget(QtWidgets.QLabel(t("Ansatz")))
            zeile.addWidget(wahl)
        elif not ziel:
            zeile.addWidget(QtWidgets.QLabel(t("Ansatz {id}", id=st.e.id)))
        zeile.addStretch(1)
        lay.addLayout(zeile)
        karte_ = {"karte": karte}
        if st.mitplanen:
            ausb = QtWidgets.QLineEdit(_prozent_text(st.ausbeute), placeholderText=t("z. B. 85"))
            ausb.setMaximumWidth(80)
            ausb.textEdited.connect(lambda text, k=k: self._ausbeute(k, text))
            quelle = ui.muted("")
            karte_ |= {"ausbeute": ausb, "quelle": quelle}
            lay.addLayout(ui.row(t("Erwartete Ausbeute (%)"), ausb, quelle, stretch_last=True))
            tab = QtWidgets.QTableWidget(0, 5)
            tab.setHorizontalHeaderLabels([t("Stoff"), t("Masse"), t("Volumen"), "mmol", t("Äquivalente")])
            tab.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
            tab.verticalHeader().setVisible(False)
            tab.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
            tab.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
            tab.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            lay.addWidget(tab)
            karte_["tabelle"] = tab
        karte_["text"] = QtWidgets.QLabel(wordWrap=True)
        lay.addWidget(karte_["text"])
        self.karten[k] = karte_
        return karte

    # -------------------------------------------------------------- Rechnen beim Tippen
    def _ausbeute(self, k: str, text: str) -> None:
        try:
            y = float(text.strip().replace(",", ".").rstrip("%").strip()) if text.strip() else None
        except ValueError:
            y = None
        self.ausbeuten[k] = y if y and 0 < y <= 100 else None
        self._fuelle()

    def _fuelle(self) -> None:
        noetig = self._noetig()
        stufen, begrenzt = self._plane(noetig)
        self.stufen = stufen
        self.grenze.setText(t("Mehr als {n} Stufen werden nicht geplant: Der Weg ist hier abgeschnitten.", n=MAX_STUFEN) if begrenzt else "")
        self.grenze.setVisible(begrenzt)
        for st in stufen:
            kk = self.karten.get(st.schluessel)
            if kk is None:
                return  # Stufen haben sich geändert, _baue kommt gleich
            if "quelle" in kk:
                kk["quelle"].setText(t("Vorschlag: {herkunft}", herkunft=st.herkunft) if st.herkunft
                                     else ("" if st.ausbeute else t("Keine Ausbeute bekannt.")))
            kk["text"].setText(self._text(st, noetig))
            if "tabelle" in kk:
                self._tabelle(kk["tabelle"], st)
        self.anlegen.setEnabled(any(st.mitplanen and st.faktor for st in stufen))
        n = sum(1 for st in stufen if st.mitplanen and st.faktor)
        self.anlegen.setText(t("Anlegen") if n < 2 else t("{n} Reaktionen anlegen", n=n))

    def _text(self, st: Stufe, noetig: float | None) -> str:
        if noetig is None and st.mitplanen:
            return ""
        if not st.mitplanen:
            return (t("Ist schon da: gebraucht werden {n} mmol.", n=ansatz.sig(st.noetig, 3, sprache.deutsch())) if st.noetig
                    else t("Ist schon da."))
        zeilen = []
        if st.fehler:
            zeilen.append(f"<span style='color:#b00020'>{html.escape(st.fehler)}</span>")
        elif st.faktor:
            zeilen.append(t("Faktor gegenüber {id}: {faktor}", id=st.e.id, faktor=ansatz.sig(st.faktor, 3, sprache.deutsch())))
        zeilen += [html.escape(h) for h in st.hinweise]
        return "<br>".join(zeilen)

    def _tabelle(self, tab: QtWidgets.QTableWidget, st: Stufe) -> None:
        tab.setRowCount(0)
        if st.faktor is None:
            tab.setFixedHeight(0)
            tab.setVisible(False)
            return
        tab.setVisible(True)
        res = kern.rechne(st.rows)
        for r, o in zip(st.rows, res.rows):
            if r.role == kern.PRODUKT and r is not st.rows[st.zeile]:
                continue
            ziel = r is st.rows[st.zeile]
            name = sprache.label(r) + (f" ({kern.loesung(r)})" if r.conc is not None else "") \
                + (t(", Gehalt {x} %", x=sprache.komma(f"{r.purity:g}")) if r.purity and r.purity < 100 else "")
            mmol = st.noetig if ziel else o.n
            masse = st.noetig * o.m if ziel and o.m else o.mass
            eq = t("erwartet {y} %", y=f"{st.ausbeute:.0f}") if ziel else (ansatz.eq_text(r, o.eq, sprache.deutsch()) if o.eq is not None else "")
            werte = [name + (t(" (Ziel)") if ziel else ""), "" if masse is None else ansatz.mass_text(masse, sprache.deutsch()),
                     "" if ziel or o.volume is None else ansatz.volume_text(o.volume, sprache.deutsch()),
                     "" if mmol is None else ansatz.sig(mmol, 3, sprache.deutsch()), eq]
            tab.insertRow(tab.rowCount())
            for c, wert in enumerate(werte):
                tab.setItem(tab.rowCount() - 1, c, QtWidgets.QTableWidgetItem(wert))
        tab.resizeColumnsToContents()
        tab.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        tab.resizeRowsToContents()
        tab.setFixedHeight(tab.horizontalHeader().height() + sum(tab.rowHeight(i) for i in range(tab.rowCount())) + 4)
