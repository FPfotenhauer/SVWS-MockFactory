"""
Legt für den Benutzer aus der config.json Wiedervorlagen zu Schülern und Lehrkräften an:
teils überfällig, teils in den nächsten Wochen fällig, teils erledigt.
"""

import json
import random
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import List, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from zeitraum import bezugsdatum

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 30
RAND = random.Random()
BASE_DIR = Path(__file__).parent

# Person-Typen der Wiedervorlage
OHNE_PERSON = None
LEHRER = 1
SCHUELER = 2

TEXTE = {
    SCHUELER: [
        'Attest nachfordern', 'Elterngespräch vereinbaren', 'Unterschrift auf der Einverständniserklärung fehlt',
        'Schulbescheinigung ausstellen', 'Fehlzeiten prüfen', 'Nachweis zum Masernschutz anfordern',
        'Neue Anschrift bestätigen lassen', 'Antrag auf Schülerfahrkosten nachhalten',
        'Förderplan überprüfen', 'Leihbuch zurückfordern',
    ],
    LEHRER: [
        'Fortbildungsnachweis anfordern', 'Termin für das Mitarbeitergespräch abstimmen',
        'Dienstreiseantrag nachreichen lassen',
    ],
    OHNE_PERSON: [
        'Termine für die Zeugniskonferenzen festlegen', 'Statistikdaten prüfen',
        'Einladung zur Schulkonferenz versenden',
    ],
}
# (Person-Typ, Anzahl)
ANZAHL = [(SCHUELER, 12), (LEHRER, 2), (OHNE_PERSON, 2)]


def _cache(name: str) -> List[dict]:
    pfad = BASE_DIR / name
    return json.loads(pfad.read_text(encoding='utf-8')) if pfad.exists() else []


def plane_wiedervorlagen(schueler_ids: List[int], lehrer_ids: List[int], heute, rand: random.Random = RAND) -> List[dict]:
    """[{'daten': Anfrage, 'erledigt': bool}]"""
    personen = {SCHUELER: schueler_ids, LEHRER: lehrer_ids, OHNE_PERSON: [None]}
    result = []
    for typ, anzahl in ANZAHL:
        for bemerkung in rand.sample(TEXTE[typ], min(anzahl, len(TEXTE[typ]))) + \
                rand.choices(TEXTE[typ], k=max(anzahl - len(TEXTE[typ]), 0)):
            if not personen[typ]:
                continue
            # abwechselnd erledigt, überfällig/heute und künftig
            art = len(result) % 3
            tage = {0: -rand.randint(8, 40), 1: -rand.randint(0, 7), 2: rand.randint(1, 30)}[art]
            zeitpunkt = datetime.combine(heute + timedelta(days=tage), time(rand.randint(8, 15), rand.choice([0, 30])))
            daten = {
                'bemerkung': bemerkung,
                'tsWiedervorlage': zeitpunkt.strftime('%Y-%m-%d %H:%M:%S'),
                'automatischErledigt': False,
            }
            if typ is not None:
                daten['typPerson'] = typ
                daten['idPerson'] = rand.choice(personen[typ])
            result.append({'daten': daten, 'erledigt': art == 0})
    return result


def populate_wiedervorlagen(config) -> Tuple[int, int]:
    """Returns: (angelegte Wiedervorlagen, Fehler)"""
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/wiedervorlage"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    try:
        resp = session.get(f'{base_url}/liste', timeout=TIMEOUT)
        resp.raise_for_status()
        if resp.json():
            print('↷ Wiedervorlagen sind bereits vorhanden')
            return 0, 0
    except requests.exceptions.RequestException as exc:
        print(f'❌ {exc}')
        return 0, 1

    schueler = [s['id'] for s in _cache('.schueler_cache.json') if s.get('status', 2) == 2]
    lehrer = [l['id'] for l in _cache('.lehrer_cache.json')]
    angelegt = fehler = 0
    for eintrag in plane_wiedervorlagen(schueler, lehrer, bezugsdatum(config)):
        try:
            resp = session.post(f'{base_url}/neu', json=eintrag['daten'], timeout=TIMEOUT)
            if resp.status_code in (200, 201) and eintrag['erledigt']:
                resp = session.post(f"{base_url}/{resp.json()['id']}/erledigt", timeout=TIMEOUT)
            if resp.status_code not in (200, 201, 204):
                fehler += 1
                print(f"❌ {eintrag['daten']['bemerkung']}: HTTP {resp.status_code} {resp.text[:150]}")
                continue
            angelegt += 1
        except requests.exceptions.RequestException as exc:
            fehler += 1
            print(f'❌ {exc}')
    print(f'✓ {angelegt} Wiedervorlagen angelegt')
    return angelegt, fehler


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_wiedervorlagen(json.load(fh))
