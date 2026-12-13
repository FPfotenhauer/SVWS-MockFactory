"""
Personalabschnittsdaten der Lehrkräfte für jeden Schuljahresabschnitt der Datenbank:
Rechtsverhältnis, Beschäftigungsart, Einsatzstatus, Stammschule, Pflichtstundensoll
sowie Anrechnungs-, Mehr- und Minderleistungsstunden. Stammschule ist die eigene Schule,
außer bei abgeordneten Lehrkräften (Einsatzstatus B).

Mit "zeitraum" kommen einige Lehrkräfte erst später an die Schule. Ihr Zugangsjahr
wird in .lehrer_cache.json vermerkt (zugangsjahr); Klassenleitungen und Unterricht
richten sich danach.
"""

import json
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from populate_classes import target_sections
from schuldatei import eigene_schule_eintrag
from testschule import _connect

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 30
RAND = random.Random()
BASE_DIR = Path(__file__).parent
LEHRER_CACHE = BASE_DIR / '.lehrer_cache.json'

# Anteil der Lehrkräfte, die erst im Lauf der Historie dazukommen
ANTEIL_SPAETER_ZUGANG = 0.2
ALTER_BERUFSEINSTIEG = 27

# Anrechnungsgrund (Schlüssel) → (Stunden, ab wie vielen Lehrkräften)
SONDERAUFGABEN = {
    '937': (2, 1),   # Digitalisierungsbeauftragte/-r
    '900': (2, 1),   # Ausbildungsbeauftragte/-r
    '610': (2, 10),  # Personalrat
    '530': (1, 10),  # SV-Verbindungslehrer/-in, Beratungslehrer/-in
}


def _katalog(allinone: dict, name: str, schuljahr: int) -> Dict[str, dict]:
    """Die im Schuljahr gültigen Einträge eines Katalogs als {schluessel: eintrag}."""
    result = {}
    for eintrag in allinone[name]['daten']:
        for h in eintrag['historie']:
            if (h.get('gueltigVon') or 0) <= schuljahr <= (h.get('gueltigBis') or 9999):
                result[h['schluessel']] = h
    return result


def pflichtstunden_vollzeit(allinone: dict, schulform: str, schuljahr: int) -> float:
    for schluessel, eintrag in _katalog(allinone, 'LehrerPflichtstundensollVollzeit', schuljahr).items():
        if any(z['schulform'] == schulform for z in eintrag['zulaessig']):
            return float(schluessel)
    return 25.5


def waehle_zugaenge(lehrer_list: List[dict], jahre: List[int], rand: random.Random = RAND) -> Dict[int, int]:
    """
    {Lehrer-ID: Zugangsjahr} der Lehrkräfte, die nach Beginn der Historie dazukommen, die
    jüngsten zuerst. Jedes Fach behält mindestens eine Lehrkraft, die von Anfang an da ist.
    """
    if len(jahre) < 2:
        return {}
    anzahl = round(len(lehrer_list) * ANTEIL_SPAETER_ZUGANG)
    vertreten: Dict[str, int] = {}
    for lehrer in lehrer_list:
        for fach in lehrer.get('faecher') or []:
            vertreten[fach] = vertreten.get(fach, 0) + 1

    result: Dict[int, int] = {}
    juengste = sorted(lehrer_list, key=lambda l: (l['geburtsdatum'][:4], rand.random()), reverse=True)
    for lehrer in juengste:
        if len(result) >= anzahl:
            break
        faecher = lehrer.get('faecher') or []
        if any(vertreten[f] < 2 for f in faecher):
            continue
        for fach in faecher:
            vertreten[fach] -= 1
        fruehestens = int(lehrer['geburtsdatum'][:4]) + ALTER_BERUFSEINSTIEG
        moeglich = [j for j in jahre[1:] if j >= fruehestens] or jahre[-1:]
        result[lehrer['id']] = rand.choice(moeglich)
    return result


def _profil_lehrkraft(lehrer: dict, rand: random.Random) -> dict:
    """Merkmale, die über die Abschnitte gleich bleiben."""
    beschaeftigung = rand.random()
    teilzeit = rand.random() < (0.45 if lehrer['geschlecht'] == 4 else 0.2)
    einsatz = rand.random()
    return {
        'beamte': beschaeftigung < 0.75,
        'befristet': beschaeftigung >= 0.95,
        'anteil': rand.uniform(0.5, 0.85) if teilzeit else 1.0,
        # nur hier tätig / auch an anderen Schulen / abgeordnet von einer anderen Schule
        'einsatzstatus': 'B' if einsatz < 0.05 else 'A' if einsatz < 0.10 else '*',
        'schwerbehindert': rand.random() < 0.05,
        'aufgaben': [],
    }


def _verteile_aufgaben(profile: Dict[int, dict], stamm_ids: List[int], rand: random.Random) -> None:
    for grund, (stunden, ab) in SONDERAUFGABEN.items():
        if len(profile) >= ab and stamm_ids:
            profile[rand.choice(stamm_ids)]['aufgaben'].append((grund, stunden))
    for lehrer_id in rand.sample(stamm_ids, round(len(stamm_ids) * 0.15)):
        profile[lehrer_id]['aufgaben'].append(('500', rand.choice([1, 2])))


def _abschnittsdaten(profil: dict, lehrer: dict, schuljahr: int, vollzeit: float,
                     allinone: dict, schulform: str) -> Tuple[dict, List[Tuple[str, int, float]]]:
    """(Felder des Abschnitts, [(Art, Katalog-ID, Stunden)]) einer Lehrkraft im Schuljahr."""
    alter = schuljahr - int(lehrer['geburtsdatum'][:4])
    if profil['beamte']:
        probe = alter < 35 and schuljahr - lehrer.get('zugangsjahr', schuljahr - 2) < 2
        rechtsverhaeltnis = 'P' if probe else 'L'
    else:
        rechtsverhaeltnis = 'B' if profil['befristet'] else 'U'
    soll = round(vollzeit * profil['anteil'] * 2) / 2
    ids = {
        'idRechtsverhaeltnis': _katalog(allinone, 'LehrerRechtsverhaeltnis', schuljahr)[rechtsverhaeltnis]['id'],
        'idBeschaeftigungsart': _katalog(allinone, 'LehrerBeschaeftigungsart', schuljahr)[
            'V' if profil['anteil'] == 1.0 else 'T']['id'],
        'idEinsatzstatus': _katalog(allinone, 'LehrerEinsatzstatus', schuljahr)[profil['einsatzstatus']]['id'],
        'pflichtstundensoll': soll,
    }

    minder = []
    if alter >= 55:
        minder.append(('200', (3 if alter >= 60 else 1) * (1.0 if profil['anteil'] == 1.0 else 0.5)))
    if profil['schwerbehindert']:
        minder.append(('210', 2))
    if RAND.random() < 0.02:
        minder.append(('260', 4))  # Wiedereingliederung
    mehr = [('110', RAND.choice([1, 2]))] if profil['anteil'] == 1.0 and RAND.random() < 0.05 else []

    stunden = []
    for art, katalog, eintraege in (
            ('anrechnungen', 'LehrerAnrechnungsgrund', profil['aufgaben']),
            ('mehrleistungen', 'LehrerMehrleistungsarten', mehr),
            ('minderleistung', 'LehrerMinderleistungsarten', minder)):
        gueltig = _katalog(allinone, katalog, schuljahr)
        for schluessel, anzahl in eintraege:
            eintrag = gueltig.get(schluessel)
            if eintrag and schulform in eintrag.get('schulformen', [schulform]):
                stunden.append((art, eintrag['id'], anzahl))
    return ids, stunden


def _eigene_schule_anlegen(config, session, base_url: str, stammdaten: dict) -> bool:
    """
    Nimmt die eigene Schule in den Katalog "Schulen" auf. Testschulnummern (59xxxx) lehnt
    die API dort ab; dann wird der Eintrag direkt in die Tabelle K_Schule geschrieben.
    """
    eintrag = eigene_schule_eintrag(stammdaten)
    resp = session.post(f'{base_url}/schule/schulen/create', json=eintrag, timeout=TIMEOUT)
    if resp.status_code in (200, 201):
        return True
    spalten = {
        'SchulNr': eintrag['schulnummerStatistik'], 'SchulNr_SIM': eintrag['schulnummerStatistik'],
        'Name': eintrag['name'], 'KurzBez': eintrag['kurzbezeichnung'], 'SchulformKrz': stammdaten.get('schulform'),
        'Strassenname': eintrag['strassenname'], 'HausNr': eintrag['hausnummer'], 'PLZ': eintrag['plz'],
        'Ort': eintrag['ort'], 'Telefon': eintrag['telefon'], 'Email': eintrag['email'], 'Sortierung': 1,
    }
    try:
        verbindung = _connect(config)
        try:
            with verbindung.cursor() as cursor:
                cursor.execute(f"INSERT INTO K_Schule ({', '.join(spalten)}) "
                               f"VALUES ({', '.join(['%s'] * len(spalten))})", list(spalten.values()))
            verbindung.commit()
        finally:
            verbindung.close()
    except Exception as exc:  # ohne MariaDB-Zugang bleibt die Stammschule leer
        print(f'❌ Eigene Schule nicht im Katalog (API: HTTP {resp.status_code}; Datenbank: {exc})')
        return False
    return True


def populate_lehrer_abschnittsdaten(config) -> Tuple[int, int]:
    """Returns: (angelegte oder ergänzte Abschnittsdaten, fehlgeschlagene Anfragen)"""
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

    def get(pfad):
        resp = session.get(f'{base_url}/{pfad}', timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    try:
        stammdaten = get('schule/stammdaten')
        abschnitte = target_sections(config, stammdaten)
        eigene = str(stammdaten.get('schulNr'))
        schulen = get('schule/schulen')
        # Der Server nimmt als Stammschule nur Schulen aus dem Katalog "Schulen"
        im_katalog = (any(s.get('schulnummerStatistik') == eigene for s in schulen)
                      or _eigene_schule_anlegen(config, session, base_url, stammdaten))
        # Vorbelegte Sonderfälle (98xxxx) tragen intern eine andere Nummer und werden abgelehnt
        andere_schulen = [s['schulnummerStatistik'] for s in schulen
                          if str(s.get('schulnummerStatistik') or '').startswith('1')
                          and s['schulnummerStatistik'] != eigene]
    except (requests.exceptions.RequestException, ValueError) as exc:
        print(f'❌ {exc}')
        return 0, 1
    schulform = (stammdaten.get('schulform') or 'GY').upper()
    jahre = sorted({a['schuljahr'] for a in abschnitte})

    # Nur beim ersten Lauf wählen, sonst bekämen weitere Lehrkräfte ein späteres Zugangsjahr
    zugaenge = {} if any('zugangsjahr' in l for l in lehrer_list) else waehle_zugaenge(lehrer_list, jahre)
    fehler: List[str] = []
    for lehrer in lehrer_list:
        jahr = zugaenge.get(lehrer['id'], lehrer.get('zugangsjahr'))
        if jahr is None:
            continue
        lehrer['zugangsjahr'] = jahr
        lehrer['zugangsdatum'] = f'{jahr}-08-01'
        resp = session.patch(f"{base_url}/lehrer/{lehrer['id']}/personaldaten",
                             json={'zugangsdatum': lehrer['zugangsdatum']}, timeout=TIMEOUT)
        if resp.status_code not in (200, 204):
            fehler.append(f"{lehrer['kuerzel']}: Zugangsdatum HTTP {resp.status_code} {resp.text[:150]}")
    LEHRER_CACHE.write_text(json.dumps(lehrer_list, indent=2, ensure_ascii=False), encoding='utf-8')

    profile = {l['id']: _profil_lehrkraft(l, RAND) for l in lehrer_list}
    _verteile_aufgaben(profile, [l['id'] for l in lehrer_list if 'zugangsjahr' not in l], RAND)
    stammschulen = {
        i: RAND.choice(andere_schulen) for i, p in profile.items() if p['einsatzstatus'] == 'B' and andere_schulen
    }

    angelegt = 0
    print(f'\nPersonalabschnittsdaten für {len(lehrer_list)} Lehrkräfte in {len(abschnitte)} Abschnitt(en)...')
    for lehrer in lehrer_list:
        lehrer_id = lehrer['id']
        profil = profile[lehrer_id]
        try:
            vorhanden = {a['idSchuljahresabschnitt']: a
                         for a in get(f'lehrer/{lehrer_id}/personaldaten').get('abschnittsdaten') or []}
        except requests.exceptions.RequestException as exc:
            fehler.append(f"{lehrer['kuerzel']}: {exc}")
            continue

        neu = 0
        for abschnitt in abschnitte:
            if abschnitt['schuljahr'] < lehrer.get('zugangsjahr', 0):
                continue
            eintrag = vorhanden.get(abschnitt['id'])
            url = f'{base_url}/lehrer/personalabschnittsdaten'
            if eintrag and eintrag.get('idRechtsverhaeltnis'):
                # Bei früher angelegten Daten nur die fehlende Stammschule nachtragen
                if im_katalog and not eintrag.get('stammschulnummer'):
                    resp = session.patch(f"{url}/{eintrag['id']}", json={'stammschulnummer': eigene}, timeout=TIMEOUT)
                    if resp.status_code in (200, 204):
                        neu += 1
                    else:
                        fehler.append(f"{lehrer['kuerzel']}: Stammschule HTTP {resp.status_code} {resp.text[:150]}")
                continue
            vollzeit = pflichtstunden_vollzeit(allinone, schulform, abschnitt['schuljahr'])
            felder, stunden = _abschnittsdaten(
                profil, lehrer, abschnitt['schuljahr'], vollzeit, allinone, schulform)
            if lehrer_id in stammschulen:
                felder['stammschulnummer'] = stammschulen[lehrer_id]
            elif im_katalog:
                felder['stammschulnummer'] = eigene

            try:
                if eintrag:
                    resp = session.patch(f"{url}/{eintrag['id']}", json=felder, timeout=TIMEOUT)
                else:
                    resp = session.post(url, json={'idLehrer': lehrer_id,
                                                   'idSchuljahresabschnitt': abschnitt['id'], **felder},
                                        timeout=TIMEOUT)
                if resp.status_code not in (200, 201, 204):
                    fehler.append(f"{lehrer['kuerzel']} {abschnitt['schuljahr']}/{abschnitt['abschnitt']}: "
                                  f'HTTP {resp.status_code} {resp.text[:150]}')
                    continue
                id_daten = eintrag['id'] if eintrag else resp.json()['id']
                neu += 1
                for art, id_grund, anzahl in stunden:
                    einzel = {'anrechnungen': 'anrechnung', 'mehrleistungen': 'mehrleistung'}.get(art, art)
                    resp = session.post(f'{url}/{einzel}/add', json={
                        'idAbschnittsdaten': id_daten, 'idGrund': id_grund, 'anzahl': anzahl}, timeout=TIMEOUT)
                    if resp.status_code not in (200, 201):
                        fehler.append(f"{lehrer['kuerzel']}: {einzel} HTTP {resp.status_code} {resp.text[:150]}")
            except requests.exceptions.RequestException as exc:
                fehler.append(f"{lehrer['kuerzel']}: {exc}")

        angelegt += neu
        zugang = f", Zugang {lehrer['zugangsjahr']}" if 'zugangsjahr' in lehrer else ''
        print(f"✓ {lehrer['kuerzel']} {lehrer['nachname']}: {neu} Abschnitte{zugang}")

    for f in fehler[:10]:
        print(f'❌ {f}')
    print(f'\nErgebnis: {angelegt} Abschnittsdaten, {len(fehler)} Fehler')
    return angelegt, len(fehler)


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_lehrer_abschnittsdaten(json.load(fh))
