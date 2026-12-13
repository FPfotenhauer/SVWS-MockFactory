"""
Schulleitung, stellvertretende Schulleitung, schulinterne Funktionen und zur Schulform
passende Amtsbezeichnungen. Baut auf den Personalabschnittsdaten auf: Rechtsverhältnis
und Anrechnungsstunden bestimmen, wer was übernimmt.
"""

import json
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from zeitraum import beginn_historie

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 30
RAND = random.Random()
BASE_DIR = Path(__file__).parent
LEHRER_CACHE = BASE_DIR / '.lehrer_cache.json'

WEIBLICH = 4
# Katalog-IDs LehrerLeitungsfunktion
SCHULLEITUNG = 1
STELLVERTRETUNG = 2
ANRECHNUNG_SCHULLEITUNG = '510'
BEAMTE = {'L', 'P'}

# (männlich, weiblich) für Schulleitung und Stellvertretung
AEMTER_LEITUNG = {
    'G': (('Rektor', 'Rektorin'), ('Konrektor', 'Konrektorin')),
    'GY': (('OStD', "OStD'"), ('StD', "StD'")),
    'GE': (('Ltd. Gesamtschuldirektor', 'Ltd. Gesamtschuldirektorin'), ('Direktorstellvertreter', 'Direktorstellvertreterin')),
    'S': (('Sonderschulrektor', 'Sonderschulrektorin'), ('Sonderschulkonrektor', 'Sonderschulkonrektorin')),
}
LEITUNG_WIE = {
    'H': 'G', 'R': 'G', 'V': 'G', 'PS': 'G', 'SK': 'G', 'GM': 'G', 'BK': 'GY', 'SB': 'GY',
    'WB': 'GY', 'FW': 'GY', 'SG': 'S', 'SR': 'S', 'KS': 'S', 'WF': 'S',
}
# Anrechnungsstunden der Leitung (Schulleitung, Stellvertretung)
PAUSCHALE = {'G': (9, 4), 'GY': (14, 9), 'GE': (16, 11), 'S': (10, 5)}

LEHRAMT_GYMNASIAL = {'27', '35'}
LEHRAMT_SONDERPAEDAGOGIK = '08'

# Schulinterne Funktion → Anrechnungsgrund, dessen Träger sie übernimmt
FUNKTION_ZU_ANRECHNUNG = {
    'Digitalisierungsbeauftragte/r': '937',
    'Ausbildungsbeauftragte/r': '900',
    'SV-Verbindungslehrkraft': '530',
}
FACHVORSITZE = {'Deutsch': 'D', 'Mathematik': 'M', 'Englisch': 'E'}


def amtsbezeichnung(schulform: str, lehrer: dict, rechtsverhaeltnis: str, rand: random.Random = RAND) -> str:
    """Amtsbezeichnung ohne Leitungsamt."""
    weiblich = lehrer['geschlecht'] == WEIBLICH
    lehrkraft = 'Lehrerin' if weiblich else 'Lehrer'
    if rechtsverhaeltnis not in BEAMTE:
        return lehrkraft
    if lehrer.get('lehramt') == LEHRAMT_SONDERPAEDAGOGIK:
        return 'Sonderschullehrerin' if weiblich else 'Sonderschullehrer'
    if lehrer.get('lehramt') in LEHRAMT_GYMNASIAL:
        stufen = ["StR'", "OStR'", "StD'"] if weiblich else ['StR', 'OStR', 'StD']
        if rechtsverhaeltnis == 'P':
            return stufen[0]
        return rand.choices(stufen, weights=[60, 34, 6])[0]
    return lehrkraft


def _leitungsamt(schulform: str, lehrer: dict, stellvertretung: bool) -> str:
    aemter = AEMTER_LEITUNG[LEITUNG_WIE.get(schulform, schulform if schulform in AEMTER_LEITUNG else 'GY')]
    return aemter[int(stellvertretung)][int(lehrer['geschlecht'] == WEIBLICH)]


def waehle_leitung(kandidaten: List[dict], schulform: str, rand: random.Random = RAND) -> List[dict]:
    """
    Schulleitung und Stellvertretung: von Beginn an da, möglichst Beamte auf Lebenszeit in
    Vollzeit mit dem Lehramt der Schulform, unter diesen die Lebensälteren.
    """
    foerderschule = LEITUNG_WIE.get(schulform, schulform) == 'S'

    def rang(lehrer):
        return (
            'zugangsjahr' not in lehrer,
            lehrer.get('rechtsverhaeltnis') == 'L',
            foerderschule or lehrer.get('lehramt') != LEHRAMT_SONDERPAEDAGOGIK,
            lehrer.get('vollzeit', False),
            int(lehrer['geburtsdatum'][:4]) <= 1985,
            rand.random(),
        )

    return sorted(kandidaten, key=rang, reverse=True)[:2]


def populate_lehrer_funktionen(config) -> Tuple[int, int]:
    """Returns: (vergebene Funktionen samt Leitung, fehlgeschlagene Anfragen)"""
    if not LEHRER_CACHE.exists():
        print('❌ .lehrer_cache.json nicht gefunden. Bitte zuerst --populate-lehrer ausführen.')
        return 0, 1
    lehrer_list = json.loads(LEHRER_CACHE.read_text(encoding='utf-8'))
    allinone = json.loads((BASE_DIR / 'katalogdaten' / 'allinone.json').read_text(encoding='utf-8'))
    # Katalog-ID → Schlüssel, über alle Jahre
    schluessel = {
        name: {h['id']: h['schluessel'] for e in allinone[name]['daten'] for h in e['historie']}
        for name in ('LehrerRechtsverhaeltnis', 'LehrerBeschaeftigungsart', 'LehrerAnrechnungsgrund')
    }

    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False
    fehler: List[str] = []

    def get(pfad):
        resp = session.get(f'{base_url}/{pfad}', timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    def sende(methode, pfad, daten, was) -> Optional[requests.Response]:
        try:
            resp = session.request(methode, f'{base_url}/{pfad}', json=daten, timeout=TIMEOUT)
        except requests.exceptions.RequestException as exc:
            fehler.append(f'{was}: {exc}')
            return None
        if resp.status_code not in (200, 201, 204):
            fehler.append(f'{was}: HTTP {resp.status_code} {resp.text[:150]}')
            return None
        return resp

    try:
        if get('lehrer/schulleitung'):
            print('↷ Schulleitung ist bereits eingetragen, Funktionen bleiben unverändert')
            return 0, 0
        stammdaten = get('schule/stammdaten')
        schulform = (stammdaten.get('schulform') or 'GY').upper()
        aktuell = stammdaten['idSchuljahresabschnitt']
        daten = {l['id']: get(f"lehrer/{l['id']}/personaldaten").get('abschnittsdaten') or [] for l in lehrer_list}
        vorhandene = {f['bezeichnung']: f['id'] for f in get('schule/schulinterne-funktionen')}
    except requests.exceptions.RequestException as exc:
        print(f'❌ {exc}')
        return 0, 1

    anrechnungen: Dict[int, set] = {}
    for lehrer in lehrer_list:
        abschnitt = next((a for a in daten[lehrer['id']] if a['idSchuljahresabschnitt'] == aktuell), {})
        lehrer['rechtsverhaeltnis'] = schluessel['LehrerRechtsverhaeltnis'].get(abschnitt.get('idRechtsverhaeltnis'), 'L')
        lehrer['vollzeit'] = schluessel['LehrerBeschaeftigungsart'].get(abschnitt.get('idBeschaeftigungsart')) == 'V'
        anrechnungen[lehrer['id']] = {
            schluessel['LehrerAnrechnungsgrund'].get(a['idGrund']) for a in abschnitt.get('anrechnungen') or []}
    if not any(daten.values()):
        print('⚠️  Keine Personalabschnittsdaten (--populate-lehrer-abschnittsdaten) → keine Funktionen je Abschnitt')

    vergeben = 0
    leitung = waehle_leitung(lehrer_list, schulform)
    form = LEITUNG_WIE.get(schulform, schulform if schulform in PAUSCHALE else 'GY')
    pauschale_ids = {
        h['id'] for e in allinone['LehrerAnrechnungsgrund']['daten'] for h in e['historie']
        if h['schluessel'] == ANRECHNUNG_SCHULLEITUNG}
    beginn = beginn_historie(config)

    for stellvertretung, lehrer in enumerate(leitung):
        seit = f'{beginn.year - RAND.randint(1, 4)}-08-01'
        funktion = STELLVERTRETUNG if stellvertretung else SCHULLEITUNG
        titel = 'Stellvertretende Schulleitung' if stellvertretung else 'Schulleitung'
        if not sende('POST', 'lehrer/schulleitung', {
                'idLeitungsfunktion': funktion, 'bezeichnung': titel, 'idLehrer': lehrer['id'],
                'datumBeginnLeitungsfunktion': seit, 'datumEndeLeitungsfunktion': None}, titel):
            continue
        vergeben += 1
        lehrer['leitung'] = titel
        for abschnitt in daten[lehrer['id']]:
            if not any(a['idGrund'] in pauschale_ids for a in abschnitt.get('anrechnungen') or []):
                sende('POST', 'lehrer/personalabschnittsdaten/anrechnung/add', {
                    'idAbschnittsdaten': abschnitt['id'], 'idGrund': min(pauschale_ids),
                    'anzahl': PAUSCHALE[form][stellvertretung]}, f'Leitungspauschale {lehrer["kuerzel"]}')
        print(f"✓ {titel}: {lehrer['kuerzel']} {lehrer['nachname']}")

    for lehrer in lehrer_list:
        if lehrer.get('leitung'):
            amt = _leitungsamt(schulform, lehrer, lehrer['leitung'] != 'Schulleitung')
        else:
            amt = amtsbezeichnung(schulform, lehrer, lehrer['rechtsverhaeltnis'])
        sende('PATCH', f"lehrer/{lehrer['id']}/stammdaten", {'amtsbezeichnung': amt},
              f"Amtsbezeichnung {lehrer['kuerzel']}")

    # Schulinterne Funktionen: {Bezeichnung: [Lehrkräfte]}
    kollegium = [l for l in lehrer_list if not l.get('leitung')]
    stamm = [l for l in kollegium if 'zugangsjahr' not in l] or kollegium
    traeger: Dict[str, List[dict]] = {}
    for bezeichnung, grund in FUNKTION_ZU_ANRECHNUNG.items():
        traeger[bezeichnung] = [l for l in kollegium if grund in anrechnungen[l['id']]]
    traeger['Lehrerrat'] = RAND.sample(stamm, min(3, len(stamm)))
    traeger['Sicherheitsbeauftragte/r'] = RAND.sample(stamm, min(1, len(stamm)))
    frauen = [l for l in stamm if l['geschlecht'] == WEIBLICH]
    traeger['Ansprechperson für Gleichstellung'] = RAND.sample(frauen, min(1, len(frauen)))
    for fach, kuerzel in FACHVORSITZE.items():
        im_fach = [l for l in stamm if kuerzel in (l.get('faecher') or [])]
        traeger[f'Fachkonferenzvorsitz {fach}'] = RAND.sample(im_fach, min(1, len(im_fach)))

    for sortierung, (bezeichnung, personen) in enumerate(traeger.items(), start=1):
        if not personen:
            continue
        id_funktion = vorhandene.get(bezeichnung)
        if id_funktion is None:
            resp = sende('POST', 'schule/schulinterne-funktionen/create', {
                'bezeichnung': bezeichnung, 'istSichtbar': True, 'sortierung': sortierung}, bezeichnung)
            if resp is None:
                continue
            id_funktion = resp.json()['id']
        for lehrer in personen:
            for abschnitt in daten[lehrer['id']]:
                if any(f['idFunktion'] == id_funktion for f in abschnitt.get('funktionen') or []):
                    continue
                sende('POST', 'lehrer/funktionen', {
                    'idAbschnittsdaten': abschnitt['id'], 'idFunktion': id_funktion},
                    f"{bezeichnung} {lehrer['kuerzel']}")
            vergeben += 1
        print(f"✓ {bezeichnung}: {', '.join(l['kuerzel'] for l in personen)}")

    for lehrer in lehrer_list:
        del lehrer['rechtsverhaeltnis'], lehrer['vollzeit']
    LEHRER_CACHE.write_text(json.dumps(lehrer_list, indent=2, ensure_ascii=False), encoding='utf-8')
    for f in fehler[:10]:
        print(f'❌ {f}')
    print(f'\nErgebnis: {vergeben} Funktionen vergeben, {len(fehler)} Fehler')
    return vergeben, len(fehler)


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_lehrer_funktionen(json.load(fh))
