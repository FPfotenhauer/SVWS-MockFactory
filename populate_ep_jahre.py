"""
Setzt die Besuchsjahre der Schuleingangsphase (EP-Jahre).

Schulen mit Primarbereich, in den Lernabschnittsdaten:
  Jahrgang 01: E1, bei Wiederholung E2
  Jahrgang 02: E2, bei Wiederholung E3
  Jahrgang 03 und 04: der letzte Wert aus Jahrgang 02

Ab Jahrgang 05 steht der Wert aus der Grundschule beim Schulbesuch. Ihn setzt
patch_schueler_schulbesuch; war der Schüler in der Eingangsphase an dieser Schule
(PS, V, ...), wird er hier auf den eigenen Wert berichtigt.
"""

import random
from typing import Dict, List, Optional

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

REQUEST_TIMEOUT = 30
# Schulform.hatPrimarbereich() im SVWS-Server
MIT_PRIMARBEREICH = {'FW', 'HI', 'WF', 'G', 'PS', 'S', 'KS', 'V'}
BASIS = {'01': 1, '02': 2}
FOLGEJAHRGAENGE = {'03', '04'}
# Anteil der Kinder mit drei Jahren in der Eingangsphase, wo diese nicht an der Schule stattfand
ANTEIL_E3 = 0.05


def eingangsphase_vorher(schueler_id: int) -> int:
    """E2 oder E3 für eine nicht an dieser Schule durchlaufene Eingangsphase, je Schüler gleich."""
    return 3 if random.Random(f'ep/{schueler_id}').random() < ANTEIL_E3 else 2


def ep_je_schuljahr(abschnitte: List[dict]) -> Dict[int, int]:
    """{schuljahr: EP-Jahre} für die Schuljahre in Jahrgang 01 und 02."""
    werte: Dict[int, int] = {}
    bisher: Optional[int] = None
    for a in abschnitte:
        if a['jahrgang'] not in BASIS or a['schuljahr'] in werte:
            continue
        if bisher is None:
            wert = BASIS[a['jahrgang']] + bool(a['istWiederholung'])
        else:
            wert = bisher + 1
        bisher = werte[a['schuljahr']] = min(wert, 3)
    return werte


def populate_ep_jahre(config):
    """
    Returns:
        (gesetzt, failed)
    """
    db = config['database']
    base = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = (db['username'], db['password'])
    session.verify = False

    def get(path):
        response = session.get(f'{base}/{path}', timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def patch(path, payload) -> bool:
        response = session.patch(f'{base}/{path}', json=payload, timeout=REQUEST_TIMEOUT)
        if response.status_code in (200, 204):
            return True
        print(f'  ✗ {path} {payload}: HTTP {response.status_code} {response.text[:150]}')
        return False

    stammdaten = get('schule/stammdaten')
    if stammdaten.get('schulform') not in MIT_PRIMARBEREICH:
        print('  ↷ Schule ohne Primarbereich: die EP-Jahre stehen nur beim Schulbesuch')
        return 0, 0

    schueler = {}
    for abschnitt in stammdaten['abschnitte']:
        for s in get(f"schueler/abschnitt/{abschnitt['id']}"):
            schueler[s['id']] = s

    historie = {
        schueler_id: sorted(get(f'schueler/{schueler_id}/lernabschnitte'),
                            key=lambda a: (a['schuljahr'], a['abschnitt'], a['wechselNr']))
        for schueler_id in sorted(schueler)
    }
    # Je Abschnitt eine Klasse des Jahrgangs 02 samt Jahrgangs-ID
    klasse_02 = {a['schuljahresabschnitt']: (a['klassenID'], a['jahrgangID'])
                 for abschnitte in historie.values() for a in abschnitte if a['jahrgang'] == '02'}

    gesetzt = failed = 0
    for schueler_id, abschnitte in historie.items():
        werte = ep_je_schuljahr(abschnitte)

        # Zuerst 01 und 02: dabei schreibt der Server den höchsten Wert auf 03 und 04 fort
        for a in abschnitte:
            if a['jahrgang'] in BASIS:
                if patch(f"schueler/lernabschnittsdaten/{a['id']}", {'idEpJahre': werte[a['schuljahr']]}):
                    gesetzt += 1
                else:
                    failed += 1

        folge = [a for a in abschnitte if a['jahrgang'] in FOLGEJAHRGAENGE]
        if werte:
            gesetzt += len(folge)
        elif folge:
            # Ohne Abschnitt in 01/02 (Zuzug, kurze Historie) lässt der Server den Wert nur
            # setzen, während der Abschnitt in einer Klasse des Jahrgangs 02 steht
            wert = eingangsphase_vorher(schueler_id)
            for a in folge:
                pfad = f"schueler/lernabschnittsdaten/{a['id']}"
                ziel = klasse_02.get(a['schuljahresabschnitt'])
                ok = ziel is not None and patch(
                    pfad, {'klassenID': ziel[0], 'jahrgangID': ziel[1], 'idEpJahre': wert})
                ok = ok and patch(pfad, {'klassenID': a['klassenID'], 'jahrgangID': a['jahrgangID']})
                if ok:
                    gesetzt += 1
                else:
                    failed += 1

        aktuell = schueler[schueler_id].get('jahrgang') or ''
        if werte and aktuell.isdigit() and int(aktuell) >= 5:
            if not patch(f'schueler/{schueler_id}/schulbesuch',
                         {'idEingangsphaseGrundschule': werte[max(werte)]}):
                failed += 1

    return gesetzt, failed
