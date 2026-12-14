"""
Lehrämter, Lehrbefähigungen, Fachrichtungen und Unterrichtsfächer der Lehrkräfte.

Die Fächer der Stundentafel (nach ASD-Kürzel) werden nach ihrem Stundenanteil auf die Lehrkräfte verteilt,
sodass jedes Fach mindestens einmal vertreten ist. Die Fächer werden in
.lehrer_cache.json vermerkt, die Leistungsdaten ordnen den Unterricht danach zu.
"""

import json
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from klassendaten import schulprofil
from kursunterricht import (
    RELIGION_STUNDEN, WAHLPFLICHT, WAHLPFLICHT_STUNDEN, religionsfaecher)
from oberstufe import (
    NEUE_SPRACHE, SCHULFORMEN, beginn_zweite_sprache, ensure_neue_sprache, mit_zweiter_sprache)
from populate_schueler_leistungsdaten import (
    _asd, _collect_fachschluessel, _ensure_faecher, _get_stundentafel_for_schulform, _load_stundentafeln)

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 30
RAND = random.Random()
BASE_DIR = Path(__file__).parent
LEHRER_CACHE = BASE_DIR / '.lehrer_cache.json'

# Lehramt je Schulform als (Schlüssel im Katalog LehrerLehramt, Gewicht)
LEHRAEMTER = {
    'G': [('04', 1)],
    'PS': [('04', 1), ('18', 1)],
    'V': [('04', 1), ('18', 1)],
    'H': [('18', 1)],
    'R': [('18', 1)],
    'SK': [('18', 3), ('27', 1)],
    'GM': [('18', 3), ('27', 1)],
    'GE': [('27', 11), ('18', 9)],
    'GY': [('27', 1)],
    'SG': [('27', 2), ('08', 1)],
    'HI': [('04', 1), ('27', 2)],
    'FW': [('04', 1), ('27', 2)],
    'WB': [('27', 1)],
    'BK': [('35', 1)],
    'SB': [('35', 1)],
}
LEHRAMT_SONDERPAEDAGOGIK = '08'
# Nur Sonderpädagogen; SG hat wegen der Oberstufe auch Lehrkräfte mit Lehramt GY/GE
FOERDERSCHULEN = {'S', 'SR', 'KS', 'WF'}
# Allgemeine Schulen mit Gemeinsamem Lernen haben auch Sonderpädagogen
MIT_SONDERPAEDAGOGEN = {'G', 'H', 'R', 'GE', 'SK', 'GM', 'PS'}

SEK1 = {'H', 'R', 'SK', 'GM', 'PS', 'V', 'GE', 'GY', 'FW', 'SG', 'HI'}
SEK2 = {'GE', 'GY', 'FW', 'BK', 'SB', 'WB', 'SG', 'HI'}
LEHRAEMTER_SEK2 = {'27', '35'}
LEHRAMT_GY_GE = '27'

# Förderschwerpunkt (Statistik) → Fachrichtung des Lehramts Sonderpädagogische Förderung
FACHRICHTUNG_JE_FOERDERSCHWERPUNKT = {
    'GB': 'GG', 'GH': 'HK', 'SG': 'HK', 'KB': 'KM', 'LB': 'LE', 'SB': 'SQ', 'BL': 'SE', 'SH': 'SE',
}
# Gewicht der Oberstufenfächer bei der Verteilung (Stunden je Jahrgang EF, Q1, Q2)
OBERSTUFE_STUNDEN = {
    'D': 3, 'E': 3, 'M': 3, 'SP': 2, 'SW': 2, 'PL': 2, 'PA': 2, 'ER': 2, 'KR': 2, 'IF': 2,
    'F': 2, 'L': 2, 'S': 2, 'GE': 2, 'EK': 2, 'BI': 2, 'CH': 1, 'PH': 1, 'KU': 1, 'MU': 1,
}

# Fächer ohne gleichnamige Lehrbefähigung
ERSATZ_LEHRBEFAEHIGUNG = {'GL': ('GE', 'EK', 'SW')}

# Katalog-IDs der Anerkennungsgründe: Staatsprüfung bzw. erworben durch LABG/OVP
ANERKENNUNG_LEHRAMT = 1
ANERKENNUNG_LEHRBEFAEHIGUNG = 1
ANERKENNUNG_FACHRICHTUNG = 4


def _katalog(allinone: dict, name: str) -> Dict[str, int]:
    """Katalog aus allinone.json als {schluessel: id}."""
    result = {}
    for eintrag in allinone[name]['daten']:
        aktuell = eintrag['historie'][-1]
        result[aktuell['schluessel']] = aktuell['id']
    return result


def verteile_faecher(stundentafel: dict, anzahl: int, rand: random.Random = RAND) -> Tuple[List[List[str]], int]:
    """
    Verteilt die Fächer der Stundentafel auf `anzahl` Lehrkräfte, je zwei Fächer.
    Reichen die Plätze nicht für alle Fächer, bekommen einzelne Lehrkräfte mehr.

    Returns: (Fächer je Lehrkraft, Anzahl der Lehrkräfte mit mehr als zwei Fächern)
    """
    stunden: Dict[str, int] = {}
    for faecher in stundentafel.values():
        for fach in faecher:
            stunden[_asd(fach)] = stunden.get(_asd(fach), 0) + fach['wochenstunden']
    if not stunden or anzahl <= 0:
        return [[] for _ in range(max(anzahl, 0))], 0

    # Jedes Fach einmal, die übrigen Plätze nach dem Verhältnis Stunden zu Lehrkräften
    plaetze = {f: 1 for f in stunden}
    while sum(plaetze.values()) < 2 * anzahl:
        kandidaten = [f for f in stunden if plaetze[f] < anzahl]
        if not kandidaten:
            break
        plaetze[max(kandidaten, key=lambda f: stunden[f] / plaetze[f])] += 1

    verteilung: List[List[str]] = [[] for _ in range(anzahl)]
    reihenfolge = list(range(anzahl))
    rand.shuffle(reihenfolge)
    # Häufige Fächer zuerst, immer an die Lehrkraft mit den wenigsten Fächern
    for fach, n in sorted(plaetze.items(), key=lambda p: (-p[1], p[0])):
        for _ in range(n):
            frei = [i for i in reihenfolge if fach not in verteilung[i]]
            verteilung[min(frei, key=lambda i: len(verteilung[i]))].append(fach)
    return verteilung, sum(1 for f in verteilung if len(f) > 2)


def _lehramt_schluessel(schulform: str, anzahl: int) -> List[str]:
    """Lehramt je Lehrkraft, inklusive Sonderpädagogen."""
    if schulform in FOERDERSCHULEN:
        return [LEHRAMT_SONDERPAEDAGOGIK] * anzahl
    auswahl = LEHRAEMTER.get(schulform, [('27', 1)])
    result = RAND.choices([s for s, _ in auswahl], weights=[g for _, g in auswahl], k=anzahl)
    if schulform in MIT_SONDERPAEDAGOGEN and anzahl >= 8:
        for i in RAND.sample(range(anzahl), max(1, round(anzahl * 0.07))):
            result[i] = LEHRAMT_SONDERPAEDAGOGIK
    return result


def sek2_sicherstellen(verteilung: List[List[str]], lehraemter: List[str], faecher_sek2) -> List[str]:
    """
    Passt die Lehrämter so an, dass jedes Oberstufenfach mindestens eine Lehrkraft mit
    Sek-II-Befähigung hat. Die Sonderpädagogen bleiben; haben nur sie ein Fach, bekommt
    es zusätzlich eine Sek-II-Lehrkraft (`verteilung` wird dabei ergänzt).

    Args:
        verteilung: Fächer je Lehrkraft
        lehraemter: Lehramt je Lehrkraft, in gleicher Reihenfolge
    """
    result = list(lehraemter)
    offen = set(faecher_sek2) & {f for faecher in verteilung for f in faecher}
    for faecher, lehramt in zip(verteilung, result):
        if lehramt in LEHRAEMTER_SEK2:
            offen -= set(faecher)

    def nutzen(i):
        return len(offen & set(verteilung[i]))

    # Möglichst wenige Lehrämter ändern: immer die Lehrkraft mit den meisten offenen Fächern
    while offen:
        kandidaten = [i for i, l in enumerate(result)
                      if l not in LEHRAEMTER_SEK2 and l != LEHRAMT_SONDERPAEDAGOGIK and nutzen(i)]
        if not kandidaten:
            break
        i = max(kandidaten, key=nutzen)
        result[i] = LEHRAMT_GY_GE
        offen -= set(verteilung[i])

    # Fächer, die nur Sonderpädagogen haben: zusätzlich an die Sek-II-Lehrkraft mit den wenigsten Fächern
    sek2 = [i for i, l in enumerate(result) if l in LEHRAEMTER_SEK2]
    for fach in sorted(offen) if sek2 else []:
        verteilung[min(sek2, key=lambda i: len(verteilung[i]))].append(fach)
    return result


def _post(session: requests.Session, url: str, payload) -> Tuple[Optional[object], Optional[str]]:
    try:
        resp = session.post(url, json=payload, timeout=TIMEOUT)
    except requests.exceptions.RequestException as exc:
        return None, str(exc)
    if resp.status_code not in (200, 201):
        return None, f'HTTP {resp.status_code} {resp.text[:150]}'
    return resp.json(), None


def populate_lehrer_qualifikation(config) -> Tuple[int, int]:
    """Returns: (Lehrkräfte mit neuen Daten, fehlgeschlagene Anfragen)"""
    if not LEHRER_CACHE.exists():
        print('❌ .lehrer_cache.json nicht gefunden. Bitte zuerst --populate-lehrer ausführen.')
        return 0, 1
    lehrer_list = json.loads(LEHRER_CACHE.read_text(encoding='utf-8'))
    allinone = json.loads((BASE_DIR / 'katalogdaten' / 'allinone.json').read_text(encoding='utf-8'))

    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    try:
        resp = session.get(f'{base_url}/schule/stammdaten', timeout=TIMEOUT)
        resp.raise_for_status()
        stammdaten = resp.json()
        schulform = (stammdaten.get('schulform') or 'GY').upper()
        profil = schulprofil(stammdaten)
        tafel = _get_stundentafel_for_schulform(_load_stundentafeln(), schulform)
        if schulform in SCHULFORMEN:
            jahrgaenge_sek1 = mit_zweiter_sprache(tafel['jahrgaenge'], beginn_zweite_sprache(profil.gliederung))
            oberstufe = [{'schluessel': s, 'wochenstunden': n, 'text': s} for s, n in OBERSTUFE_STUNDEN.items()]
            tafel = {'jahrgaenge': {**jahrgaenge_sek1, 'EF': oberstufe, 'Q1': oberstufe, 'Q2': oberstufe}}
            id_neue_sprache = ensure_neue_sprache(base_url, session)
        else:
            id_neue_sprache = None
        # Religion steht in keiner Stundentafel, sie wird in Kursen unterrichtet (kursunterricht.py)
        religion = [{'schluessel': k, 'wochenstunden': RELIGION_STUNDEN * 3, 'text': v}
                    for k, v in religionsfaecher(schulform).items()]
        wahlpflicht = [{'schluessel': f[0], 'wochenstunden': WAHLPFLICHT_STUNDEN * 2, 'text': f[1]}
                       for f in WAHLPFLICHT.get(schulform, [])]
        tafel = {'jahrgaenge': {**tafel['jahrgaenge'], 'RELIGION': religion, 'WAHLPFLICHT': wahlpflicht}}
        faecher_db = _ensure_faecher(base_url, session, _collect_fachschluessel(tafel))
    except requests.exceptions.RequestException as exc:
        print(f'❌ Server nicht erreichbar: {exc}')
        return 0, 1

    jahrgaenge = {
        jg: [f for f in faecher if f['schluessel'] in faecher_db]
        for jg, faecher in tafel['jahrgaenge'].items()
    }
    # ASD-Kürzel → Fächer der Schule, z.B. D → Lesen, Sprachgebrauch, Rechtschreibung
    ids_je_asd: Dict[str, set] = {}
    for faecher in jahrgaenge.values():
        for f in faecher:
            ids_je_asd.setdefault(_asd(f), set()).add(faecher_db[f['schluessel']])
    # Wer eine Sprache unterrichtet, unterrichtet sie auch neu einsetzend
    if id_neue_sprache and NEUE_SPRACHE[2] in ids_je_asd:
        ids_je_asd[NEUE_SPRACHE[2]].add(id_neue_sprache)
    verteilung, ueberlast = verteile_faecher(jahrgaenge, len(lehrer_list))
    if ueberlast:
        print(f'⚠️  {len(lehrer_list)} Lehrkräfte reichen nicht für alle Fächer: '
              f'{ueberlast} bekommen mehr als zwei Fächer (anzahllehrer erhöhen).')

    lehramt_ids = _katalog(allinone, 'LehrerLehramt')
    befaehigung_ids = _katalog(allinone, 'LehrerLehrbefaehigung')
    fachrichtung_ids = _katalog(allinone, 'LehrerFachrichtung')
    schul_fachrichtungen = sorted({
        FACHRICHTUNG_JE_FOERDERSCHWERPUNKT[f] for f in profil.foerderschwerpunkte
        if f in FACHRICHTUNG_JE_FOERDERSCHWERPUNKT
    }) or ['LE', 'SQ']

    url = f'{base_url}/lehrer/personaldaten'
    ergaenzt = 0
    fehler: List[str] = []

    lehraemter = _lehramt_schluessel(schulform, len(lehrer_list))
    if schulform in SCHULFORMEN:
        lehraemter = sek2_sicherstellen(verteilung, lehraemter, OBERSTUFE_STUNDEN)

    for lehrer, lehramt, faecher in zip(lehrer_list, lehraemter, verteilung):
        name = f"{lehrer['kuerzel']} {lehrer['nachname']}"
        try:
            resp = session.get(f"{base_url}/lehrer/{lehrer['id']}/personaldaten", timeout=TIMEOUT)
            resp.raise_for_status()
            if resp.json().get('lehraemter'):
                print(f'↷ {name}: Lehramt bereits vorhanden')
                continue
        except requests.exceptions.RequestException as exc:
            fehler.append(f'{name}: {exc}')
            continue

        eintrag, err = _post(session, f'{url}/lehramt', {
            'idLehrer': lehrer['id'],
            'idKatalogLehramt': lehramt_ids[lehramt],
            'idAnerkennungsgrund': ANERKENNUNG_LEHRAMT,
        })
        if err:
            fehler.append(f'{name}: Lehramt {err}')
            continue

        befaehigungen = []
        for fach in faecher:
            moeglich = ERSATZ_LEHRBEFAEHIGUNG.get(fach, (fach,))
            moeglich = [b for b in moeglich if b in befaehigung_ids]
            if moeglich and not set(moeglich) & set(befaehigungen):
                befaehigungen.append(RAND.choice(moeglich))
        for befaehigung in befaehigungen:
            _, err = _post(session, f'{url}/lehramt/lehrbefaehigung', {
                'idLehramt': eintrag['id'],
                'idLehrbefaehigung': befaehigung_ids[befaehigung],
                'idAnerkennungsgrund': ANERKENNUNG_LEHRBEFAEHIGUNG,
            })
            if err:
                fehler.append(f'{name}: Lehrbefähigung {befaehigung} {err}')

        fachrichtungen = []
        if lehramt == LEHRAMT_SONDERPAEDAGOGIK:
            # Zwei Fachrichtungen, bevorzugt die Förderschwerpunkte der Schule
            fachrichtungen = RAND.sample(schul_fachrichtungen, min(2, len(schul_fachrichtungen)))
            if len(fachrichtungen) < 2:
                fachrichtungen.append(RAND.choice([f for f in ('LE', 'SQ', 'KM') if f not in fachrichtungen]))
        for fachrichtung in fachrichtungen:
            _, err = _post(session, f'{url}/lehramt/fachrichtungen', {
                'idLehramt': eintrag['id'],
                'idFachrichtung': fachrichtung_ids[fachrichtung],
                'idAnerkennungsgrund': ANERKENNUNG_FACHRICHTUNG,
            })
            if err:
                fehler.append(f'{name}: Fachrichtung {fachrichtung} {err}')

        unterricht = [{
            'idLehrer': lehrer['id'],
            'idFach': id_fach,
            'istSek1': schulform in SEK1,
            # Sonderpädagogen an GE haben keine Sek-II-Befähigung
            'istSek2': schulform in SEK2 and lehramt in LEHRAEMTER_SEK2,
        } for fach in faecher for id_fach in sorted(ids_je_asd[fach])]
        if unterricht:
            _, err = _post(session, f'{url}/unterrichtsfaecher', unterricht)
            if err:
                fehler.append(f'{name}: Unterrichtsfächer {err}')
                faecher = []

        lehrer['faecher'] = faecher
        lehrer['lehramt'] = lehramt
        ergaenzt += 1
        zusatz = f", Fachrichtungen {'/'.join(fachrichtungen)}" if fachrichtungen else ''
        print(f"✓ {name}: Lehramt {lehramt}, Fächer {', '.join(faecher)}{zusatz}")

    LEHRER_CACHE.write_text(json.dumps(lehrer_list, indent=2, ensure_ascii=False), encoding='utf-8')
    for f in fehler[:10]:
        print(f'❌ {f}')
    print(f'\nErgebnis: {ergaenzt} Lehrkräfte ergänzt, {len(fehler)} Fehler')
    return ergaenzt, len(fehler)


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_lehrer_qualifikation(json.load(fh))
