"""
Stundenplan für den aktuellen Schuljahresabschnitt, ohne A/B-Wochen.

Der SVWS-Server rechnet keinen Stundenplan; dieses Skript erzeugt einen einfachen, plausiblen
Plan aus der Unterrichtsverteilung des Servers (Klassenunterricht und Kurse):

- Zeitraster Montag bis Freitag, 45-Minuten-Stunden, Pausen und an Schulen mit Nachmittag
  eine Mittagspause
- Räume: Klassenräume, Fachräume, Sporthalle, Kursräume nach Bedarf
- Bänder: Kurse, die gleichzeitig liegen müssen, liegen in einer Stunde zusammen. In der
  Oberstufe ist das eine Schiene der Blockung; in der Sek I Religion, Wahlpflicht und die
  Grund- und Erweiterungskurse eines Fachs je Jahrgang.
- Greedy-Verteilung: keine Klasse, Lehrkraft oder kein Raum doppelt belegt, ein Fach höchstens
  einmal am Tag (Doppelstunden zählen einmal), wenig Freistunden für Klassen. Was nicht
  passt, bleibt unverplant und wird gezählt.
- Aufsichtsbereiche und Pausenaufsichten

Gibt es im Abschnitt schon einen Stundenplan, bleibt er unverändert.
"""

import collections
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 120
BASE_DIR = Path(__file__).parent

TAGE = (1, 2, 3, 4, 5)
BEGINN = 8 * 60
DAUER = 45
WECHSEL = 5
# Pause nach Stunde: (Minuten, Bezeichnung)
PAUSEN = {2: (20, '1. große Pause'), 4: (15, '2. große Pause'), 6: (45, 'Mittagspause')}
# Stunden je Tag: höchstens, und bis wohin der Unterricht möglichst liegen soll
STUNDEN_PRIMAR = (6, 5)
STUNDEN_SEK1 = (8, 6)
STUNDEN_SEK2 = (11, 8)
PRIMAR = {'G', 'PS'}
# Klassen dieser Jahrgänge zählen an jeder Schulform zur Primarstufe
JAHRGAENGE_PRIMAR = {'00', '01', '02', '03', '04'}
OBERSTUFE = {'EF', 'Q1', 'Q2'}

# Fächer, die in einem Fachraum unterrichtet werden (Statistikkürzel → Raumart)
FACHRAUM = {
    'BI': 'NW', 'CH': 'NW', 'PH': 'NW', 'NW': 'NW', 'SU': None,
    'KU': 'KU', 'MU': 'MU', 'IF': 'IF', 'TC': 'TC', 'AT': 'TC', 'AH': 'HW', 'HW': 'HW',
    'SP': 'SP',
}
RAUMART = {
    'NW': ('NW', 'Naturwissenschaften', 28),
    'KU': ('KU', 'Kunstraum', 28),
    'MU': ('MU', 'Musikraum', 30),
    'IF': ('IF', 'Informatikraum', 28),
    'TC': ('TC', 'Technikraum', 24),
    'HW': ('HW', 'Lehrküche', 18),
    'SP': ('TH', 'Sporthalle, Hallenteil', 30),
}
# Kursarten, die je Jahrgang ein Band bilden; Grund- und Erweiterungskurse je Fach
KURSARTEN_NIVEAU = {'E', 'G', 'E_H', 'G_H'}
# Fächer mit Doppelstunden
DOPPELSTUNDEN = {'SP', 'BI', 'CH', 'PH', 'NW', 'KU', 'MU', 'IF', 'TC', 'AT', 'AH', 'AW', 'HW'}
AUFSICHTSBEREICHE = [('HOF', 'Schulhof'), ('PH', 'Pausenhalle'), ('FEG', 'Flur Erdgeschoss'),
                     ('FOG', 'Flur Obergeschoss')]
AUFSICHT_MENSA = ('MEN', 'Mensa')
# Durchläufe mit verschiedenen Startwerten und Runden der lokalen Verbesserung
VERSUCHE = 30
RUNDEN = 12


def zeitraster(max_stunde: int) -> List[Tuple[int, int, int]]:
    """[(Stunde, Beginn, Ende)] in Minuten seit 0 Uhr."""
    result, zeit = [], BEGINN
    for stunde in range(1, max_stunde + 1):
        result.append((stunde, zeit, zeit + DAUER))
        zeit += DAUER + (PAUSEN[stunde][0] if stunde in PAUSEN and stunde < max_stunde else WECHSEL)
    return result


@dataclass
class Einheit:
    """Ein Unterricht: Klassenunterricht oder Kurs."""
    fach: int
    lehrer: List[int]
    stunden: int
    klassen: Set[int]
    kurs: Optional[int] = None
    schienen: List[int] = field(default_factory=list)
    name: str = ''


@dataclass
class Band:
    """Einheiten, die gleichzeitig liegen."""
    einheiten: List[Einheit]
    stufe: str
    doppel: bool
    key: str

    @property
    def stunden(self) -> int:
        return max(e.stunden for e in self.einheiten)

    @property
    def klassen(self) -> Set[int]:
        return set().union(*(e.klassen for e in self.einheiten))

    @property
    def lehrer(self) -> Set[int]:
        return {l for e in self.einheiten for l in e.lehrer}


def bilde_baender(uv: dict, kursarten: Dict[int, str], fachkuerzel: Dict[int, str],
                  stufe_je_klasse: Dict[int, str]) -> List[Band]:
    klasse_je_schueler = {s['id']: s.get('idKlasse') for s in uv['schueler']}

    def stufe(klassen):
        stufen = {stufe_je_klasse.get(k, 'SEK1') for k in klassen}
        return 'SEK2' if 'SEK2' in stufen else 'PRIMAR' if stufen == {'PRIMAR'} else 'SEK1'

    def doppel(fach):
        return fachkuerzel.get(fach) in DOPPELSTUNDEN

    baender: List[Band] = []
    for ku in uv['klassenunterricht']:
        if not ku.get('wochenstunden'):
            continue
        e = Einheit(ku['idFach'], ku.get('lehrer') or [], ku['wochenstunden'], {ku['idKlasse']},
                    name=ku.get('bezeichnung', ''))
        baender.append(Band([e], stufe(e.klassen), doppel(e.fach), f"K{ku['idKlasse']}/{ku['idFach']}"))

    gruppen: Dict[str, List[Einheit]] = collections.defaultdict(list)
    for k in uv['kurse']:
        if not k.get('wochenstunden'):
            continue
        klassen = {klasse_je_schueler.get(s) for s in k.get('schueler') or []} - {None}
        if not klassen:
            continue
        e = Einheit(k['idFach'], k.get('lehrer') or [], k['wochenstunden'], klassen, k['id'],
                    k.get('schienen') or [], k.get('bezeichnung', ''))
        if e.schienen:
            key = 'S' + ','.join(map(str, sorted(e.schienen)))
        else:
            art = kursarten.get(k['id']) or ''
            kategorie = f'N{k["idFach"]}' if art in KURSARTEN_NIVEAU else art or f'F{k["idFach"]}'
            key = f"J{','.join(map(str, sorted(k.get('jahrgaenge') or [])))}/{kategorie}"
        gruppen[key].append(e)

    for key, einheiten in sorted(gruppen.items()):
        # Einheiten mit gemeinsamer Lehrkraft können nicht gleichzeitig liegen: eigenes Teilband
        teilbaender: List[List[Einheit]] = []
        for e in sorted(einheiten, key=lambda e: -e.stunden):
            for tb in teilbaender:
                if not set(e.lehrer) & {l for x in tb for l in x.lehrer}:
                    tb.append(e)
                    break
            else:
                teilbaender.append([e])
        for n, tb in enumerate(teilbaender):
            klassen = set().union(*(e.klassen for e in tb))
            oberstufe = key.startswith('S')
            baender.append(Band(tb, stufe(klassen), oberstufe or any(doppel(e.fach) for e in tb), f'{key}/{n}'))
    return baender


class Planer:
    """Greedy-Verteilung mit anschließender lokaler Verbesserung."""

    def __init__(self, baender: List[Band], grenzen: Dict[str, Tuple[int, int]], max_stunde: int,
                 rand: random.Random):
        self.baender = baender
        self.grenzen = grenzen
        self.max_stunde = max_stunde
        self.rand = rand
        self.k_slot: Set[Tuple[int, int, int]] = set()
        self.l_slot: Set[Tuple[int, int, int]] = set()
        self.k_tag: Dict[Tuple[int, int], Set[int]] = collections.defaultdict(set)
        # Band → Blöcke (Tag, Stunden)
        self.bloecke: Dict[int, List[Tuple[int, Tuple[int, ...]]]] = collections.defaultdict(list)
        # (Band, Länge) der Blöcke, die nicht passten
        self.offen: List[Tuple[int, int]] = []
        stunden = collections.Counter()
        for band in baender:
            for klasse in band.klassen:
                stunden[klasse] += band.stunden
        # Unterrichtsstunden je Klasse und Tag, die gleichmäßig verteilt herauskämen
        self.tagesziel = {k: -(-n // len(TAGE)) for k, n in stunden.items()}

    @property
    def lage(self) -> Dict[int, List[Tuple[int, int]]]:
        return {nr: sorted((t, s) for t, st in bl for s in st) for nr, bl in self.bloecke.items()}

    def frei(self, band: Band, tag: int, stunde: int) -> bool:
        if stunde > self.grenzen[band.stufe][0]:
            return False
        return (all((k, tag, stunde) not in self.k_slot for k in band.klassen)
                and all((l, tag, stunde) not in self.l_slot for l in band.lehrer))

    def kosten(self, nr: int, tag: int, stunden: Tuple[int, ...]) -> float:
        band = self.baender[nr]
        weich = self.grenzen[band.stufe][1]
        k = sum(s + (30 * (s - weich) if s > weich else 0) for s in stunden)
        # Ein Fach möglichst nur einmal am Tag
        k += 60 * sum(1 for t, _ in self.bloecke[nr] if t == tag)
        # Klassen der Sek I und Primarstufe: gleichmäßige Tage ohne Freistunden, früh beginnen
        if band.stufe != 'SEK2':
            for klasse in band.klassen:
                belegt = self.k_tag[(klasse, tag)] | set(stunden)
                k += 25 * (max(belegt) - min(belegt) + 1 - len(belegt))
                k += 6 * (min(belegt) - 1)
                k += 20 * max(0, len(belegt) - self.tagesziel.get(klasse, weich))
        return k

    def setze(self, nr: int, tag: int, stunden: Tuple[int, ...]) -> None:
        band = self.baender[nr]
        for s in stunden:
            for klasse in band.klassen:
                self.k_slot.add((klasse, tag, s))
                self.k_tag[(klasse, tag)].add(s)
            for lehrer in band.lehrer:
                self.l_slot.add((lehrer, tag, s))
        self.bloecke[nr].append((tag, stunden))

    def entferne(self, nr: int, tag: int, stunden: Tuple[int, ...]) -> None:
        band = self.baender[nr]
        for s in stunden:
            for klasse in band.klassen:
                self.k_slot.discard((klasse, tag, s))
                self.k_tag[(klasse, tag)].discard(s)
            for lehrer in band.lehrer:
                self.l_slot.discard((lehrer, tag, s))
        self.bloecke[nr].remove((tag, stunden))

    def bester_platz(self, nr: int, laenge: int) -> Optional[Tuple[float, int, Tuple[int, ...]]]:
        band = self.baender[nr]
        beste = None
        for tag in TAGE:
            for start in range(1, self.max_stunde - laenge + 2):
                stunden = tuple(range(start, start + laenge))
                if laenge == 2 and start in PAUSEN:
                    continue
                if all(self.frei(band, tag, s) for s in stunden):
                    k = self.kosten(nr, tag, stunden) + self.rand.random()
                    if beste is None or k < beste[0]:
                        beste = (k, tag, stunden)
        return beste

    def platziere(self, nr: int, laenge: int) -> bool:
        platz = self.bester_platz(nr, laenge)
        if platz:
            self.setze(nr, platz[1], platz[2])
            return True
        if laenge == 2:
            # Keine Doppelstunde frei: zwei Einzelstunden
            for _ in range(2):
                if not self.platziere(nr, 1):
                    self.offen.append((nr, 1))
            return True
        return False

    def plane(self, oberstufe_zuletzt: bool) -> None:
        def prioritaet(i):
            band = self.baender[i]
            return ((band.stufe == 'SEK2') if oberstufe_zuletzt else 0,
                    -(len(band.klassen) * 2 + len(band.lehrer)), -band.stunden, band.key)

        for nr in sorted(range(len(self.baender)), key=prioritaet):
            band = self.baender[nr]
            laengen = [2] * (band.stunden // 2) + [1] * (band.stunden % 2) if band.doppel else [1] * band.stunden
            for laenge in laengen:
                if not self.platziere(nr, laenge):
                    self.offen.append((nr, laenge))

    def verbessere(self, runden: int) -> None:
        """Verschiebt Blöcke, solange es billiger wird, und setzt danach offene Blöcke neu an."""
        for _ in range(runden):
            geaendert = False
            reihenfolge = list(self.bloecke)
            self.rand.shuffle(reihenfolge)
            for nr in reihenfolge:
                for tag, stunden in list(self.bloecke[nr]):
                    self.entferne(nr, tag, stunden)
                    alt = self.kosten(nr, tag, stunden)
                    neu = self.bester_platz(nr, len(stunden))
                    if neu and neu[0] < alt - 1:
                        self.setze(nr, neu[1], neu[2])
                        geaendert = True
                    else:
                        self.setze(nr, tag, stunden)
            offen, self.offen = self.offen, []
            for nr, laenge in offen:
                if not self.platziere(nr, laenge):
                    self.offen.append((nr, laenge))
            if not geaendert:
                break

    def bewertung(self) -> float:
        """Kleiner ist besser: offene Stunden, Freistunden und späte Stunden der Sek I."""
        wert = 100 * sum(l for _, l in self.offen)
        for (klasse, _), belegt in self.k_tag.items():
            if belegt:
                wert += 5 * (max(belegt) - min(belegt) + 1 - len(belegt))
        for nr, bl in self.bloecke.items():
            weich = self.grenzen[self.baender[nr].stufe][1]
            wert += sum(2 for _, st in bl for s in st if s > weich)
        return wert


def bester_plan(baender: List[Band], grenzen: Dict[str, Tuple[int, int]], max_stunde: int, seed: str,
                versuche: int = VERSUCHE) -> Planer:
    beste = None
    for n in range(versuche):
        planer = Planer(baender, grenzen, max_stunde, random.Random(f'{seed}/{n}'))
        planer.plane(oberstufe_zuletzt=n % 2 == 0)
        planer.verbessere(RUNDEN)
        if beste is None or planer.bewertung() < beste.bewertung():
            beste = planer
    return beste


class Raeume:
    """Vergibt Räume je Stunde; Kursräume entstehen nach Bedarf."""

    def __init__(self, klassen: List[dict], anzahl_klassen: int):
        self.raeume: Dict[str, Tuple[str, int]] = {}
        self.klassenraum: Dict[int, str] = {}
        for n, k in enumerate(klassen):
            kuerzel = f'A{1 + n // 12}{n % 12 + 1:02d}'
            self.raeume[kuerzel] = (f"Klassenraum {k['kuerzel']}", 30)
            self.klassenraum[k['id']] = kuerzel
        self.fachraeume: Dict[str, List[str]] = {}
        for art, (prefix, name, groesse) in RAUMART.items():
            anzahl = 3 if art == 'SP' else max(1, round(anzahl_klassen / (6 if art == 'NW' else 12)))
            liste = [f'{prefix}{chr(97 + i)}' if art == 'SP' else f'{prefix}{i + 1}' for i in range(anzahl)]
            for kuerzel in liste:
                self.raeume[kuerzel] = (name if art != 'SP' else f'{name} {kuerzel[-1].upper()}', groesse)
            self.fachraeume[art] = liste
        self.kursraeume: List[str] = []
        self.belegt: Dict[Tuple[int, int], Set[str]] = collections.defaultdict(set)

    def vergib(self, einheit: Einheit, art: Optional[str], tag: int, stunde: int,
               klassen_im_unterricht: Set[int]) -> Optional[str]:
        belegt = self.belegt[(tag, stunde)]

        def nimm(kuerzel):
            belegt.add(kuerzel)
            return kuerzel

        if art:
            frei = [r for r in self.fachraeume[art] if r not in belegt]
            if frei:
                return nimm(frei[0])
            if art == 'SP':
                return None
        if einheit.kurs is None and len(einheit.klassen) == 1:
            eigen = self.klassenraum.get(next(iter(einheit.klassen)))
            if eigen and eigen not in belegt:
                return nimm(eigen)
        # Klassenräume von Klassen, die gerade nicht in ihrem Raum sind, dann Kursräume
        frei = [r for k, r in self.klassenraum.items() if r not in belegt and k not in klassen_im_unterricht]
        frei += [r for r in self.kursraeume if r not in belegt]
        if not frei:
            kuerzel = f'B{1 + len(self.kursraeume) // 12}{len(self.kursraeume) % 12 + 1:02d}'
            self.kursraeume.append(kuerzel)
            self.raeume[kuerzel] = ('Kursraum', 26)
            frei = [kuerzel]
        return nimm(frei[0])


def populate_stundenplan(config) -> Tuple[int, int]:
    """Returns: (verplante Unterrichtsstunden, Fehler)"""
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    def call(methode, pfad, **kwargs):
        resp = session.request(methode, f'{base_url}/{pfad}', timeout=TIMEOUT, **kwargs)
        if resp.status_code >= 300:
            raise RuntimeError(f'{methode} {pfad}: HTTP {resp.status_code} {resp.text[:200]}')
        return resp.json() if resp.text else None

    try:
        schule = call('GET', 'schule/stammdaten')
        schulform = (schule.get('schulform') or '').upper()
        abschnitt = next(a for a in schule['abschnitte'] if a['id'] == schule['idSchuljahresabschnitt'])
        if call('GET', f"stundenplan/liste/{abschnitt['id']}"):
            print('↷ Für den aktuellen Abschnitt gibt es schon einen Stundenplan')
            return 0, 0
        jahr = abschnitt['schuljahr']
        ab, bis = ((f'{jahr}-08-01', f'{jahr + 1}-01-31') if abschnitt['abschnitt'] == 1
                   else (f'{jahr + 1}-02-01', f'{jahr + 1}-07-31'))
        plan = call('POST', 'stundenplan/create', json={
            'idSchuljahresabschnitt': abschnitt['id'], 'wochenTypModell': 0,
            'bezeichnungStundenplan': f"Stundenplan {jahr}/{(jahr + 1) % 100:02d} {abschnitt['abschnitt']}. Halbjahr",
            'gueltigAb': ab, 'gueltigBis': bis})
        id_plan = plan['id']
        uv = call('GET', f'stundenplan/{id_plan}/unterrichtsverteilung')
        kursarten = {k['id']: k.get('kursartAllg') for k in call('GET', f"kurse/abschnitt/{abschnitt['id']}")}
    except (requests.exceptions.RequestException, RuntimeError, StopIteration) as exc:
        print(f'❌ {exc}')
        return 0, 1

    fachkuerzel = {f['id']: f.get('kuerzelStatistik') or f.get('kuerzel') for f in uv['faecher']}
    jahrgaenge = {j['id']: j['kuerzel'] for j in plan['jahrgaenge']}
    stufe_je_klasse = {}
    for k in uv['klassen']:
        jg = {jahrgaenge.get(j) for j in k.get('jahrgaenge') or []}
        stufe_je_klasse[k['id']] = ('SEK2' if jg & OBERSTUFE else 'PRIMAR' if schulform in PRIMAR or (jg and jg <= JAHRGAENGE_PRIMAR)
                                else 'SEK1')
    grenzen = {'PRIMAR': STUNDEN_PRIMAR, 'SEK1': STUNDEN_SEK1, 'SEK2': STUNDEN_SEK2}
    max_stunde = max(grenzen[s][0] for s in set(stufe_je_klasse.values()) or {'SEK1'})

    baender = bilde_baender(uv, kursarten, fachkuerzel, stufe_je_klasse)
    planer = bester_plan(baender, grenzen, max_stunde, f"stundenplan/{schule.get('schulNr')}/{abschnitt['id']}")

    # Räume je Stunde vergeben
    klassen_sek = [k for k in uv['klassen'] if stufe_je_klasse[k['id']] != 'SEK2']
    raeume = Raeume(klassen_sek, len(uv['klassen']))
    klassen_je_slot: Dict[Tuple[int, int], Set[int]] = collections.defaultdict(set)
    for (klasse, tag, stunde) in planer.k_slot:
        klassen_je_slot[(tag, stunde)].add(klasse)
    lage = planer.lage
    unterrichte = []  # (Tag, Stunde, Einheit, Raum)
    for nr, band in enumerate(baender):
        for tag, stunde in lage.get(nr, []):
            for e in band.einheiten:
                # Kurse mit weniger Stunden als das Band nutzen nur die ersten Stunden
                if sum(1 for t, s in lage[nr] if (t, s) < (tag, stunde)) >= e.stunden:
                    continue
                art = FACHRAUM.get(fachkuerzel.get(e.fach))
                raum = raeume.vergib(e, art, tag, stunde, klassen_je_slot[(tag, stunde)])
                unterrichte.append((tag, stunde, e, raum))

    fehler = 0
    try:
        zr = call('POST', f'stundenplan/{id_plan}/zeitraster/create/multiple', json=[
            {'wochentag': t, 'unterrichtstunde': s, 'stundenbeginn': b, 'stundenende': e}
            for t in TAGE for s, b, e in zeitraster(max_stunde)])
        id_zr = {(z['wochentag'], z['unterrichtstunde']): z['id'] for z in zr}
        rm = call('POST', f'stundenplan/{id_plan}/raeume/create/multiple', json=[
            {'kuerzel': k, 'beschreibung': b, 'groesse': g} for k, (b, g) in raeume.raeume.items()])
        id_raum = {r['kuerzel']: r['id'] for r in rm}

        payload = [{
            'idZeitraster': id_zr[(tag, stunde)], 'wochentyp': 0, 'idKurs': e.kurs, 'idFach': e.fach,
            'lehrer': e.lehrer, 'klassen': [] if e.kurs else sorted(e.klassen),
            'raeume': [id_raum[raum]] if raum else [], 'schienen': e.schienen,
        } for tag, stunde, e, raum in unterrichte]
        for i in range(0, len(payload), 500):
            call('POST', 'stundenplan/unterricht/create/multiple', json=payload[i:i + 500])

        # Pausen und Aufsichten
        nachmittag = max_stunde > 6
        pausen = [(s, n, d) for s, (d, n) in PAUSEN.items() if s < max_stunde and (s != 6 or nachmittag)]
        raster = {s: (b, e) for s, b, e in zeitraster(max_stunde)}
        pz = call('POST', f'stundenplan/{id_plan}/pausenzeiten/create/multiple', json=[
            {'wochentag': t, 'beginn': raster[s][1], 'ende': raster[s][1] + d, 'bezeichnung': n, 'klassen': []}
            for t in TAGE for s, n, d in pausen])
        bereiche = AUFSICHTSBEREICHE + ([AUFSICHT_MENSA] if nachmittag else [])
        ab_ = call('POST', f'stundenplan/{id_plan}/aufsichtsbereiche/create/multiple', json=[
            {'kuerzel': k, 'beschreibung': b} for k, b in bereiche])
        id_bereich = {a['kuerzel']: a['id'] for a in ab_}
        nach_stunde = {(z['wochentag'], z['beginn']): s for z in pz
                       for s, (b, e) in raster.items() if e == z['beginn']}
        aufsichten = []
        anzahl = collections.Counter()
        for z in pz:
            tag, stunde = z['wochentag'], nach_stunde.get((z['wochentag'], z['beginn']))
            # Lehrkräfte, die vor oder nach der Pause unterrichten und nicht schon Aufsicht haben
            vor_ort = {l for (l, t, s) in planer.l_slot if t == tag and s in (stunde, stunde + 1)}
            mittag = z['bezeichnung'] == 'Mittagspause'
            for kuerzel in (('HOF', 'MEN') if mittag else [k for k, _ in AUFSICHTSBEREICHE]):
                kandidaten = sorted(vor_ort - {a['idLehrer'] for a in aufsichten if a['idPausenzeit'] == z['id']},
                                    key=lambda l: (anzahl[l], l))
                if not kandidaten:
                    continue
                anzahl[kandidaten[0]] += 1
                aufsichten.append({'idPausenzeit': z['id'], 'idLehrer': kandidaten[0],
                                   'bereiche': [{'idAufsichtsbereich': id_bereich[kuerzel], 'wochentyp': 0}]})
        if aufsichten:
            call('POST', f'stundenplan/{id_plan}/pausenaufsicht/create/multiple', json=aufsichten)
        call('PATCH', f'stundenplan/{id_plan}', json={'aktiv': True})
    except (requests.exceptions.RequestException, RuntimeError) as exc:
        print(f'❌ {exc}')
        fehler += 1

    soll = sum(e.stunden for b in baender for e in b.einheiten)
    verplant = len(unterrichte)
    offen = collections.Counter()
    for nr, n in planer.offen:
        for e in baender[nr].einheiten:
            offen[e.name or baender[nr].key] += n
    print(f'✓ Stundenplan {plan["bezeichnungStundenplan"]}: {verplant} von {soll} Unterrichtsstunden, '
          f'{len(raeume.raeume)} Räume, {len(baender)} Bänder')
    print(f'  Pausenaufsichten: {len(aufsichten) if not fehler else 0}')
    if offen:
        print(f'  ⚠️  Nicht verplant ({sum(offen.values())} Stunden): '
              + ', '.join(f'{n} {k}' for k, n in offen.most_common(8)))
    ohne_raum = sum(1 for *_, r in unterrichte if r is None)
    if ohne_raum:
        print(f'  ⚠️  {ohne_raum} Sportstunden ohne freien Hallenteil')
    return verplant, fehler


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_stundenplan(json.load(fh))
