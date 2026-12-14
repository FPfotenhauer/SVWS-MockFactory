"""
Kursunterricht der Jahrgänge 1 bis 10: Religion bzw. Praktische Philosophie, die zweite
Fremdsprache, der Wahlpflichtbereich und die Grund- und Erweiterungskurse als Kurse je Jahrgang, für jedes Halbjahr der Historie.

- Religion richtet sich nach der Konfession: evangelisch, katholisch, sonst ab Klasse 5
  Praktische Philosophie (an Grundschulen dann kein Unterricht). Diese Leistungsdaten
  werden neu angelegt.
- Die zweite Fremdsprache ist schon als Klassenunterricht vorhanden; die Leistungsdaten
  werden auf den Kurs umgehängt, Noten bleiben.
- Jeder Schüler wählt ein Wahlpflichtfach und behält es; diese Leistungsdaten werden neu
  angelegt. An Gesamtschulen zählt die zweite Fremdsprache als Wahlpflichtfach.
- Grund- und Erweiterungskurse (GE, SK, H) entstehen aus dem Klassenunterricht: Die
  Leistungsdaten werden auf den Kurs umgehängt. Das Niveau richtet sich nach den Noten des
  Schülers im Fach und bleibt über die Jahre gleich.

Die Oberstufe bekommt ihre Kurse durch die Blockung (blockung.py).
"""

import collections
import json
import random
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from fachwahlen import _religion
from klassendaten import schulprofil
from oberstufe import ZWEITE_SPRACHEN
from populate_schueler_leistungsdaten import _ensure_faecher, _random_note

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 60
BASE_DIR = Path(__file__).parent

# ASD-Kürzel → Bezeichnung
RELIGIONSFAECHER = {
    'ER': 'Evangelische Religionslehre',
    'KR': 'Katholische Religionslehre',
    'PP': 'Praktische Philosophie',
}
JAHRGAENGE_PRIMAR = ('01', '02', '03', '04')
JAHRGAENGE = JAHRGAENGE_PRIMAR + ('05', '06', '07', '08', '09', '10')
RELIGION_STUNDEN = 2
KURSGROESSE = 30

# Kursarten der Statistik
KURSART_RELIGION = 'PUT'
KURSART_ZWEITE_SPRACHE = {'GY': 'WPIGY', 'R': 'WP1FS', 'H': 'WP1FS', 'S': 'WP1FS', 'SR': 'WP1FS', 'KS': 'WP1FS', 'V': 'WPF'}
KURSART_ZWEITE_SPRACHE_SONST = 'WPI'
# Am Berufskolleg läuft der Unterricht im Klassenverband (PUK), Waldorfschulen melden nur die
# Fremdsprachen; Kurse gibt es hier nicht
OHNE_KURSUNTERRICHT = ('BK', 'SB', 'WB', 'FW', 'WF')


def zulaessige_kursarten(schulform: str) -> Set[str]:
    """Die Kursarten, die der Katalog ZulaessigeKursart für die Schulform erlaubt."""
    with open(BASE_DIR / 'katalogdaten' / 'allinone.json', encoding='utf-8') as f:
        daten = json.load(f)['ZulaessigeKursart']['daten']
    return {h['kuerzel'] for e in daten for h in e['historie']
            if any(z.get('schulform') == schulform for z in h.get('zulaessig') or [])}

# Wahlpflichtbereich je Schulform: (ASD-Kürzel, Bezeichnung, Kursart, Gewicht der Wahl)
_ARBEITSLEHRE = [('AT', 'Arbeitslehre Technik', 4), ('AH', 'Arbeitslehre Hauswirtschaft', 3),
                 ('AW', 'Arbeitslehre Wirtschaft', 3)]
WAHLPFLICHT = {
    'GY': [('IF', 'Informatik', 'WPII', 4), ('SW', 'Sozialwissenschaften', 'WPII', 4), ('KU', 'Kunst', 'WPII', 2)],
    'GE': [(k, t, 'WPI', g) for k, t, g in _ARBEITSLEHRE],
    'SK': [(k, t, 'WPI', g) for k, t, g in _ARBEITSLEHRE],
    'H': [(k, t, 'WPU', g) for k, t, g in _ARBEITSLEHRE],
    'R': [('TC', 'Technik', 'WP1NT', 3), ('IF', 'Informatik', 'WP1NT', 3), ('SW', 'Sozialwissenschaften', 'WP1SW', 4)],
}
WAHLPFLICHT['SG'] = WAHLPFLICHT['GY']
# Schulformen mit dem Wahlpflichtbereich des Gymnasiums (WPI zweite Fremdsprache, WPII ab Klasse 9)
WIE_GYMNASIUM = ('GY', 'SG')
WAHLPFLICHT_STUNDEN = 3


def wahlpflicht_jahrgaenge(schulform: str, gliederung: Optional[str]) -> Tuple[str, ...]:
    """Jahrgänge mit Wahlpflichtfach: am Gymnasium die letzten beiden der Sek I, sonst 7 bis 10."""
    if schulform not in WAHLPFLICHT:
        return ()
    if schulform in WIE_GYMNASIUM:
        return ('08', '09') if gliederung == 'GY8' else ('09', '10')
    return ('07', '08', '09', '10')


def wahlpflichtfach(schueler_id: int, schulform: str) -> Tuple[str, str]:
    """(Fachkürzel, Kursart), je Schüler immer gleich."""
    faecher = WAHLPFLICHT[schulform]
    k, _, kursart, _ = random.Random(f'wahlpflicht/{schueler_id}').choices(
        faecher, weights=[f[3] for f in faecher])[0]
    return k, kursart


def hat_wahlpflicht(schulform: str, leistungen: List[dict], ids_sprache: Set[int]) -> bool:
    """
    Am Gymnasium zählt nur der Wahlpflichtbereich II, die zweite Fremdsprache ist dort
    Wahlpflichtbereich I. Sonst ersetzt die Sprache das Wahlpflichtfach.
    """
    if schulform in WIE_GYMNASIUM:
        return any(l.get('kursart') == 'WPII' for l in leistungen)
    return any(str(l.get('kursart') or '').startswith('WP') or l['fachID'] in ids_sprache for l in leistungen)

# Fachleistungsdifferenzierung: Fach → erster Jahrgang mit Grund- und Erweiterungskursen
DIFFERENZIERUNG = {
    'GE': {'M': '07', 'E': '07', 'D': '08', 'CH': '09'},
    'SK': {'M': '07', 'E': '07', 'D': '08', 'CH': '09'},
    'H': {'M': '07', 'E': '07'},
}
# (Erweiterungskurs, Grundkurs)
KURSARTEN_NIVEAU = {'H': ('E_H', 'G_H')}
KURSARTEN_NIVEAU_SONST = ('E', 'G')
# Bis zu diesem Notenschnitt im Fach kommt ein Schüler in den Erweiterungskurs
SCHNITT_ERWEITERUNG = 3.0


def notenwert(note: Optional[str]) -> Optional[float]:
    """'2+' → 1.7, '3' → 3.0, '3-' → 3.3; None ohne Ziffernnote."""
    if not note or not note[0].isdigit():
        return None
    return int(note[0]) + {'+': -0.3, '-': 0.3}.get(note[1:], 0.0)


def erweiterungskurs(noten: List[Optional[str]]) -> bool:
    werte = [w for w in map(notenwert, noten) if w is not None]
    return bool(werte) and sum(werte) / len(werte) <= SCHNITT_ERWEITERUNG


def religionsfaecher(schulform: str) -> Dict[str, str]:
    """Religionsfächer einer Schulform; Praktische Philosophie gibt es erst ab Klasse 5."""
    if schulform in ('G', 'PS'):
        return {k: v for k, v in RELIGIONSFAECHER.items() if k != 'PP'}
    return RELIGIONSFAECHER


def religionsfach(konfession: Optional[str], jahrgang: str) -> Optional[str]:
    """Konfession 'ER', 'KR' oder None → Fachkürzel oder None."""
    if konfession:
        return konfession
    return None if jahrgang in JAHRGAENGE_PRIMAR else 'PP'


class Kurse:
    def __init__(self, config):
        db = config['database']
        self.base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
        self.session = requests.Session()
        self.session.auth = HTTPBasicAuth(db['username'], db['password'])
        self.session.verify = False
        self.lehrer_faecher: Dict[int, Set[int]] = {}
        self.lehrer_im_abschnitt: Dict[int, List[int]] = {}
        self.stunden: Dict[int, collections.Counter] = collections.defaultdict(collections.Counter)
        # Lehrkraft je (Schuljahr, Jahrgang, Fach, Gruppe), damit sie im Schuljahr gleich bleibt
        self.lehrer_je_kurs: Dict[tuple, int] = {}
        self.vorhanden: Dict[int, Dict[str, int]] = {}
        self.fachfremd = 0
        self.angelegt = 0

    def call(self, methode: str, pfad: str, **kwargs):
        resp = self.session.request(methode, f'{self.base_url}/{pfad}', timeout=TIMEOUT, **kwargs)
        if resp.status_code >= 300:
            raise RuntimeError(f'{methode} {pfad}: HTTP {resp.status_code} {resp.text[:200]}')
        return resp.json() if resp.text else None

    def lade_lehrer(self) -> None:
        for lehrer in self.call('GET', 'lehrer'):
            ufaecher = self.call('GET', f"lehrer/{lehrer['id']}/personaldaten/unterrichtsfach")
            self.lehrer_faecher[lehrer['id']] = {u['idFach'] for u in ufaecher}

    def lehrkraft(self, abschnitt_id: int, fach_id: int, bisher: collections.Counter,
                  rand: random.Random, meiden: Set[int] = frozenset()) -> Optional[int]:
        """
        Eine Lehrkraft mit dem Fach: wer die Schüler des Kurses schon unterrichtet hat,
        sonst wer in Kursen die wenigsten Stunden hat.
        """
        if abschnitt_id not in self.lehrer_im_abschnitt:
            self.lehrer_im_abschnitt[abschnitt_id] = [
                l['id'] for l in self.call('GET', f'lehrer/abschnitt/{abschnitt_id}')
                if l['id'] in self.lehrer_faecher]
        lehrer = self.lehrer_im_abschnitt[abschnitt_id]
        if not lehrer:
            return None
        kandidaten = [l for l in lehrer if fach_id in self.lehrer_faecher[l]]
        if not kandidaten:
            kandidaten = lehrer
            self.fachfremd += 1
        stunden = self.stunden[abschnitt_id]
        # Parallele Kurse (Grund- und Erweiterungskurs) bekommen möglichst verschiedene Lehrkräfte
        kandidaten = [l for l in kandidaten if l not in meiden] or kandidaten
        return min(kandidaten, key=lambda l: (-bisher[l], stunden[l], rand.random()))

    def kurs(self, abschnitt: Tuple[int, int, int], jahrgang: Tuple[str, int], fach: Tuple[str, int],
             gruppe: str, kursart: str, stunden: int, bisher: collections.Counter) -> Tuple[int, Optional[int]]:
        """Legt den Kurs an, falls es ihn noch nicht gibt. Returns: (Kurs-ID, Lehrer-ID)"""
        abschnitt_id, schuljahr, _ = abschnitt
        kuerzel = f'{fach[0]}-{jahrgang[0]}{gruppe}'
        if abschnitt_id not in self.vorhanden:
            self.vorhanden[abschnitt_id] = {
                k['kuerzel']: k for k in self.call('GET', f'kurse/abschnitt/{abschnitt_id}')}
        alt = self.vorhanden[abschnitt_id].get(kuerzel)
        if alt:
            return alt['id'], alt.get('lehrer')

        schluessel = (schuljahr, jahrgang[0], fach[0], gruppe)
        lehrer = self.lehrer_je_kurs.get(schluessel)
        if lehrer is None:
            parallel = {l for s, l in self.lehrer_je_kurs.items() if s[:3] == schluessel[:3]}
            lehrer = self.lehrkraft(abschnitt_id, fach[1], bisher, random.Random(f'kurs/{schluessel}'), parallel)
            self.lehrer_je_kurs[schluessel] = lehrer
        if lehrer is not None:
            self.stunden[abschnitt_id][lehrer] += stunden
        kurs = self.call('POST', 'kurse/create', json={
            'idSchuljahresabschnitt': abschnitt_id,
            'kuerzel': kuerzel,
            'idJahrgaenge': [jahrgang[1]],
            'idFach': fach[1],
            'idLehrer': lehrer,
            'kursartAllg': kursart,
            'wochenstunden': stunden,
            'istSichtbar': True,
        })
        self.vorhanden[abschnitt_id][kuerzel] = {'id': kurs['id'], 'lehrer': lehrer}
        self.angelegt += 1
        return kurs['id'], lehrer


def populate_kursunterricht(config) -> Tuple[int, int]:
    """Returns: (Leistungsdaten in Kursen neu oder umgehängt, Fehler)"""
    kurse = Kurse(config)
    geaendert = 0
    fehler: List[str] = []
    try:
        schule = kurse.call('GET', 'schule/stammdaten')
        schulform = (schule.get('schulform') or 'GY').upper()
        if schulform in OHNE_KURSUNTERRICHT:
            print(f'ℹ️  Schulform {schulform}: Unterricht im Klassenverband, kein Kursunterricht')
            return 0, 0
        zulaessig = zulaessige_kursarten(schulform)
        uebersprungen: collections.Counter = collections.Counter()
        abschnitte ={a['id']: (a['id'], a['schuljahr'], a['abschnitt']) for a in schule['abschnitte']}
        kursart_sprache = KURSART_ZWEITE_SPRACHE.get(schulform, KURSART_ZWEITE_SPRACHE_SONST)

        relfaecher = religionsfaecher(schulform)
        ids_religion = _ensure_faecher(kurse.base_url, kurse.session, {
            k: {'text': v, 'statistik': k} for k, v in relfaecher.items()})
        ids_sprache = {f['kuerzel']: f['id'] for f in kurse.call('GET', 'faecher')
                       if f['kuerzel'] in ZWEITE_SPRACHEN}
        wp_jahrgaenge = wahlpflicht_jahrgaenge(schulform, schulprofil(schule).gliederung)
        ids_wahlpflicht = _ensure_faecher(kurse.base_url, kurse.session, {
            f[0]: {'text': f[1], 'statistik': f[0]} for f in WAHLPFLICHT.get(schulform, [])})
        differenzierung = DIFFERENZIERUNG.get(schulform, {})
        kursart_e, kursart_g = KURSARTEN_NIVEAU.get(schulform, KURSARTEN_NIVEAU_SONST)
        ids_niveau = {f['kuerzel']: f['id'] for f in kurse.call('GET', 'faecher')
                      if f['kuerzel'] in differenzierung}
        fach_niveau = {i: k for k, i in ids_niveau.items()}
        fach_kuerzel = {i: k for k, i in {**ids_sprache, **ids_religion}.items()}
        kursarten = {k: KURSART_RELIGION for k in ids_religion}
        kursarten.update({k: kursart_sprache for k in ids_sprache})
        kurse.lade_lehrer()

        konfessionen = {r['id']: _religion(f"{r.get('bezeichnung')} {r.get('bezeichnungZeugnis')}")
                        for r in kurse.call('GET', 'schule/religionen')}
        schueler_ids = {s['id'] for a in abschnitte
                        for s in kurse.call('GET', f'schueler/abschnitt/{a}')}
        print(f'Lese die Lernabschnitte von {len(schueler_ids)} Schülern...')

        # (Abschnitt, Jahrgang, Fach, Niveau) → Teilnehmer
        neu: Dict[tuple, List[dict]] = collections.defaultdict(list)
        jahrgang_ids: Dict[str, int] = {}
        for schueler_id in sorted(schueler_ids):
            lernabschnitte = [a for a in kurse.call('GET', f'schueler/{schueler_id}/lernabschnitte')
                              if a.get('jahrgang') in JAHRGAENGE and a['schuljahresabschnitt'] in abschnitte]
            if not lernabschnitte:
                continue
            konfession = konfessionen.get(kurse.call('GET', f'schueler/{schueler_id}/stammdaten').get('religionID'))
            # Noten je differenziertem Fach über alle Jahre, für das Niveau
            noten: Dict[str, List[str]] = collections.defaultdict(list)
            je_abschnitt = {}
            for a in lernabschnitte:
                je_abschnitt[a['id']] = kurse.call(
                    'GET', f"schueler/lernabschnittsdaten/{a['id']}").get('leistungsdaten') or []
                for l in je_abschnitt[a['id']]:
                    fach = fach_niveau.get(l['fachID'])
                    if fach and a['jahrgang'] >= differenzierung[fach]:
                        noten[fach].append(l.get('note'))

            for a in lernabschnitte:
                jahrgang = a['jahrgang']
                jahrgang_ids[jahrgang] = a['jahrgangID']
                abschnitt_id = a['schuljahresabschnitt']
                leistungen = je_abschnitt[a['id']]
                # Das Jahr vor einer Wiederholung ist schwächer
                schwach = any(b['jahrgang'] == jahrgang and b['schuljahr'] > a['schuljahr'] for b in lernabschnitte)
                eintrag = {'lernabschnitt': a['id'], 'schwach': schwach}

                fach = religionsfach(konfession, jahrgang)
                hat_religion = any(fach_kuerzel.get(l['fachID']) in RELIGIONSFAECHER for l in leistungen)
                if fach in ids_religion and not hat_religion:
                    neu[(abschnitt_id, jahrgang, fach, '')].append(eintrag)

                if jahrgang in wp_jahrgaenge and not hat_wahlpflicht(schulform, leistungen, set(ids_sprache.values())):
                    wp, kursart = wahlpflichtfach(schueler_id, schulform)
                    if wp in ids_wahlpflicht:
                        kursarten[wp] = kursart
                        neu[(abschnitt_id, jahrgang, wp, '')].append(eintrag)

                for leistung in leistungen:
                    sprache = fach_kuerzel.get(leistung['fachID'])
                    if sprache in ids_sprache and not leistung.get('kursID'):
                        neu[(abschnitt_id, jahrgang, sprache, '')].append({**eintrag, 'leistung': leistung})
                    fach = fach_niveau.get(leistung['fachID'])
                    if fach and jahrgang >= differenzierung[fach] and not leistung.get('kursID'):
                        niveau = 'E' if erweiterungskurs(noten[fach]) else 'G'
                        kursarten[(fach, niveau)] = kursart_e if niveau == 'E' else kursart_g
                        neu[(abschnitt_id, jahrgang, fach, niveau)].append({**eintrag, 'leistung': leistung})

        ids_fach = {**ids_niveau, **ids_wahlpflicht, **ids_sprache, **ids_religion}
        # Je Schuljahr in zeitlicher Folge, damit die Lehrkraft aus dem ersten Halbjahr bleibt
        for (abschnitt_id, jahrgang, fach, niveau), teilnehmer in sorted(
                neu.items(), key=lambda x: (abschnitte[x[0][0]][1:], x[0][1:])):
            # Religion und Wahlpflicht werden neu angelegt, Sprachen nur umgehängt
            anlegen = 'leistung' not in teilnehmer[0]
            if kursarten[(fach, niveau) if niveau else fach] not in zulaessig:
                uebersprungen[kursarten[(fach, niveau) if niveau else fach]] += 1
                continue
            anzahl =-(-len(teilnehmer) // KURSGROESSE)
            for n in range(anzahl):
                gruppe = teilnehmer[n::anzahl]
                if not anlegen:
                    stunden = gruppe[0]['leistung']['wochenstunden']
                else:
                    stunden = RELIGION_STUNDEN if fach in RELIGIONSFAECHER else WAHLPFLICHT_STUNDEN
                kursart = kursarten[(fach, niveau) if niveau else fach]
                bisher = collections.Counter(
                    t['leistung']['lehrerID'] for t in gruppe
                    if not anlegen and t['leistung'].get('lehrerID'))
                try:
                    kurs_id, lehrer_id = kurse.kurs(
                        abschnitte[abschnitt_id], (jahrgang, jahrgang_ids[jahrgang]), (fach, ids_fach[fach]),
                        (f'-{niveau}' if niveau else '') + (f'-{n + 1}' if anzahl > 1 else ''),
                        kursart, stunden, bisher)
                    if anlegen:
                        rand = random.Random(f'{fach}/{abschnitt_id}/{kurs_id}')
                        payload = []
                        for t in gruppe:
                            fehlstunden = rand.randint(0, 6)
                            payload.append({
                                'lernabschnittID': t['lernabschnitt'], 'fachID': ids_fach[fach],
                                'kursID': kurs_id, 'kursart': kursart, 'lehrerID': lehrer_id,
                                'wochenstunden': stunden, 'aufZeugnis': True,
                                'note': _random_note(t['schwach']), 'fehlstundenGesamt': fehlstunden,
                                'fehlstundenUnentschuldigt': rand.randint(0, min(2, fehlstunden)),
                            })
                        kurse.call('POST', 'schueler/leistungsdaten/create/multiple', json=payload)
                    else:
                        for t in gruppe:
                            kurse.call('PATCH', f"schueler/leistungsdaten/{t['leistung']['id']}",
                                       json={'kursID': kurs_id, 'kursart': kursart, 'lehrerID': lehrer_id})
                    geaendert += len(gruppe)
                except RuntimeError as exc:
                    fehler.append(f'{fach}-{jahrgang}{niveau} (Abschnitt {abschnitt_id}): {exc}')
    except (requests.exceptions.RequestException, RuntimeError) as exc:
        print(f'❌ {exc}')
        return geaendert, len(fehler) + 1

    for f in fehler[:10]:
        print(f'❌ {f}')
    for kursart, n in uebersprungen.items():
        print(f'ℹ️  {n} Kurse übersprungen: Kursart {kursart} an Schulform {schulform} nicht zulässig')
    if kurse.fachfremd:
        print(f'⚠️  {kurse.fachfremd} Kurse ohne Lehrkraft mit passendem Fach, fachfremd besetzt')
    print(f'\nErgebnis: {kurse.angelegt} Kurse angelegt, {geaendert} Leistungsdaten in Kursen, {len(fehler)} Fehler')
    return geaendert, len(fehler)


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_kursunterricht(json.load(fh))
