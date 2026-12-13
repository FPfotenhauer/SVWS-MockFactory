"""
Kursunterricht der Jahrgänge 1 bis 10: Religion bzw. Praktische Philosophie und die zweite
Fremdsprache als Kurse je Jahrgang, für jedes Halbjahr der Historie.

- Religion richtet sich nach der Konfession: evangelisch, katholisch, sonst ab Klasse 5
  Praktische Philosophie (an Grundschulen dann kein Unterricht). Diese Leistungsdaten
  werden neu angelegt.
- Die zweite Fremdsprache ist schon als Klassenunterricht vorhanden; die Leistungsdaten
  werden auf den Kurs umgehängt, Noten bleiben.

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
KURSART_ZWEITE_SPRACHE = {'GY': 'WPIGY'}
KURSART_ZWEITE_SPRACHE_SONST = 'WPI'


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
                  rand: random.Random) -> Optional[int]:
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
            lehrer = self.lehrkraft(abschnitt_id, fach[1], bisher, random.Random(f'kurs/{schluessel}'))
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
        abschnitte = {a['id']: (a['id'], a['schuljahr'], a['abschnitt']) for a in schule['abschnitte']}
        kursart_sprache = KURSART_ZWEITE_SPRACHE.get(schulform, KURSART_ZWEITE_SPRACHE_SONST)

        relfaecher = religionsfaecher(schulform)
        ids_religion = _ensure_faecher(kurse.base_url, kurse.session, {
            k: {'text': v, 'statistik': k} for k, v in relfaecher.items()})
        ids_sprache = {f['kuerzel']: f['id'] for f in kurse.call('GET', 'faecher')
                       if f['kuerzel'] in ZWEITE_SPRACHEN}
        fach_kuerzel = {i: k for k, i in {**ids_sprache, **ids_religion}.items()}
        kurse.lade_lehrer()

        konfessionen = {r['id']: _religion(f"{r.get('bezeichnung')} {r.get('bezeichnungZeugnis')}")
                        for r in kurse.call('GET', 'schule/religionen')}
        schueler_ids = {s['id'] for a in abschnitte
                        for s in kurse.call('GET', f'schueler/abschnitt/{a}')}
        print(f'Lese die Lernabschnitte von {len(schueler_ids)} Schülern...')

        # (Abschnitt, Jahrgang, Fach) → Teilnehmer
        neu: Dict[tuple, List[dict]] = collections.defaultdict(list)
        jahrgang_ids: Dict[str, int] = {}
        for schueler_id in sorted(schueler_ids):
            lernabschnitte = [a for a in kurse.call('GET', f'schueler/{schueler_id}/lernabschnitte')
                              if a.get('jahrgang') in JAHRGAENGE and a['schuljahresabschnitt'] in abschnitte]
            if not lernabschnitte:
                continue
            konfession = konfessionen.get(kurse.call('GET', f'schueler/{schueler_id}/stammdaten').get('religionID'))
            for a in lernabschnitte:
                jahrgang = a['jahrgang']
                jahrgang_ids[jahrgang] = a['jahrgangID']
                abschnitt_id = a['schuljahresabschnitt']
                leistungen = kurse.call('GET', f"schueler/lernabschnittsdaten/{a['id']}").get('leistungsdaten') or []
                # Das Jahr vor einer Wiederholung ist schwächer
                schwach = any(b['jahrgang'] == jahrgang and b['schuljahr'] > a['schuljahr'] for b in lernabschnitte)
                eintrag = {'lernabschnitt': a['id'], 'schwach': schwach}

                fach = religionsfach(konfession, jahrgang)
                hat_religion = any(fach_kuerzel.get(l['fachID']) in RELIGIONSFAECHER for l in leistungen)
                if fach in ids_religion and not hat_religion:
                    neu[(abschnitt_id, jahrgang, fach)].append(eintrag)

                for leistung in leistungen:
                    sprache = fach_kuerzel.get(leistung['fachID'])
                    if sprache in ids_sprache and not leistung.get('kursID'):
                        neu[(abschnitt_id, jahrgang, sprache)].append({**eintrag, 'leistung': leistung})

        ids_fach = {**ids_sprache, **ids_religion}
        # Je Schuljahr in zeitlicher Folge, damit die Lehrkraft aus dem ersten Halbjahr bleibt
        for (abschnitt_id, jahrgang, fach), teilnehmer in sorted(
                neu.items(), key=lambda x: (abschnitte[x[0][0]][1:], x[0][1], x[0][2])):
            religion = fach in RELIGIONSFAECHER
            anzahl = -(-len(teilnehmer) // KURSGROESSE)
            for n in range(anzahl):
                gruppe = teilnehmer[n::anzahl]
                stunden = RELIGION_STUNDEN if religion else gruppe[0]['leistung']['wochenstunden']
                kursart = KURSART_RELIGION if religion else kursart_sprache
                bisher = collections.Counter(
                    t['leistung']['lehrerID'] for t in gruppe
                    if not religion and t['leistung'].get('lehrerID'))
                try:
                    kurs_id, lehrer_id = kurse.kurs(
                        abschnitte[abschnitt_id], (jahrgang, jahrgang_ids[jahrgang]), (fach, ids_fach[fach]),
                        f'-{n + 1}' if anzahl > 1 else '', kursart, stunden, bisher)
                    if religion:
                        rand = random.Random(f'religion/{abschnitt_id}/{kurs_id}')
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
                    fehler.append(f'{fach}-{jahrgang} (Abschnitt {abschnitt_id}): {exc}')
    except (requests.exceptions.RequestException, RuntimeError) as exc:
        print(f'❌ {exc}')
        return geaendert, len(fehler) + 1

    for f in fehler[:10]:
        print(f'❌ {f}')
    if kurse.fachfremd:
        print(f'⚠️  {kurse.fachfremd} Kurse ohne Lehrkraft mit passendem Fach, fachfremd besetzt')
    print(f'\nErgebnis: {kurse.angelegt} Kurse angelegt, {geaendert} Leistungsdaten in Kursen, {len(fehler)} Fehler')
    return geaendert, len(fehler)


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_kursunterricht(json.load(fh))
