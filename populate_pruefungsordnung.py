"""
Setzt die Prüfungsordnung in Klassen und Lernabschnitten.

Die Auswahl steht in pruefungsordnung.py; neue Schüler bekommen sie schon beim Anlegen (siehe
klassendaten.lernabschnitt_felder), hier werden bestehende Daten nachgezogen.

Die Klasse bekommt zuerst die häufigste Ordnung ihrer Schüler; der Server schreibt sie dabei in
die Lernabschnitte der Klasse. Danach werden die einzelnen Lernabschnitte im Block gesetzt, die
abweichen (Förderschüler).
"""

from collections import Counter, defaultdict
from typing import Dict, Optional

import requests
import urllib3

from klassendaten import _gliederungen
from pruefungsordnung import OHNE_KATALOG, STANDARD, lade_katalog, variante, waehle

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

REQUEST_TIMEOUT = 60
BLOCKGROESSE = 200


def populate_pruefungsordnung(config, dry_run: bool = False):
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

    stammdaten = get('schule/stammdaten')
    schulform = (stammdaten.get('schulform') or '').upper()
    if schulform in OHNE_KATALOG:
        print(f'  ↷ Schulform {schulform}: der Katalog kennt keine Prüfungsordnungen')
        return 0, 0
    katalog = lade_katalog(session, base)
    schluessel = {h['id']: h['schluessel'] for h in _gliederungen()}

    schueler = {s['id'] for ab in stammdaten['abschnitte'] for s in get(f"schueler/abschnitt/{ab['id']}")}
    abschnitte = [a for schueler_id in sorted(schueler) for a in get(f'schueler/{schueler_id}/lernabschnitte')]
    ziele: Dict[int, str] = {}      # Lernabschnitt -> Prüfungsordnung
    je_klasse = defaultdict(Counter)
    ohne = Counter()
    for a in abschnitte:
        voll = get(f"schueler/lernabschnittsdaten/{a['id']}")
        gliederung = schluessel.get(voll.get('idSchulgliederung'), STANDARD)
        po = waehle(katalog, schulform, gliederung, a['jahrgang'], a['schuljahr'],
                    bool(voll.get('hatAOSF')), variante(a.get('klasse'), a['klassenID']))
        if po is None:
            ohne[(a['jahrgang'], gliederung)] += 1
            continue
        ziele[a['id']] = po
        je_klasse[(a['klassenID'], a['schuljahr'])][po] += 1

    verteilung = Counter((a['jahrgang'], ziele.get(a['id'])) for a in abschnitte)
    for (jg, po), n in sorted(verteilung.items(), key=str):
        print(f'  {jg:>3} {po or "-":<24} {n}')
    for (jg, gl), n in sorted(ohne.items()):
        print(f'  ⚠ kein Eintrag für Jahrgang {jg}, Gliederung {gl}: {n} Lernabschnitte')
    if dry_run:
        return 0, 0

    gesetzt = failed = 0
    for (klasse_id, _), zaehler in je_klasse.items():
        wert = zaehler.most_common(1)[0][0]
        r = session.patch(f'{base}/klassen/{klasse_id}', json={'pruefungsordnung': wert}, timeout=REQUEST_TIMEOUT)
        if r.status_code not in (200, 204):
            print(f'  ✗ Klasse {klasse_id} {wert}: HTTP {r.status_code} {r.text[:120]}')
            failed += 1

    # Die Klassen haben die Lernabschnitte der Mitschüler schon mitgezogen: erneut lesen
    offen = [{'id': i, 'pruefungsOrdnung': po} for i, po in ziele.items()
             if get(f'schueler/lernabschnittsdaten/{i}').get('pruefungsOrdnung') != po]
    gesetzt += len(ziele) - len(offen)
    for i in range(0, len(offen), BLOCKGROESSE):
        block = offen[i:i + BLOCKGROESSE]
        r = session.patch(f'{base}/schueler/lernabschnittsdaten', json=block, timeout=REQUEST_TIMEOUT)
        if r.status_code in (200, 204):
            gesetzt += len(block)
            continue
        print(f'  ⚠ Block HTTP {r.status_code} {r.text[:120]}: einzeln')
        for eintrag in block:
            r = session.patch(f"{base}/schueler/lernabschnittsdaten/{eintrag['id']}",
                              json={'pruefungsOrdnung': eintrag['pruefungsOrdnung']}, timeout=REQUEST_TIMEOUT)
            if r.status_code in (200, 204):
                gesetzt += 1
            else:
                print(f"  ✗ Lernabschnitt {eintrag['id']} {eintrag['pruefungsOrdnung']}: "
                      f'HTTP {r.status_code} {r.text[:120]}')
                failed += 1
    return gesetzt, failed
