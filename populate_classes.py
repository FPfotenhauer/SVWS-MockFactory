"""
Populate K_Klassen with dynamically generated classes based on school form and student count.

Classes are created based on:
- anzahlschueler from config.json (divided by 25 students per class)
- schulform from /db/{schema}/schule/stammdaten
- klassenstruktur.json template for grade levels per schulform group

With "zeitraum" in config.json the classes are created for every section from the start
of the history to the target section, linked by predecessor and follow class (05a -> 06a).
"""

import json
import random
from pathlib import Path
from typing import List, Optional, Tuple

import requests
from requests.auth import HTTPBasicAuth
from urllib3.exceptions import InsecureRequestWarning
from zeitraum import lies_zeitraum
from klassendaten import Schulprofil, id_klassenart, id_organisationsform, id_schulgliederung, schulprofil

# Suppress SSL warnings for self-signed certificates
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

CLASSES_PER_STUDENT = 25
OBERSTUFE = {'EF', 'Q1', 'Q2'}
CACHE_FILE = Path(__file__).parent / '.klassen_cache.json'
HISTORY_CACHE_FILE = Path(__file__).parent / '.klassen_historie_cache.json'


def load_klassenstruktur() -> dict:
    """Load class structure template from JSON file."""
    path = Path(__file__).parent / 'katalogdaten' / 'klassenstruktur.json'
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def fetch_stammdaten(config) -> dict:
    """
    Fetch school master data including schulform and idSchuljahresabschnitt.
    
    Returns:
        dict: stammdaten with schulform, idSchuljahresabschnitt, etc.
    """
    db = config['database']
    url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/schule/stammdaten"
    auth = HTTPBasicAuth(db['username'], db['password'])
    
    resp = requests.get(url, auth=auth, verify=False, timeout=10)
    resp.raise_for_status()
    return resp.json()


def fetch_jahrgaenge(config) -> List[dict]:
    """
    Fetch all available Jahrgaenge (grade levels) from the API.
    
    Returns:
        list: List of Jahrgang objects with id, kuerzel, etc.
    """
    db = config['database']
    url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/jahrgaenge"
    auth = HTTPBasicAuth(db['username'], db['password'])
    
    resp = requests.get(url, auth=auth, verify=False, timeout=10)
    resp.raise_for_status()
    return resp.json()


def find_schulform_group(schulform: str, struktur: dict) -> dict:
    """
    Find the matching schulform group from klassenstruktur.json.
    
    Args:
        schulform: Schulform kuerzel (e.g., "G", "GY", "BK")
        struktur: Loaded klassenstruktur.json data
        
    Returns:
        dict: Matching group with jahrgaenge, or None if not found
    """
    for group in struktur.get('groups', []):
        if schulform in group.get('schulformen', []):
            return group
    return None


def generate_class_suffix(index: int) -> str:
    """
    Generate class suffix for given index.
    
    0 -> 'a', 1 -> 'b', ..., 25 -> 'z',
    26 -> 'aa', 27 -> 'ab', ..., 51 -> 'az',
    52 -> 'ba', 53 -> 'bb', ..., 77 -> 'bz',
    etc.
    
    Args:
        index: Zero-based index (0 = first class)
        
    Returns:
        str: Class suffix (e.g., 'a', 'b', 'aa', 'ab', etc.)
    """
    if index < 26:
        # Single letter: a-z
        return chr(ord('a') + index)
    else:
        # Double letter: aa-az, ba-bz, etc.
        first = chr(ord('a') + (index // 26) - 1)
        second = chr(ord('a') + (index % 26))
        return first + second


def map_jahrgang_id(kuerzel: str, jahrgaenge: List[dict]) -> int:
    """
    Map Jahrgang kuerzel to its ID from API data.
    
    Args:
        kuerzel: Jahrgang kuerzel (e.g., "01", "05", "EF")
        jahrgaenge: List of Jahrgang objects from API
        
    Returns:
        int: Jahrgang ID, or 0 if not found
    """
    for jg in jahrgaenge:
        if jg.get('kuerzel') == kuerzel:
            return jg.get('id', 0)
    return 0


def build_class_plan(schulform: str, group: dict, jahrgaenge: List[dict], anzahl_schueler: int) -> List[dict]:
    """
    The classes of one school year. Every section gets the same set of classes.

    'folge' is the kuerzel of the class the students move to in the next school year.
    """
    template = group.get('jahrgaenge', [])
    # Alle Jahrgänge bekommen gleich viele Parallelklassen, Oberstufe (EF/Q1/Q2) je eine
    per_jahrgang = max(1, int(anzahl_schueler / len(template) // CLASSES_PER_STUDENT))

    def is_single(kuerzel):
        return schulform in ['GY', 'GE', 'SG'] and kuerzel in OBERSTUFE

    def class_kuerzel(jg, index):
        if is_single(jg['kuerzel']):
            return jg['kuerzel']
        return f"{jg.get('prefix', '')}{jg['kuerzel']}{generate_class_suffix(index)}"

    plan = []
    for position, jg in enumerate(template):
        jg_id = map_jahrgang_id(jg['kuerzel'], jahrgaenge)
        if jg_id == 0:
            print(f"⚠️  Jahrgang '{jg['kuerzel']}' nicht in API gefunden, überspringe")
            continue
        nachfolger = template[position + 1] if position + 1 < len(template) else None
        single = is_single(jg['kuerzel'])
        for index in range(1 if single else per_jahrgang):
            kuerzel = class_kuerzel(jg, index)
            plan.append({
                'kuerzel': kuerzel,
                'idJahrgang': jg_id,
                'jahrgang': jg['kuerzel'],
                'parallelitaet': 'A' if single else generate_class_suffix(index)[0].upper(),
                'beschreibung': f"Jahrgang {jg['kuerzel']}" if single else f"Klasse {kuerzel}",
                'sortierung': len(plan) + 1,
                'folge': class_kuerzel(nachfolger, index) if nachfolger else None,
            })
    return plan


def class_payload(schulform: str, spec: dict, section: dict, id_vorgaenger: Optional[int],
                  profil: Schulprofil) -> dict:
    payload = {
        'idSchuljahresabschnitt': section['id'],
        'kuerzel': spec['kuerzel'],
        'idJahrgang': spec['idJahrgang'],
        'parallelitaet': spec['parallelitaet'],
        'sortierung': spec['sortierung'],
        'beschreibung': spec['beschreibung'],
        'idAllgemeinbildendOrganisationsform': id_organisationsform(section['schuljahr'], profil),
        'idKlassenart': id_klassenart(section['schuljahr']),
    }
    # For certain Schulformen the API may reject a fixed idSchulgliederung,
    # omitting the field lets the server pick a valid default.
    gliederung = id_schulgliederung(section['schuljahr'], profil, spec['jahrgang'])
    if gliederung is not None:
        payload['idSchulgliederung'] = gliederung
    elif schulform not in ['H', 'SK', 'R', 'SR', 'S']:
        payload['idSchulgliederung'] = 0
    if id_vorgaenger is not None:
        payload['idVorgaengerklasse'] = id_vorgaenger
    return payload


def target_sections(config, stammdaten: dict) -> List[dict]:
    """
    The sections that get classes, oldest first: the current one, or with "zeitraum"
    everything from the start of the history to the target section.

    Raises:
        ValueError: if the database does not match "zeitraum"
    """
    current = stammdaten.get('idSchuljahresabschnitt')
    zeitraum = lies_zeitraum(config)
    if zeitraum is None:
        return [a for a in stammdaten.get('abschnitte', []) if a['id'] == current]

    by_key = {(a['schuljahr'], a['abschnitt']): a for a in stammdaten.get('abschnitte', [])}
    keys = sorted(k for k in by_key if zeitraum.start <= k <= zeitraum.ziel)
    expected = zeitraum.jahre_zurueck * 2 + zeitraum.abschnitt
    if len(keys) != expected or by_key[keys[-1]]['id'] != current:
        raise ValueError('Die Datenbank passt nicht zu "zeitraum" aus der config.json. '
                         'Bitte zuerst --init-db bzw. --setup ausführen.')
    return [by_key[k] for k in keys]


def save_json(path: Path, data) -> None:
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def populate_classes(config) -> Tuple[int, int]:
    """
    Create classes for the school based on anzahlschueler and schulform.

    Args:
        config: Configuration dictionary with database settings

    Returns:
        Tuple of (created_count, failed_count)
    """
    print("\n=== Befülle K_Klassen mit dynamisch generierten Klassen ===\n")

    struktur = load_klassenstruktur()

    print("Lade Schulstammdaten...")
    try:
        stammdaten = fetch_stammdaten(config)
    except Exception as e:
        print(f"❌ Fehler beim Laden der Stammdaten: {e}")
        return 0, 1

    schulform = stammdaten.get('schulform')
    if not schulform:
        print("❌ Keine Schulform in Stammdaten gefunden")
        return 0, 1
    print(f"Schulform: {schulform}")

    # BK/SB: Gliederungen, Fachklassen und Klassen nach Bildungsgängen (berufskolleg.py)
    if schulform == 'WB':
        from weiterbildungskolleg import populate_wbk_klassen
        return populate_wbk_klassen(config, stammdaten)
    if schulform in ['BK', 'SB']:
        from berufskolleg import populate_berufskolleg_klassen
        return populate_berufskolleg_klassen(config, stammdaten)

    group = find_schulform_group(schulform, struktur)
    if not group:
        print(f"❌ Keine passende Klassenstruktur für Schulform '{schulform}' gefunden")
        return 0, 1
    print(f"Gefundene Gruppe: {group['name']}")

    try:
        sections = target_sections(config, stammdaten)
    except ValueError as e:
        print(f"❌ {e}")
        return 0, 1
    if not sections:
        print("❌ Kein aktueller Schuljahresabschnitt in Stammdaten gefunden")
        return 0, 1

    print("Lade Jahrgänge...")
    try:
        jahrgaenge = fetch_jahrgaenge(config)
    except Exception as e:
        print(f"❌ Fehler beim Laden der Jahrgänge: {e}")
        return 0, 1

    db = config['database']
    anzahl_schueler = db.get('anzahlschueler', 200)
    plan = build_class_plan(schulform, group, jahrgaenge, anzahl_schueler)
    print(f"Anzahl Schüler: {anzahl_schueler}")
    print(f"Klassen je Abschnitt: {len(plan)}, Abschnitte: {len(sections)}\n")

    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/klassen"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    def send(method: str, url: str, payload: dict, label: str) -> Optional[requests.Response]:
        try:
            resp = session.request(method, url, json=payload, timeout=20)
        except requests.exceptions.RequestException as exc:
            print(f"  {label}: ❌ Fehler: {exc}")
            return None
        if resp.status_code not in (200, 201, 204):
            print(f"  {label}: ❌ HTTP {resp.status_code} - {resp.text[:120]}")
            return None
        return resp

    profil = schulprofil(stammdaten)
    created = 0
    failed = 0
    history = []
    previous: Optional[dict] = None

    for section in sections:
        name = f"{section['schuljahr']}/{section['abschnitt']}"
        new_year = previous is not None and previous['schuljahr'] != section['schuljahr']
        # Klassen des vorigen Abschnitts -> Kürzel der Klasse, in die sie jetzt übergehen
        successors = {
            c['id']: c['folge'] if new_year else c['kuerzel']
            for c in (previous['klassen'] if previous else [])
        }
        klassen = []
        for spec in plan:
            candidates = [id_ for id_, kuerzel in successors.items() if kuerzel == spec['kuerzel']]
            # Bei mehreren Vorgängern (10a, 10b -> EF) bleibt das Feld leer
            id_vorgaenger = candidates[0] if len(candidates) == 1 else None
            label = f"{name} {spec['kuerzel']}"
            resp = send('POST', f'{base_url}/create',
                        class_payload(schulform, spec, section, id_vorgaenger, profil), label)
            if resp is None:
                failed += 1
                continue
            created += 1
            klasse = {
                'id': resp.json()['id'],
                'kuerzel': spec['kuerzel'],
                'idJahrgang': spec['idJahrgang'],
                'folge': spec['folge'],
                'idVorgaengerklasse': id_vorgaenger,
            }
            klassen.append(klasse)
            for id_, kuerzel in successors.items():
                if kuerzel == spec['kuerzel']:
                    if send('PATCH', f'{base_url}/{id_}', {'idFolgeklasse': klasse['id']},
                            f"{label} als Folgeklasse") is None:
                        failed += 1

        previous = {'id': section['id'], 'schuljahr': section['schuljahr'],
                    'abschnitt': section['abschnitt'], 'klassen': klassen}
        history.append(previous)
        print(f"Abschnitt {name}: {len(klassen)} Klassen")

    print(f"\nErgebnis: {created} erfolgreich, {failed} fehlgeschlagen")
    if failed == 0:
        print("✓ Alle Klassen erfolgreich erstellt!")

    if created:
        # .klassen_cache.json enthält nur die Klassen des aktuellen Abschnitts
        save_json(CACHE_FILE, [{'id': c['id'], 'kuerzel': c['kuerzel'], 'idJahrgang': c['idJahrgang']}
                               for c in history[-1]['klassen']])
        save_json(HISTORY_CACHE_FILE, history)
        print(f"\n💾 Klassen-IDs in Cache gespeichert")

    return created, failed


def fetch_all_classes(config) -> List[dict]:
    """
    Fetch all classes from the database.

    Returns:
        list: List of class objects with id, kuerzel, etc.
    """
    db = config['database']
    auth = HTTPBasicAuth(db['username'], db['password'])
    stammdaten_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/schule/stammdaten"
    stammdaten_resp = requests.get(stammdaten_url, auth=auth, verify=False, timeout=10)
    stammdaten_resp.raise_for_status()
    id_abschnitt = stammdaten_resp.json().get('idSchuljahresabschnitt', 1)
    url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/klassen/minimal/abschnitt/{id_abschnitt}"
    resp = requests.get(url, auth=auth, verify=False, timeout=10)
    resp.raise_for_status()
    return resp.json()


def fetch_all_teachers(config) -> List[dict]:
    """
    Fetch all teachers from the database.
    
    Returns:
        list: List of teacher objects with id, kuerzel, etc.
    """
    db = config['database']
    url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/lehrer"
    auth = HTTPBasicAuth(db['username'], db['password'])
    
    resp = requests.get(url, auth=auth, verify=False, timeout=10)
    resp.raise_for_status()
    return resp.json()


def assign_class_leaders(config) -> Tuple[int, int]:
    """
    Assign 2 teachers (Klassenleitungen) to each class, section by section.
    A class keeps the leaders of its predecessor, so they move from 05a to 06a.
    Uses .klassen_historie_cache.json from populate_classes().

    Args:
        config: Configuration dictionary with database settings

    Returns:
        Tuple of (assigned_count, failed_count)
    """
    print("\n=== Weise Klassenleitungen zu (2 Lehrer pro Klasse) ===\n")

    if not HISTORY_CACHE_FILE.exists():
        print(f"❌ Cache-Datei nicht gefunden: {HISTORY_CACHE_FILE}")
        print("   Bitte zuerst populate_classes() ausführen!")
        return 0, 1
    with open(HISTORY_CACHE_FILE, 'r', encoding='utf-8') as f:
        history = json.load(f)

    print("Lade alle Lehrkräfte...")
    try:
        teacher_ids = [t['id'] for t in fetch_all_teachers(config)]
    except Exception as e:
        print(f"❌ Fehler beim Laden der Lehrkräfte: {e}")
        return 0, 1
    if not teacher_ids:
        print("❌ Keine Lehrkräfte gefunden")
        return 0, 1

    # Wer erst später an die Schule kommt, kann vorher keine Klasse leiten
    zugangsjahr = {}
    leitung = set()
    lehrer_cache = Path(__file__).parent / '.lehrer_cache.json'
    if lehrer_cache.exists():
        with open(lehrer_cache, 'r', encoding='utf-8') as f:
            cache = json.load(f)
        zugangsjahr = {t['id']: t['zugangsjahr'] for t in cache if 'zugangsjahr' in t}
        leitung = {t['id'] for t in cache if t.get('leitung')}
    # Die Schulleitung übernimmt keine Klassenleitung, wenn genug andere da sind
    if len(set(teacher_ids) - leitung) >= 2:
        teacher_ids = [t for t in teacher_ids if t not in leitung]

    num_classes = max((len(s['klassen']) for s in history), default=0)
    if len(teacher_ids) < num_classes:
        print(f"⚠️  Warnung: Nur {len(teacher_ids)} Lehrkräfte für {num_classes} Klassen")

    db = config['database']
    url_base = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/klassen"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    assigned = 0
    failed = 0
    leaders = {}  # Klassen-ID -> Lehrer-IDs

    for section in history:
        load = {t: 0 for t in teacher_ids if zugangsjahr.get(t, 0) <= section['schuljahr']}
        # Erst die mitwandernden Leitungen zählen, dann die freien Klassen verteilen
        for klasse in section['klassen']:
            inherited = leaders.get(klasse.get('idVorgaengerklasse'))
            if inherited:
                leaders[klasse['id']] = inherited
                for t in inherited:
                    load[t] = load.get(t, 0) + 1
        for klasse in section['klassen']:
            if klasse['id'] not in leaders:
                selected = sorted(load, key=lambda t: (load[t], random.random()))[:2]
                leaders[klasse['id']] = selected
                for t in selected:
                    load[t] += 1

        ok = 0
        for klasse in section['klassen']:
            try:
                resp = session.patch(f"{url_base}/{klasse['id']}",
                                     json={'klassenLeitungen': leaders[klasse['id']]}, timeout=20)
                error = None if resp.status_code in (200, 204) else f"HTTP {resp.status_code} - {resp.text[:100]}"
            except requests.exceptions.RequestException as exc:
                error = str(exc)
            if error:
                failed += 1
                print(f"  {klasse['kuerzel']}: ❌ {error}")
            else:
                ok += 1
        assigned += ok
        print(f"Abschnitt {section['schuljahr']}/{section['abschnitt']}: {ok} Klassenleitungen zugewiesen")

    print(f"\nErgebnis: {assigned} erfolgreich, {failed} fehlgeschlagen")
    return assigned, failed


if __name__ == '__main__':
    from check_server import load_config
    
    cfg = load_config()
    populate_classes(cfg)
    assign_class_leaders(cfg)
