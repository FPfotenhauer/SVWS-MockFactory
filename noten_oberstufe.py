"""
Noten und Fehlstunden der Oberstufe (GY, GE) für die Leistungsdaten, die beim Aktivieren der
Kursblockungen entstehen.

Die Noten eines Schülers hängen zusammen: ein eigenes Leistungsniveau, je Fach eine Stärke
oder Schwäche, je Halbjahr etwas Streuung. Das Jahr vor einer Wiederholung ist deutlich
schwächer. Leistungsdaten, die schon eine Note haben, bleiben unverändert.
"""

import json
import random
from pathlib import Path
from typing import Dict, List, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from oberstufe import OBERSTUFE, SCHULFORMEN

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 60
BASE_DIR = Path(__file__).parent

# Notenpunkte 0 bis 15
NOTEN = ['6', '5-', '5', '5+', '4-', '4', '4+', '3-', '3', '3+', '2-', '2', '2+', '1-', '1', '1+']
# Unter 5 Punkten ist ein Kurs ein Defizit
DEFIZIT = 5
# So viele Defizite hat höchstens, wer nicht wiederholt
MAX_DEFIZITE_EF2 = 1
MAX_DEFIZITE_Q = 5
MAX_DEFIZITE_LK = 2


def noten_planen(schueler_id: int, abschnitte: List[dict]) -> Dict[int, str]:
    """
    Args:
        abschnitte: die Lernabschnitte der Oberstufe, je {'jahrgang', 'schuljahr', 'abschnitt',
                    'leistungen': [{'id', 'fachID', 'kursart', ...}]}

    Returns: {ID der Leistungsdaten: Notenkürzel}
    """
    rand = random.Random(f'noten/{schueler_id}')
    niveau = min(12.5, max(5.5, rand.gauss(9, 2)))
    staerke: Dict[int, float] = {}
    # Schuljahre, deren Jahrgangsstufe später wiederholt wurde
    wiederholt = {a['schuljahr'] for a in abschnitte
                  if any(b['jahrgang'] == a['jahrgang'] and b['schuljahr'] > a['schuljahr'] for b in abschnitte)}

    punkte: Dict[int, int] = {}
    defizite_q = defizite_lk = 0
    for a in sorted(abschnitte, key=lambda a: (a['schuljahr'], a['abschnitt'])):
        schwach = a['schuljahr'] in wiederholt
        defizite_ef2 = 0
        for leistung in sorted(a['leistungen'], key=lambda l: l['fachID']):
            fach = leistung['fachID']
            if fach not in staerke:
                staerke[fach] = rand.gauss(0, 1.5)
            wert = niveau + staerke[fach] + rand.gauss(0, 1) - (4.5 if schwach else 0)
            wert = min(15, max(0 if schwach else 1, round(wert)))

            if wert < DEFIZIT and not schwach:
                if a['jahrgang'] == 'EF' and a['abschnitt'] == 2:
                    if defizite_ef2 >= MAX_DEFIZITE_EF2:
                        wert = DEFIZIT
                    defizite_ef2 += 1
                elif a['jahrgang'] != 'EF':
                    lk = str(leistung.get('kursart') or '').startswith('LK')
                    if defizite_q >= MAX_DEFIZITE_Q or (lk and defizite_lk >= MAX_DEFIZITE_LK):
                        wert = DEFIZIT
                    else:
                        defizite_q += 1
                        defizite_lk += lk
            punkte[leistung['id']] = wert
    return {id_: NOTEN[wert] for id_, wert in punkte.items()}


def populate_noten_oberstufe(config) -> Tuple[int, int]:
    """Returns: (Leistungsdaten mit neuer Note, Fehler)"""
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    def get(pfad):
        resp = session.get(f'{base_url}/{pfad}', timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    gesetzt = 0
    fehler: List[str] = []
    try:
        if (get('schule/stammdaten').get('schulform') or '').upper() not in SCHULFORMEN:
            print('↷ Schulform ohne gymnasiale Oberstufe')
            return 0, 0
        jahrgaenge = [a for a in get('gost/abiturjahrgaenge') if a['abiturjahr'] > 0]
        if not jahrgaenge:
            print('↷ Keine Abiturjahrgänge (--populate-oberstufe)')
            return 0, 0

        for jahrgang in sorted(jahrgaenge, key=lambda j: j['abiturjahr']):
            abi = jahrgang['abiturjahr']
            schueler = [e['schueler'] for e in get(f'gost/abiturjahrgang/{abi}/belegpruefung/EF1')]
            anzahl = mit_noten = 0
            for s in schueler:
                abschnitte = []
                for a in get(f"schueler/{s['id']}/lernabschnitte"):
                    if a.get('jahrgang') not in OBERSTUFE:
                        continue
                    daten = get(f"schueler/lernabschnittsdaten/{a['id']}")
                    abschnitte.append({**a, 'leistungen': daten.get('leistungsdaten') or []})
                # Immer den ganzen Verlauf planen, damit ein zweiter Lauf dieselben Noten ergibt
                noten = noten_planen(s['id'], abschnitte)
                rand = random.Random(f"fehlstunden/{s['id']}")
                neu = 0
                for leistung in (l for a in abschnitte for l in a['leistungen']):
                    fehlstunden = rand.randint(0, 10)
                    unentschuldigt = rand.randint(0, min(3, fehlstunden))
                    if leistung.get('note'):
                        continue
                    resp = session.patch(
                        f"{base_url}/schueler/leistungsdaten/{leistung['id']}",
                        json={'note': noten[leistung['id']], 'fehlstundenGesamt': fehlstunden,
                              'fehlstundenUnentschuldigt': unentschuldigt},
                        timeout=TIMEOUT)
                    if resp.status_code in (200, 204):
                        neu += 1
                    else:
                        fehler.append(f"{s['nachname']}: HTTP {resp.status_code} {resp.text[:150]}")
                anzahl += neu
                mit_noten += bool(neu)
            gesetzt += anzahl
            print(f"✓ Abitur {abi} ({jahrgang['jahrgang']}): {anzahl} Noten für {mit_noten} Schüler")
    except requests.exceptions.RequestException as exc:
        print(f'❌ {exc}')
        return gesetzt, len(fehler) + 1

    for f in fehler[:10]:
        print(f'❌ {f}')
    print(f'\nErgebnis: {gesetzt} Noten, {len(fehler)} Fehler')
    return gesetzt, len(fehler)


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_noten_oberstufe(json.load(fh))
