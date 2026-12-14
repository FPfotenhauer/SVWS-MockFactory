"""
Klassen, Studierende und Stundentafeln am Weiterbildungskolleg (WB).

Das Weiterbildungskolleg arbeitet im Semesterbetrieb: Jeder Schuljahresabschnitt ist ein
Semester. Aufgenommen wird zu jedem Semester, eine Klasse heißt nach Bildungsgang und
Aufnahme (AG25A = Abendgymnasium, 1. Halbjahr 2025/26; B = 2. Halbjahr) und rückt mit jedem
Abschnitt ein Semester weiter. Vorgänger- und Folgeklassen sind verknüpft.

- Abendrealschule (R02): zwei Vorkurs-Semester (91, 92), dann R1 bis R4
- Abendgymnasium (G02) und Kolleg (K02): zwei Vorkurs-Semester (V1, V2), dann S1 bis S6

Die Stundentafeln folgen den Rahmenwerten der APO-WBK. In der Qualifikationsphase hat jede
Klasse dieselben Leistungskurse, eine Laufbahnplanung gibt es noch nicht.

Die Funktionen für Studierende und Lernabschnitte heißen wie in berufskolleg.py, damit die
übrigen Skripte beide Module gleich verwenden können (klassendaten.bildungsgang_modul).
"""

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from berufskolleg import verteile_auf_klassen  # noqa: F401  (gleiche Schnittstelle)
from klassendaten import id_klassenart

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 60
BASE_DIR = Path(__file__).parent
CACHE_FILE = BASE_DIR / '.klassen_cache.json'
HISTORY_CACHE_FILE = BASE_DIR / '.klassen_historie_cache.json'

# Organisationsform: Vollbeleger/-in (Katalog WeiterbildungskollegOrganisationsformen)
VOLLBELEGER = 2002000


class Bildungsgang(NamedTuple):
    gliederung: str
    id_gliederung: int          # Katalog Schulgliederung
    kurz: str                   # Kurzzeichen der Klassen
    bezeichnung: str
    jahrgaenge: Tuple[str, ...]  # ein Jahrgang je Semester
    alter: Tuple[int, int]      # Alter bei der Aufnahme


BILDUNGSGAENGE = [
    Bildungsgang('R02', 18003000, 'AR', 'Abendrealschule', ('91', '92', 'R1', 'R2', 'R3', 'R4'), (18, 30)),
    Bildungsgang('G02', 18001000, 'AG', 'Abendgymnasium', ('V1', 'V2', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6'), (19, 30)),
    Bildungsgang('K02', 18002000, 'KL', 'Kolleg', ('V1', 'V2', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6'), (19, 28)),
]

# Fächer: Kürzel -> (Bezeichnung, Statistikkürzel)
FAECHER = {
    'D': ('Deutsch', 'D'), 'M': ('Mathematik', 'M'), 'E': ('Englisch', 'E'), 'L': ('Latein', 'L'),
    'GE': ('Geschichte', 'GE'), 'SW': ('Sozialwissenschaften', 'SW'), 'GL': ('Gesellschaftslehre', 'GL'),
    'BI': ('Biologie', 'BI'), 'CH': ('Chemie', 'CH'), 'NW': ('Naturwissenschaften', 'NW'),
    'IF': ('Informatik', 'IF'), 'PL': ('Philosophie', 'PL'), 'ER': ('Evangelische Religionslehre', 'ER'),
}

# Wochenstunden je Semester: (Kürzel, Stunden[, Kursart[, Abiturfach]])
_AR_VORKURS = [('D', 4), ('M', 4), ('E', 4)]
_AR_HAUPTPHASE = [('D', 4), ('M', 4), ('E', 4), ('GL', 2), ('NW', 2), ('IF', 2, 'WP'), ('ER', 1)]
_VORKURS = [('D', 4), ('M', 4), ('E', 4)]
_AG_EINFUEHRUNG = [('D', 4), ('M', 4), ('E', 4), ('L', 4), ('GE', 2), ('BI', 2)]
_AG_QUALIFIKATION = [('D', 5, 'LK1', 1), ('BI', 5, 'LK2', 2), ('M', 3, 'GKS'), ('E', 3, 'GKS'),
                     ('GE', 3, 'GKM'), ('ER', 2, 'GKM')]
_KL_EINFUEHRUNG = [('D', 4), ('M', 4), ('E', 4), ('L', 4), ('GE', 2), ('SW', 2), ('BI', 2), ('CH', 2),
                   ('PL', 2), ('ER', 2)]
_KL_QUALIFIKATION = [('D', 5, 'LK1', 1), ('E', 5, 'LK2', 2), ('M', 3, 'GKS'), ('L', 3, 'GKS'),
                     ('GE', 3, 'GKM'), ('SW', 3, 'GKM'), ('BI', 3, 'GKM'), ('CH', 3, 'GKM'), ('ER', 2, 'GKM')]

STUNDENTAFELN = {
    'R02': [_AR_VORKURS] * 2 + [_AR_HAUPTPHASE] * 4,
    'G02': [_VORKURS] * 2 + [_AG_EINFUEHRUNG] * 2 + [_AG_QUALIFIKATION] * 4,
    'K02': [_VORKURS] * 2 + [_KL_EINFUEHRUNG] * 2 + [_KL_QUALIFIKATION] * 4,
}


def _fach(kuerzel: str, stunden: int, kursart: Optional[str] = None, abifach: Optional[int] = None) -> dict:
    text, statistik = FAECHER[kuerzel]
    return {'schluessel': kuerzel, 'text': text, 'statistik': statistik, 'wochenstunden': stunden,
            'kursart': kursart, 'abifach': abifach}


def stundentafel(historie: Optional[List[dict]] = None) -> dict:
    """Stundentafeln im Format von Stundentafeln.json, je Bildungsgang und Semester ("G02/S1")."""
    jahrgaenge = {f'{b.gliederung}/{jg}': [_fach(*f) for f in STUNDENTAFELN[b.gliederung][n]]
                  for b in BILDUNGSGAENGE for n, jg in enumerate(b.jahrgaenge)}
    return {'bezeichnung': 'Weiterbildungskolleg (APO-WBK)', 'jahrgaenge': jahrgaenge}


def stundentafel_schluessel(klasse: dict, abschnitt: dict) -> Optional[str]:
    """Schlüssel der Stundentafel einer Klasse der Klassenhistorie, z. B. G02/S1."""
    if not klasse.get('bildungsgang'):
        return None
    return f"{klasse['gliederung']}/{klasse['jahrgang']}"


def _aufnahme(abschnitt: dict, semester_zurueck: int) -> Tuple[int, int]:
    """(Schuljahr, Abschnitt) vor semester_zurueck Semestern."""
    nummer = abschnitt['schuljahr'] * 2 + abschnitt['abschnitt'] - 1 - semester_zurueck
    return nummer // 2, nummer % 2 + 1


def _beginn(schuljahr: int, abschnitt: int) -> date:
    return date(schuljahr, 8, 1) if abschnitt == 1 else date(schuljahr + 1, 2, 1)


def populate_wbk_klassen(config, stammdaten: dict) -> Tuple[int, int]:
    """Returns: (angelegte Klassen, Fehler)"""
    from populate_classes import target_sections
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
        abschnitte = target_sections(config, stammdaten)
        jahrgaenge = {j['kuerzel']: j['id'] for j in call('GET', 'jahrgaenge')}
    except (requests.exceptions.RequestException, RuntimeError, ValueError) as exc:
        print(f'❌ {exc}')
        return 0, 1

    angelegt = fehler = 0
    historie = []
    vorige: Dict[str, dict] = {}
    for abschnitt in abschnitte:
        klassen = []
        for sortierung, b in enumerate(BILDUNGSGAENGE, start=1):
            for n, jg in enumerate(b.jahrgaenge):
                if jg not in jahrgaenge:
                    print(f"⚠️  Jahrgang '{jg}' nicht in API gefunden, überspringe")
                    continue
                einschulung, beginn_abschnitt = _aufnahme(abschnitt, n)
                kuerzel = f"{b.kurz}{einschulung % 100:02d}{'AB'[beginn_abschnitt - 1]}"
                vorgaenger = vorige.get(kuerzel)
                payload = {
                    'idSchuljahresabschnitt': abschnitt['id'], 'kuerzel': kuerzel,
                    'idJahrgang': jahrgaenge[jg], 'parallelitaet': 'A',
                    'sortierung': sortierung * 10 + n,
                    'beschreibung': f'{b.bezeichnung}, {n + 1}. Semester',
                    'idSchulgliederung': b.id_gliederung,
                    'idKlassenart': id_klassenart(abschnitt['schuljahr']),
                }
                if vorgaenger:
                    payload['idVorgaengerklasse'] = vorgaenger['id']
                try:
                    klasse = call('POST', 'klassen/create', json=payload)
                    angelegt += 1
                    if vorgaenger:
                        call('PATCH', f"klassen/{vorgaenger['id']}", json={'idFolgeklasse': klasse['id']})
                except (requests.exceptions.RequestException, RuntimeError) as exc:
                    print(f"  {abschnitt['schuljahr']}/{abschnitt['abschnitt']} {kuerzel}: ❌ {exc}")
                    fehler += 1
                    continue
                klassen.append({'id': klasse['id'], 'kuerzel': kuerzel, 'idJahrgang': payload['idJahrgang'],
                                'folge': kuerzel if n + 1 < len(b.jahrgaenge) else None,
                                'idVorgaengerklasse': payload.get('idVorgaengerklasse'),
                                # für Studierende und Lernabschnitte (Funktionen unten)
                                'gliederung': b.gliederung, 'bildungsgang': b.kurz, 'jahrgang': jg,
                                'einschulung': einschulung, 'beginnAbschnitt': beginn_abschnitt,
                                'idSchulgliederung': b.id_gliederung})
        vorige = {k['kuerzel']: k for k in klassen}
        historie.append({'id': abschnitt['id'], 'schuljahr': abschnitt['schuljahr'],
                         'abschnitt': abschnitt['abschnitt'], 'klassen': klassen})
        print(f"Abschnitt {abschnitt['schuljahr']}/{abschnitt['abschnitt']}: {len(klassen)} Klassen")

    if historie and historie[-1]['klassen']:
        with open(CACHE_FILE, 'w', encoding='utf-8') as fh:
            json.dump([{'id': k['id'], 'kuerzel': k['kuerzel'], 'idJahrgang': k['idJahrgang']}
                       for k in historie[-1]['klassen']], fh, indent=2, ensure_ascii=False)
        with open(HISTORY_CACHE_FILE, 'w', encoding='utf-8') as fh:
            json.dump(historie, fh, indent=2, ensure_ascii=False)
    print(f'Ergebnis: {angelegt} Klassen angelegt, {fehler} Fehler')
    return angelegt, fehler


# ---------------------------------------------------------------------------
# Studierende und Lernabschnitte (Schnittstelle wie berufskolleg.py)
# ---------------------------------------------------------------------------

def lade_klasseninfo() -> Dict[int, dict]:
    """Klassen-ID -> Bildungsgang-Daten der Klasse aus der Klassenhistorie (alle Abschnitte)."""
    if not HISTORY_CACHE_FILE.exists():
        return {}
    with open(HISTORY_CACHE_FILE, encoding='utf-8') as fh:
        historie = json.load(fh)
    return {k['id']: k for a in historie for k in a['klassen'] if k.get('bildungsgang')}


def schueler_daten(info: dict, rand) -> dict:
    """Geburtsdatum, Anmeldung und Aufnahme eines Studierenden der Klasse."""
    beginn = _beginn(info['einschulung'], info['beginnAbschnitt'])
    von, bis = next(b.alter for b in BILDUNGSGAENGE if b.kurz == info['bildungsgang'])
    juengster = date(beginn.year - rand.randint(von, bis), beginn.month, beginn.day)
    return {
        'geburtsdatum': (juengster - timedelta(days=rand.randint(0, 364))).isoformat(),
        'anmeldedatum': (beginn - timedelta(days=90)).isoformat(),
        'aufnahmedatum': beginn.isoformat(),
    }


def lernabschnitt_felder_bk(info: dict, id_foerderschwerpunkt: Optional[int] = None) -> dict:
    """Gliederung, Organisationsform und Klassenart für den Lernabschnitt."""
    return {
        'idSchulgliederung': info['idSchulgliederung'],
        'idOrganisationsform': VOLLBELEGER,
        'idKlassenart': id_klassenart(info['einschulung']),
    }


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        cfg = json.load(fh)
    from populate_classes import fetch_stammdaten
    populate_wbk_klassen(cfg, fetch_stammdaten(cfg))
