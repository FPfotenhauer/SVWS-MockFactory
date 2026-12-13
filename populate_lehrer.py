"""
Populate K_Lehrer with randomly generated teacher data.
Creates a gender-balanced set of teachers based on config['database']['anzahllehrer'].
Saves a cache file with teacher IDs and birthdate/gender for later Personaldaten patching.
"""

import csv
import json
import random
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable, List, Set, Tuple

import requests
from requests.auth import HTTPBasicAuth
from urllib3.exceptions import InsecureRequestWarning
from zeitraum import beginn_historie, bezugsdatum

# Suppress SSL warnings for self-signed certificates
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

RAND = random.Random()


def load_json(path: Path) -> list:
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_nachnamen() -> List[str]:
    path = Path(__file__).parent / 'katalogdaten' / 'nachnamen.json'
    return load_json(path)


def load_vornamen(filename: str) -> List[str]:
    path = Path(__file__).parent / 'katalogdaten' / filename
    return load_json(path)


def load_strassen() -> List[str]:
    path = Path(__file__).parent / 'katalogdaten' / 'Strassen.csv'
    streets: List[str] = []
    with open(path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            street = (row.get('Strasse') or '').strip().rstrip(',')
            if street:
                streets.append(street)
    return streets


def random_phone() -> str:
    return f"012345-{RAND.randint(100000, 999999)}"


def random_birthdate(today: date) -> str:
    # Age between 30 and 60 years
    min_days = 30 * 365
    max_days = 60 * 365
    delta_days = RAND.randint(min_days, max_days)
    birth = today - timedelta(days=delta_days)
    return birth.isoformat()


def fetch_nationalitaeten_catalog(config) -> dict:
    """Returns a mapping from ISO3 kuerzel (e.g. 'DEU') to numeric catalog ID."""
    db = config['database']
    url = f"https://{db['server']}:{db['httpsport']}/types/allinone.json"
    auth = HTTPBasicAuth(db['username'], db['password'])
    resp = requests.get(url, auth=auth, verify=False, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    nat_daten = (data.get('Nationalitaeten') or {}).get('daten') or []
    mapping: dict = {}
    for entry in nat_daten:
        bezeichner = entry.get('bezeichner')
        if not isinstance(bezeichner, str):
            continue
        historie = entry.get('historie') or []
        if not historie:
            continue
        item_id = historie[-1].get('id')
        if item_id is not None:
            mapping[bezeichner.upper()] = item_id
    return mapping


def pick_staatsangehoerigkeit(nat_catalog: dict) -> int | None:
    roll = RAND.random()
    if roll < 0.90:
        key = 'DEU'
    elif roll < 0.95:
        key = 'TUR'
    else:
        key = 'ITA'
    return nat_catalog.get(key)


def slugify_mail_part(text: str) -> str:
    replacements = {
        'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss',
        'Ä': 'ae', 'Ö': 'oe', 'Ü': 'ue',
    }
    lowered = ''.join(replacements.get(ch, ch) for ch in text.lower())
    return ''.join(ch for ch in lowered if ch.isalnum() or ch == '-')


def hausnummer() -> str:
    base = RAND.randint(1, 199)
    suffix = RAND.choice(['', '', '', 'a', 'b'])
    return f"{base}{suffix}"


def format_ident_teil1(geburtsdatum: str, geschlecht: int) -> str:
    """
    Format identNrTeil1 from birthdate and gender.
    Format: TTMMJJ (from YYYY-MM-DD) + geschlecht (3 or 4)
    Example: 1812713 for 18.12.1980, male (3)
    """
    try:
        parts = geburtsdatum.split('-')
        if len(parts) != 3:
            return None
        year, month, day = parts[0], parts[1], parts[2]
        # Take last 2 digits of year
        year_short = year[-2:]
        return f"{day}{month}{year_short}{geschlecht}"
    except Exception:
        return None


def make_kuerzel(nachname: str, existing: Set[str]) -> str:
    cleaned = ''.join(ch for ch in nachname if ch.isalpha())
    base = (cleaned[:4] or cleaned).upper()
    if len(base) < 3:
        base = (base + 'XXXX')[:3]
    if base not in existing:
        existing.add(base)
        return base
    short = (cleaned[:3] or cleaned).upper()
    if len(short) < 3:
        short = (short + 'XXX')[:3]
    counter = 1
    while True:
        candidate = f"{short}{counter}"
        if candidate not in existing:
            existing.add(candidate)
            return candidate
        counter += 1


def fetch_wuppertal_ort_ids(config) -> List[int]:
    db = config['database']
    url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/orte"
    resp = requests.get(
        url,
        auth=HTTPBasicAuth(db['username'], db['password']),
        verify=False,
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    ort_ids: List[int] = []
    for item in data:
        ort = item.get('ortsname') or item.get('Ort') or item.get('ort') or ''
        if isinstance(ort, str) and ort.lower() == 'wuppertal':
            if 'id' in item:
                try:
                    ort_ids.append(int(item['id']))
                except (TypeError, ValueError):
                    continue
    return ort_ids


def balanced_genders(count: int) -> List[int]:
    males = count // 2
    females = count - males
    genders = [3] * males + [4] * females
    RAND.shuffle(genders)
    return genders


def statistik_kuerzel(kuerzel: str, vergeben: Set[str]) -> str:
    """
    Kürzel für die Statistik: vier Großbuchstaben oder Ziffern. Umlaute werden umschrieben
    (Ä → AE), Akzente und Sonderzeichen entfallen, kurze Kürzel werden mit X aufgefüllt.
    Ist das Kürzel vergeben, ersetzt eine Ziffer ab 1 den letzten Buchstaben (ab 10 die
    letzten beiden). Das Ergebnis wird in `vergeben` eingetragen.
    """
    text = kuerzel.upper().replace('ẞ', 'SS')
    for umlaut, ersatz in (('Ä', 'AE'), ('Ö', 'OE'), ('Ü', 'UE')):
        text = text.replace(umlaut, ersatz)
    text = unicodedata.normalize('NFKD', text).translate(str.maketrans({'Ł': 'L', 'Ø': 'O', 'Đ': 'D'}))
    basis = ''.join(c for c in text if c.isascii() and c.isalnum())[:4].ljust(4, 'X')

    ergebnis, nummer = basis, 0
    while ergebnis in vergeben:
        nummer += 1
        ergebnis = basis[:4 - len(str(nummer))] + str(nummer)
    vergeben.add(ergebnis)
    return ergebnis


def patch_lehrer_statistikkuerzel(config) -> Tuple[int, int]:
    """
    Füllt bei allen Lehrkräften das leere Kürzel für die Statistik; vorhandene bleiben.

    Returns: (ergänzte Kürzel, Fehler)
    """
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/lehrer"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    def get(url):
        resp = session.get(url, timeout=20)
        resp.raise_for_status()
        return resp.json()

    ergaenzt = 0
    fehler: List[str] = []
    try:
        lehrer = [get(f"{base_url}/{l['id']}/stammdaten") for l in sorted(get(base_url), key=lambda l: l['id'])]
        vergeben = {l['kuerzelStatistik'] for l in lehrer if l.get('kuerzelStatistik')}
        for l in lehrer:
            if l.get('kuerzelStatistik') or not l.get('kuerzel'):
                continue
            resp = session.patch(f"{base_url}/{l['id']}/stammdaten",
                                 json={'kuerzelStatistik': statistik_kuerzel(l['kuerzel'], vergeben)},
                                 timeout=20)
            if resp.status_code in (200, 204):
                ergaenzt += 1
            else:
                fehler.append(f"{l['kuerzel']}: HTTP {resp.status_code} {resp.text[:150]}")
    except requests.exceptions.RequestException as exc:
        fehler.append(str(exc))

    for f in fehler[:10]:
        print(f'❌ {f}')
    print(f'✓ Statistikkürzel ergänzt: {ergaenzt} Lehrkräfte')
    return ergaenzt, len(fehler)


def populate_lehrer(config, count: int | None = None) -> Tuple[int, int]:
    # Clear old cache file to ensure fresh start with current anzahllehrer config
    cache_file = Path(__file__).parent / '.lehrer_cache.json'
    if cache_file.exists():
        cache_file.unlink()
    
    nachnamen = load_nachnamen()
    vornamen_m = load_vornamen('vornamen_m.json')
    vornamen_w = load_vornamen('vornamen_w.json')
    strassen = load_strassen()

    if not nachnamen or not vornamen_m or not vornamen_w or not strassen:
        print('❌ Namen oder Straßen konnten nicht geladen werden.')
        return 0, 1

    db = config['database']
    total = count if count is not None else db.get('anzahllehrer', 50)

    ort_ids = fetch_wuppertal_ort_ids(config)
    if not ort_ids:
        print('❌ Keine Ort-IDs für Wuppertal gefunden. Abbruch.')
        return 0, 1

    nat_catalog = fetch_nationalitaeten_catalog(config)
    if not nat_catalog:
        print('❌ Nationalitäten-Katalog konnte nicht geladen werden. Abbruch.')
        return 0, 1

    url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/lehrer/create"
    auth = HTTPBasicAuth(db['username'], db['password'])

    print(f"\nBefülle K_Lehrer mit {total} Einträgen...")
    print(f"URL: {url}")
    print(f"Using username: {db['username']}\n")

    genders = balanced_genders(total)
    existing_kuerzel: Set[str] = set()
    existing_idents: Set[str] = set()
    created = 0
    failed = 0
    
    # Zugangsdatum: 2 Jahre vor dem Bezugsdatum, spätestens zu Beginn der Historie
    today = bezugsdatum(config)
    zugangsdatum = min(today - timedelta(days=730), beginn_historie(config)).isoformat()

    for idx in range(1, total + 1):
        geschlecht = genders[idx - 1]
        is_male = geschlecht == 3
        vorname = RAND.choice(vornamen_m if is_male else vornamen_w)
        nachname = RAND.choice(nachnamen)
        kuerzel = make_kuerzel(nachname, existing_kuerzel)
        geburtsdatum = random_birthdate(today)

        email_local = f"{slugify_mail_part(vorname)}.{slugify_mail_part(nachname)}"

        titel = 'Dr.' if RAND.random() < 0.10 else ''

        roll_amts = RAND.random()
        if roll_amts < 0.60:
            amts = 'StR'
        elif roll_amts < 0.80:
            amts = 'Lehrer'
        elif roll_amts < 0.90:
            amts = 'OStR'
        else:
            amts = 'LiA'
        
        # Generate Personaldaten
        ident_teil1 = format_ident_teil1(geburtsdatum, geschlecht)
        if not ident_teil1:
            print(f"[{idx}/{total}] {kuerzel} {vorname} {nachname}: ⚠️  Konnte identNrTeil1 nicht formatieren")
            failed += 1
            continue
        
        # Generate unique identNrTeil2SerNr
        while True:
            rand_3digit = str(RAND.randint(0, 999)).zfill(3)
            ident_teil2 = f"{rand_3digit}X"
            ident_combo = f"{ident_teil1}{ident_teil2}"
            if ident_combo not in existing_idents:
                existing_idents.add(ident_combo)
                break
        
        # Generate random 8-digit numbers for personal IDs
        personalaktennummer = f"PA{RAND.randint(10000000, 99999999)}"
        lbvPersonalnummer = f"LB{RAND.randint(10000000, 99999999)}"

        payload = {
            'kuerzel': kuerzel,
            'personalTyp': 'LEHRKRAFT',
            'anrede': 'Herr' if is_male else 'Frau',
            'titel': titel,
            'amtsbezeichnung': amts,
            'nachname': nachname,
            'vorname': vorname,
            'geschlecht': geschlecht,
            'geburtsdatum': geburtsdatum,
            'idStaatsangehoerigkeit': pick_staatsangehoerigkeit(nat_catalog),
            'strassenname': RAND.choice(strassen),
            'hausnummer': hausnummer(),
            'hausnummerZusatz': '',
            'wohnortID': RAND.choice(ort_ids),
            'ortsteilID': None,
            'telefon': random_phone(),
            'telefonMobil': random_phone(),
            'emailPrivat': f"{email_local}@privat.l.example.com",
            'emailDienstlich': f"{email_local}@dienst.l.example.com",
            'istSichtbar': True,
            'istRelevantFuerStatistik': True,
            'leitungsfunktionen': [],
        }

        try:
            resp = requests.post(
                url,
                json=payload,
                auth=auth,
                verify=False,
                timeout=20,
            )

            if resp.status_code in (200, 201):
                created += 1
                print(f"[{idx}/{total}] {kuerzel} {vorname} {nachname}: ✓ (HTTP {resp.status_code})")
                
                # Save to cache for later Personaldaten patching
                try:
                    response_data = resp.json()
                    lehrer_id = response_data.get('id')
                    if lehrer_id:
                        cache_file = Path(__file__).parent / '.lehrer_cache.json'
                        cache_data = []
                        if cache_file.exists():
                            with open(cache_file, 'r', encoding='utf-8') as f:
                                cache_data = json.load(f)
                        
                        cache_data.append({
                            'id': lehrer_id,
                            'kuerzel': kuerzel,
                            'vorname': vorname,
                            'nachname': nachname,
                            'geburtsdatum': geburtsdatum,
                            'geschlecht': geschlecht,
                            'identNrTeil1': ident_teil1,
                            'identNrTeil2SerNr': ident_teil2,
                            'personalaktennummer': personalaktennummer,
                            'lbvPersonalnummer': lbvPersonalnummer,
                            'zugangsdatum': zugangsdatum,
                        })
                        
                        with open(cache_file, 'w', encoding='utf-8') as f:
                            json.dump(cache_data, f, indent=2, ensure_ascii=False)
                except Exception as e:
                    # Cache write error doesn't fail the creation
                    pass
            else:
                try:
                    err = resp.json().get('message', resp.text)
                except Exception:
                    err = resp.text
                failed += 1
                print(f"[{idx}/{total}] {kuerzel} {vorname} {nachname}: ❌ HTTP {resp.status_code} - {err[:180]}")
        except requests.exceptions.RequestException as exc:  # pragma: no cover
            failed += 1
            print(f"[{idx}/{total}] {kuerzel} {vorname} {nachname}: ❌ Fehler: {exc}")

    print(f"\nErgebnis: {created} erfolgreich, {failed} fehlgeschlagen")
    if failed == 0:
        print('✓ Alle Lehrer erfolgreich erstellt!')
    else:
        print(f"⚠️  {failed} Lehrer konnten nicht erstellt werden")

    _, kuerzel_fehler = patch_lehrer_statistikkuerzel(config)
    return created, failed + kuerzel_fehler


if __name__ == '__main__':
    from check_server import load_config

    cfg = load_config()
    populate_lehrer(cfg)
