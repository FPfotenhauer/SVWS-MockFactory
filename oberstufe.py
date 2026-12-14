"""
Grundlagen der gymnasialen Oberstufe (GY, GE): Sprachfolge der Schüler, die neu
einsetzende Fremdsprache als Fach und die Abiturjahrgänge für EF, Q1 und Q2.

Die zweite Fremdsprache ergibt sich fest aus der Schüler-ID, damit Sprachbelegungen und
Noten ohne gemeinsamen Cache zusammenpassen.
"""

import json
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 30
BASE_DIR = Path(__file__).parent

# Schulformen mit gymnasialer Oberstufe (Katalog Schulform: hatGymOb), HI folgt später
SCHULFORMEN = {'GY', 'GE', 'SG'}
JAHRGAENGE = ['05', '06', '07', '08', '09', '10', 'EF', 'Q1', 'Q2']
OBERSTUFE = ['EF', 'Q1', 'Q2']
ZWEITE_SPRACHEN = ('F', 'L', 'S')
ZWEITE_SPRACHE_GEWICHTE = (40, 30, 30)
# An Gesamtschulen wählt nur ein Teil eine zweite Fremdsprache in der Sek I
ANTEIL_ZWEITE_SPRACHE_GE = 0.4
# Fach der ab der EF neu einsetzenden Fremdsprache: (Kürzel, Bezeichnung, Sprache)
NEUE_SPRACHE = ('S0', 'Spanisch (neu einsetzend)', 'S')


# Oberstufenfächer wie in der Vorlage eines Gymnasiums: Kürzel -> Aufgabenfeld (None: keines)
OBERSTUFENFAECHER = {'D': '1', 'E': '1', 'F': '1', 'L': '1', 'S': '1', 'KU': '1', 'MU': '1',
                     'EK': '2', 'GE': '2', 'SW': '2', 'PL': '2', 'PA': '2',
                     'M': '3', 'BI': '3', 'CH': '3', 'PH': '3', 'IF': '3',
                     'ER': None, 'KR': None, 'PP': None, 'SP': None}
FREMDSPRACHEN = {'E', 'F', 'L', 'S'}


def beginn_zweite_sprache(gliederung: Optional[str]) -> str:
    return '06' if gliederung == 'GY8' else '07'


def zweite_sprache(schueler_id: int, schulform: str) -> Optional[str]:
    """Zweite Fremdsprache der Sek I, oder None."""
    rand = random.Random(f'sprache/{schueler_id}')
    if schulform == 'GE' and rand.random() >= ANTEIL_ZWEITE_SPRACHE_GE:
        return None
    return rand.choices(ZWEITE_SPRACHEN, weights=ZWEITE_SPRACHE_GEWICHTE)[0]


def sprachbelegungen(schueler_id: int, schulform: str, jahrgang: str, beginn: str) -> List[dict]:
    """
    Englisch ab Klasse 5, die zweite Fremdsprache ab `beginn`, sobald der Jahrgang erreicht
    ist. Wer in der Sek I keine hatte, beginnt in der EF mit Spanisch.
    """
    def belegung(sprache, reihenfolge, von):
        return {'sprache': sprache, 'reihenfolge': reihenfolge, 'belegungVonJahrgang': von,
                'belegungVonAbschnitt': 1, 'belegungBisAbschnitt': 2}

    result = [belegung('E', 1, '05')]
    if jahrgang not in JAHRGAENGE or JAHRGAENGE.index(jahrgang) < JAHRGAENGE.index(beginn):
        return result
    sprache = zweite_sprache(schueler_id, schulform)
    if sprache:
        result.append(belegung(sprache, 2, beginn))
    elif jahrgang in OBERSTUFE:
        result.append(belegung(NEUE_SPRACHE[2], 2, 'EF'))
    return result


def mit_zweiter_sprache(jahrgaenge: Dict[str, List[dict]], beginn: str) -> Dict[str, List[dict]]:
    """
    Stundentafel, in der ab `beginn` bis Klasse 10 alle zweiten Fremdsprachen stehen;
    welche davon ein Schüler hat, entscheidet zweite_sprache().
    """
    result = {}
    for jahrgang, faecher in jahrgaenge.items():
        uebrige = [f for f in faecher if f['schluessel'] not in ZWEITE_SPRACHEN]
        if jahrgang >= beginn:
            namen = {'F': 'Französisch', 'L': 'Latein', 'S': 'Spanisch'}
            uebrige += [{'schluessel': s, 'wochenstunden': 4, 'text': namen[s]} for s in ZWEITE_SPRACHEN]
        result[jahrgang] = uebrige
    return result


def ensure_neue_sprache(base_url: str, session: requests.Session) -> Optional[int]:
    """Legt das Fach der neu einsetzenden Fremdsprache an, falls es fehlt. Returns: Fach-ID"""
    kuerzel, bezeichnung, _ = NEUE_SPRACHE
    resp = session.get(f'{base_url}/faecher', timeout=TIMEOUT)
    resp.raise_for_status()
    vorhanden = next((f['id'] for f in resp.json() if f['kuerzel'] == kuerzel), None)
    if vorhanden:
        return vorhanden
    resp = session.post(f'{base_url}/faecher/create', timeout=TIMEOUT, json={
        'kuerzel': kuerzel, 'kuerzelStatistik': kuerzel, 'bezeichnung': bezeichnung,
        'aufZeugnis': True, 'istSichtbar': True, 'istPruefungsordnungsRelevant': True,
        'istOberstufenFach': True, 'istFremdsprache': True, 'istMoeglichAlsNeueFremdspracheInSekII': True,
        'istNachpruefungErlaubt': False, 'istSchriftlichZK': False, 'istSchriftlichBA': False,
        'istFHRFach': False, 'holeAusAltenLernabschnitten': False, 'sortierung': 32000,
    })
    if resp.status_code not in (200, 201):
        print(f'❌ Fach {kuerzel}: HTTP {resp.status_code} {resp.text[:150]}')
        return None
    print(f'✓ Fach {kuerzel} ({bezeichnung}) angelegt')
    return resp.json()['id']


def kennzeichne_oberstufenfaecher(base_url: str, session: requests.Session) -> int:
    """
    Manche Vorlage-Schulen (SG) bringen nur D, E und M mit; die übrigen Fächer sind dann
    ohne Oberstufen-Kennzeichen angelegt und fehlen im Abiturjahrgang.

    Returns:
        int: Anzahl Fehler
    """
    resp = session.get(f'{base_url}/faecher', timeout=TIMEOUT)
    resp.raise_for_status()
    fehler = 0
    for fach in resp.json():
        kuerzel = fach['kuerzel']
        if fach.get('istOberstufenFach') or kuerzel not in OBERSTUFENFAECHER:
            continue
        daten = {'istOberstufenFach': True, 'aufgabenfeld': OBERSTUFENFAECHER[kuerzel]}
        if kuerzel in FREMDSPRACHEN:
            daten['istFremdsprache'] = True
        r = session.patch(f"{base_url}/faecher/{fach['id']}", json=daten, timeout=TIMEOUT)
        if r.status_code not in (200, 204):
            print(f'❌ Fach {kuerzel}: HTTP {r.status_code} {r.text[:150]}')
            fehler += 1
    return fehler


def populate_oberstufe(config) -> Tuple[int, int]:
    """Returns: (angelegte Abiturjahrgänge, Fehler)"""
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    def get(pfad):
        resp = session.get(f'{base_url}/{pfad}', timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    angelegt = fehler = 0
    try:
        stammdaten = get('schule/stammdaten')
        if (stammdaten.get('schulform') or '').upper() not in SCHULFORMEN:
            print('↷ Schulform ohne gymnasiale Oberstufe')
            return 0, 0
        if ensure_neue_sprache(base_url, session) is None:
            fehler += 1
        fehler += kennzeichne_oberstufenfaecher(base_url, session)
        jahrgaenge = {j['kuerzel']: j['id'] for j in get('jahrgaenge')}
        vorhanden = {a['jahrgang'] for a in get('gost/abiturjahrgaenge')}
        for jahrgang in OBERSTUFE:
            if jahrgang in vorhanden or jahrgang not in jahrgaenge:
                continue
            resp = session.post(
                f"{base_url}/gost/abiturjahrgang/new/{stammdaten['idSchuljahresabschnitt']}/{jahrgaenge[jahrgang]}",
                timeout=TIMEOUT)
            if resp.status_code != 200:
                fehler += 1
                print(f'❌ Abiturjahrgang {jahrgang}: HTTP {resp.status_code} {resp.text[:150]}')
                continue
            angelegt += 1
            print(f'✓ Abiturjahrgang {resp.json()} ({jahrgang})')
    except requests.exceptions.RequestException as exc:
        print(f'❌ {exc}')
        return angelegt, fehler + 1
    return angelegt, fehler


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_oberstufe(json.load(fh))
