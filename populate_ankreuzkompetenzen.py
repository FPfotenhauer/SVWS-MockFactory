"""
Legt Ankreuzkompetenzen und ihre Stufen an (katalogdaten/ankreuzkompetenzen.json).

- Primarstufe (Jahrgänge 01 bis 04): Kompetenzen zum Arbeits- und Sozialverhalten (ASV) und
  für jedes Fach je Jahrgang
- übrige Jahrgänge: wenige Beispiele (ASV, Deutsch, Mathematik, Englisch)

Vorhandene Stufen und Kompetenzen bleiben unverändert, ein zweiter Lauf legt nichts doppelt an.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from populate_classes import find_schulform_group

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 30
BASE_DIR = Path(__file__).parent
PRIMAR = ('01', '02', '03', '04')
OHNE_BEISPIEL = ('EF', 'Q1', 'Q2')


def _fach_id(faecher: List[dict], kuerzel: str) -> Optional[int]:
    """Das Fach mit dem Kürzel, sonst mit dem ASD-Kürzel (BK: 'DK' zählt als Deutsch)."""
    for feld in ('kuerzel', 'kuerzelStatistik'):
        fach = next((f for f in faecher if f.get(feld) == kuerzel), None)
        if fach:
            return fach['id']
    return None


def jahrgaenge_der_schule(schulform: str, jahrgaenge: List[dict], struktur: dict) -> Tuple[dict, List[int]]:
    """
    Returns:
        ({'01': ID, ...} der Primarstufe, IDs der übrigen Jahrgänge für die Beispiele)
    """
    ids = {j['kuerzel']: j['id'] for j in jahrgaenge}
    gruppe = find_schulform_group(schulform, struktur)
    # Ohne Gruppe (WB) zählen alle Jahrgänge der Datenbank; BK/SB zählen 01-03 als Ausbildungsjahre
    kuerzel = [j['kuerzel'] for j in gruppe['jahrgaenge']] if gruppe else list(ids)
    primar = {}
    if schulform not in ('BK', 'SB'):
        primar = {k: ids[k] for k in kuerzel if k in PRIMAR and k in ids}
    uebrige = [ids[k] for k in kuerzel if k in ids and k not in primar and k not in OHNE_BEISPIEL]
    return primar, uebrige


def plane(katalog: dict, faecher: List[dict], primar: dict, uebrige: List[int]) -> List[Tuple]:
    """Returns: [(ID des Fachs oder None bei ASV, Text, IDs der Jahrgänge)]"""
    plan: Dict[Tuple[Optional[int], str], set] = {}

    def neu(id_fach, text, ids):
        plan.setdefault((id_fach, text), set()).update(ids)

    if primar:
        for text in katalog['asv']['primarstufe']:
            neu(None, text, primar.values())
        for kuerzel, je_jahrgang in katalog['primarstufe'].items():
            # Am Kürzel, nicht am ASD-Kürzel: sonst bekäme Lesen auch die Texte für Deutsch
            id_fach = next((f['id'] for f in faecher if f.get('kuerzel') == kuerzel), None)
            if id_fach is None:
                continue
            for jg, id_jahrgang in primar.items():
                for text in je_jahrgang.get(str(int(jg)), []):
                    neu(id_fach, text, [id_jahrgang])
    if uebrige:
        for text in katalog['asv']['sekundarstufe']:
            neu(None, text, uebrige)
        for kuerzel, texte in katalog['sekundarstufe'].items():
            id_fach = _fach_id(faecher, kuerzel)
            if id_fach is None:
                continue
            for text in texte:
                neu(id_fach, text, uebrige)
    return [(id_fach, text, sorted(ids)) for (id_fach, text), ids in plan.items()]


def populate_ankreuzkompetenzen(config) -> Tuple[int, int]:
    """Returns: (angelegte Kompetenzen, Fehler)"""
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

    katalog = json.loads((BASE_DIR / 'katalogdaten' / 'ankreuzkompetenzen.json').read_text(encoding='utf-8'))
    struktur = json.loads((BASE_DIR / 'katalogdaten' / 'klassenstruktur.json').read_text(encoding='utf-8'))
    pfad = 'schule/ankreuzkompetenzen'
    try:
        schulform = (call('GET', 'schule/stammdaten').get('schulform') or '').upper()
        konfig = call('GET', f'{pfad}/config') or {}
        if not any(konfig.get('textStufen') or []):
            call('PATCH', f'{pfad}/config', json={'textStufen': katalog['stufen'],
                                                   'textSonstiges': katalog['sonstiges']})
            print(f"✓ Stufen: {', '.join(katalog['stufen'])}")
        primar, uebrige = jahrgaenge_der_schule(schulform, call('GET', 'jahrgaenge'), struktur)
        plan = plane(katalog, call('GET', 'faecher'), primar, uebrige)
        vorhanden = {(k['idFach'], k['floskelText']) for k in call('GET', pfad)}
    except (requests.exceptions.RequestException, RuntimeError, ValueError) as exc:
        print(f'❌ {exc}')
        return 0, 1

    angelegt = 0
    fehler: List[str] = []
    for sortierung, (id_fach, text, ids_jahrgang) in enumerate(plan, start=1):
        if (id_fach, text) in vorhanden:
            continue
        try:
            neu = call('POST', f'{pfad}/create', json={
                'istASV': id_fach is None, 'idFach': id_fach, 'floskelText': text, 'abschnitt': 0,
                'istAktiv': True, 'istSichtbar': True, 'fachSortierung': id_fach or 0,
                'sortierung': sortierung})
            call('POST', f'{pfad}/jahrgangzuordnung/multiple',
                 json=[{'idAnkreuzkompetenz': neu['id'], 'idJahrgang': i} for i in ids_jahrgang])
            angelegt += 1
        except (requests.exceptions.RequestException, RuntimeError) as exc:
            fehler.append(f'{text}: {exc}')

    for f in fehler[:10]:
        print(f'❌ {f}')
    print(f'Ergebnis: {angelegt} Ankreuzkompetenzen angelegt, {len(plan) - angelegt - len(fehler)} vorhanden, '
          f'{len(fehler)} Fehler')
    return angelegt, len(fehler)


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_ankreuzkompetenzen(json.load(fh))
