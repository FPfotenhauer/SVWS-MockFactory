"""
Patch Schulbesuch for selected students.

For students in year groups 05, 06, 07, 08, 09, 10, EF, Q1, Q2,
PATCH a randomly selected Grundschule from
GET /db/{schema}/schule/schulen.

Current Schulbesuch is loaded only when needed to resolve
grundschuleEinschulungsjahr (e.g. missing/invalid Geburtsdatum).
"""

import json
import random
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import requests
from requests.auth import HTTPBasicAuth
from urllib3.exceptions import InsecureRequestWarning
from zeitraum import bezugsdatum
from populate_ep_jahre import eingangsphase_vorher

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

RAND = random.Random()
REQUEST_TIMEOUT = 20
TARGET_JAHRGAENGE = {'05', '06', '07', '08', '09', '10', '11', '12', 'EF', 'Q1', 'Q2'}
KINDERGARTEN_JAHRGAENGE = {'01', '02', '03', '04'}
SCHULBESUCH_PATCH_KEY = 'idVorherigeSchule'
VORIGE_ENTLASSGRUND_ID = 4
VORIGE_ART_LETZTE_VERSETZUNG = '11101'
GRUNDSCHULE_EINSCHULUNGSART_ID = 51
ID_KUERZEL_GRUNDSCHULE_UEBERGANGSEMPFEHLUNG_KEY = 'idUebergangsempfehlungGrundschule'
DEFAULT_GRUNDSCHULE_UEBERGANGSEMPFEHLUNG = 'R/GY'
ALLOWED_SEK1_SCHULFORMEN = {'H', 'R', 'GY', 'GE', 'FW', 'S', 'SK', 'PS', 'SG', 'HI'}


def load_cache() -> List[dict]:
    cache_file = Path(__file__).parent / '.schueler_cache.json'
    if not cache_file.exists():
        print(f"❌ Cache-Datei nicht gefunden: {cache_file}")
        print('   Bitte zuerst --populate-schueler ausführen!')
        return []

    with open(cache_file, 'r', encoding='utf-8') as f:
        return json.load(f)


def extract_id(entry: dict) -> Optional[int]:
    value = entry.get('id')
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def extract_year_prefix(value: Optional[str]) -> Optional[int]:
    if isinstance(value, str) and len(value) >= 4 and value[:4].isdigit():
        return int(value[:4])
    return None


def parse_optional_int(value: object) -> Optional[int]:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def create_http_session(auth: HTTPBasicAuth) -> requests.Session:
    session = requests.Session()
    session.auth = auth
    session.verify = False
    return session


def normalize_jahrgang_kuerzel(value: Optional[str]) -> Optional[str]:
    if not isinstance(value, str):
        return None
    upper = value.strip().upper()
    if not upper:
        return None
    if upper in {'EF', 'Q1', 'Q2'}:
        return upper
    digits = ''.join(ch for ch in upper if ch.isdigit())
    if not digits:
        return upper
    return str(int(digits)).zfill(2)


def fetch_jahrgaenge(base_url: str, session: requests.Session) -> Dict[int, str]:
    url = f'{base_url}/jahrgaenge'
    resp = session.get(url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()

    mapping: Dict[int, str] = {}
    for item in resp.json():
        if not isinstance(item, dict):
            continue
        item_id = item.get('id')
        kuerzel = normalize_jahrgang_kuerzel(item.get('kuerzel'))
        if isinstance(item_id, int) and kuerzel:
            mapping[item_id] = kuerzel
    return mapping


def fetch_stammdaten(base_url: str, session: requests.Session) -> dict:
    url = f'{base_url}/schule/stammdaten'
    resp = session.get(url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    return data if isinstance(data, dict) else {}


def resolve_jahrgang_kuerzel(student: dict, jahrgang_id_to_kuerzel: Dict[int, str]) -> Optional[str]:
    direct = normalize_jahrgang_kuerzel(student.get('jahrgangKuerzel'))
    if direct:
        return direct

    jahrgang_id = student.get('idJahrgang')
    if isinstance(jahrgang_id, int):
        return jahrgang_id_to_kuerzel.get(jahrgang_id)
    if isinstance(jahrgang_id, str) and jahrgang_id.isdigit():
        return jahrgang_id_to_kuerzel.get(int(jahrgang_id))
    return None


def _entry_text(entry: dict) -> str:
    parts = []
    for key in ('name', 'bezeichnung', 'bezeichnung1', 'bezeichnung2', 'kurzbezeichnung', 'kuerzel'):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())
    return ' '.join(parts).casefold()


def _extract_schulform_hints(entry: dict) -> Set[str]:
    hints: Set[str] = set()
    for key in ('schulform', 'schulformKrz', 'kuerzelSchulform', 'schulformkuerzel'):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            hints.add(value.strip().upper())
    return hints


def is_grundschule(entry: dict) -> bool:
    id_schulform = entry.get('idSchulform')
    if isinstance(id_schulform, int) and id_schulform == 3000:
        return True
    if isinstance(id_schulform, str) and id_schulform.isdigit() and int(id_schulform) == 3000:
        return True

    schulform_hints = _extract_schulform_hints(entry)
    if schulform_hints.intersection({'G', 'GG', 'EG', 'KG', 'GS'}):
        return True

    return 'grundschule' in _entry_text(entry)


def fetch_grundschulen(base_url: str, session: requests.Session, eigene: str = '') -> List[int]:
    """IDs der Grundschulen im Katalog, ohne die eigene Schule."""
    url = f'{base_url}/schule/schulen'
    resp = session.get(url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()

    ids: List[int] = []
    for entry in resp.json():
        if not isinstance(entry, dict):
            continue
        if not is_grundschule(entry) or str(entry.get('schulnummerStatistik')) == eigene:
            continue
        sid = extract_id(entry)
        if sid is not None:
            ids.append(sid)

    unique_ids: List[int] = []
    seen = set()
    for sid in ids:
        if sid in seen:
            continue
        seen.add(sid)
        unique_ids.append(sid)

    return unique_ids


def fetch_kindergaerten(base_url: str, session: requests.Session) -> List[int]:
    url = f'{base_url}/kindergaerten'
    try:
        resp = session.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
    except requests.exceptions.RequestException as exc:
        print(f"⚠️  Kindergärten konnten nicht geladen werden: {exc}")
        return []

    ids: List[int] = []
    for entry in resp.json():
        if not isinstance(entry, dict):
            continue
        kid = extract_id(entry)
        if kid is not None:
            ids.append(kid)

    unique_ids: List[int] = []
    seen = set()
    for kid in ids:
        if kid in seen:
            continue
        seen.add(kid)
        unique_ids.append(kid)

    return unique_ids


def fetch_uebergangsempfehlungen(base_url: str, session: requests.Session) -> List[dict]:
    url = f'{base_url}/schueler/allgemein/uebergangsempfehlung'
    resp = session.get(url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()

    data = resp.json()
    return data if isinstance(data, list) else []


def resolve_uebergangsempfehlung_id(entries: List[dict], target_kuerzel: str) -> Optional[int]:
    target = (target_kuerzel or '').strip().upper()
    if not target:
        return None

    fallback_id: Optional[int] = None
    for entry in entries:
        if not isinstance(entry, dict):
            continue

        entry_id = extract_id(entry)
        if entry_id is None:
            continue

        if fallback_id is None:
            fallback_id = entry_id

        kuerzel = entry.get('kuerzel')
        if isinstance(kuerzel, str) and kuerzel.strip().upper() == target:
            return entry_id

    return fallback_id


def fetch_schulbesuch(base_url: str, session: requests.Session, schueler_id: int) -> dict:
    url = f'{base_url}/schueler/{schueler_id}/schulbesuch'
    resp = session.get(url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    return data if isinstance(data, dict) else {}


def resolve_vorige_entlassdatum(aufnahmedatum: Optional[str], stichtag: date) -> str:
    year = extract_year_prefix(aufnahmedatum)
    if year is None:
        year = stichtag.year
    return f'{year:04d}-07-31'


def resolve_year_from_aufnahmedatum(aufnahmedatum: Optional[str], stichtag: date) -> int:
    year = extract_year_prefix(aufnahmedatum)
    if year is not None:
        return year
    return stichtag.year


def resolve_sek1_erste_schulform(stammdaten: dict) -> str:
    schulform = stammdaten.get('schulform')
    if isinstance(schulform, str):
        normalized = schulform.strip().upper()
        if normalized in ALLOWED_SEK1_SCHULFORMEN:
            return normalized
    return 'R'


def resolve_grundschule_einschulungsjahr(
    geburtsdatum: Optional[str],
    stichtag: date,
    existing_einschulungsjahr: Optional[int] = None,
) -> int:
    geburtsjahr = extract_year_prefix(geburtsdatum)
    if geburtsjahr is not None:
        return geburtsjahr + 6

    if existing_einschulungsjahr is not None:
        return existing_einschulungsjahr

    return stichtag.year - 4


def patch_schulbesuch(
    base_url: str,
    session: requests.Session,
    schueler_id: int,
    grundschule_id: int,
    vorige_entlassdatum: str,
    grundschule_einschulungsjahr: int,
    sek1_wechsel: int,
    sek1_erste_schulform: str,
    id_uebergangsempfehlung: Optional[int],
) -> requests.Response:
    url = f'{base_url}/schueler/{schueler_id}/schulbesuch'
    # Feldnamen gemäß SchulbesuchPatchRequest (Server-Refactoring "SchulbesuchService", Mai 2026)
    payload = {
        SCHULBESUCH_PATCH_KEY: grundschule_id,
        'idEntlassgrundVorherigeSchule': VORIGE_ENTLASSGRUND_ID,
        'idHerkunftsartVersetzungVorherigeSchule': VORIGE_ART_LETZTE_VERSETZUNG,
        'entlassdatumVorherigeSchule': vorige_entlassdatum,
        'einschulungsjahrGrundschule': grundschule_einschulungsjahr,
        'idEinschulungsartGrundschule': GRUNDSCHULE_EINSCHULUNGSART_ID,
        'idEingangsphaseGrundschule': eingangsphase_vorher(schueler_id),
        'wechseljahrSekI': sek1_wechsel,
        'kuerzelErsteSchulformSek1': sek1_erste_schulform,
    }

    if id_uebergangsempfehlung is not None:
        payload[ID_KUERZEL_GRUNDSCHULE_UEBERGANGSEMPFEHLUNG_KEY] = id_uebergangsempfehlung

    return session.patch(url, json=payload, timeout=REQUEST_TIMEOUT)


def patch_kindergarten(
    base_url: str,
    session: requests.Session,
    schueler_id: int,
    kindergarten_id: int,
    dauerbesuch_id: int,
) -> requests.Response:
    url = f'{base_url}/schueler/{schueler_id}/schulbesuch'
    payload = {
        'idKindergarten': kindergarten_id,
        'idDauerKindergartenbesuch': dauerbesuch_id,
    }
    return session.patch(url, json=payload, timeout=REQUEST_TIMEOUT)


def patch_schueler_schulbesuch(config) -> Tuple[int, int, int]:
    print('\nLade Schüler aus Cache...')
    schueler_list = load_cache()
    if not schueler_list:
        print('⚠️  Keine Schüler im Cache gefunden.')
        return 0, 0, 0

    db = config['database']
    auth = HTTPBasicAuth(db['username'], db['password'])
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"

    with create_http_session(auth) as session:
        print('Lade Schulstammdaten...')
        try:
            stammdaten = fetch_stammdaten(base_url, session)
        except requests.exceptions.RequestException as exc:
            print(f"❌ Schulstammdaten konnten nicht geladen werden: {exc}")
            return 0, 0, len(schueler_list)

        sek1_erste_schulform = resolve_sek1_erste_schulform(stammdaten)
        # Am Weiterbildungskolleg liegt die Sek I lange zurück, unabhängig vom Semester
        erwachsene = str(stammdaten.get('schulform') or '').upper() == 'WB'
        stichtag = bezugsdatum(config)

        print('Lade Jahrgänge...')
        try:
            jahrgang_id_to_kuerzel = fetch_jahrgaenge(base_url, session)
        except requests.exceptions.RequestException as exc:
            print(f"❌ Jahrgänge konnten nicht geladen werden: {exc}")
            return 0, 0, len(schueler_list)

        print('Lade Grundschulen...')
        try:
            resp = session.get(f'{base_url}/schule/stammdaten', timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            grundschulen_ids = fetch_grundschulen(base_url, session, str(resp.json().get('schulNr')))
        except requests.exceptions.RequestException as exc:
            print(f"❌ Schulen konnten nicht geladen werden: {exc}")
            return 0, 0, len(schueler_list)

        if not grundschulen_ids:
            print('❌ Keine Grundschulen im Katalog gefunden.')
            return 0, 0, len(schueler_list)

        print('Lade Übergangsempfehlungen...')
        try:
            uebergangsempfehlungen = fetch_uebergangsempfehlungen(base_url, session)
            id_uebergangsempfehlung = resolve_uebergangsempfehlung_id(
                uebergangsempfehlungen,
                DEFAULT_GRUNDSCHULE_UEBERGANGSEMPFEHLUNG,
            )
        except requests.exceptions.RequestException as exc:
            print(f"⚠️  Übergangsempfehlungen konnten nicht geladen werden: {exc}")
            id_uebergangsempfehlung = None

        if id_uebergangsempfehlung is None:
            print('⚠️  Keine passende Übergangsempfehlung-ID gefunden; Feld wird im PATCH ausgelassen.')

        print('Lade Kindergärten...')
        try:
            kindergaerten_ids = fetch_kindergaerten(base_url, session)
        except requests.exceptions.RequestException as exc:
            print(f"⚠️  Kindergärten-API-Fehler: {exc}")
            kindergaerten_ids = []

        total = len(schueler_list)
        print(f'Gefunden: {total} Schüler im Cache')
        print(f'Verfügbare Grundschulen: {len(grundschulen_ids)}')
        print(f'Verfügbare Kindergärten: {len(kindergaerten_ids)}')
        print('Zieljahrgänge (Grundschule): 05, 06, 07, 08, 09, 10, EF, Q1, Q2')
        print('Zieljahrgänge (Kindergarten): 01, 02, 03, 04')

        patched = 0
        skipped = 0
        failed = 0

        for idx, schueler in enumerate(schueler_list, start=1):
            schueler_id = extract_id(schueler)
            vorname = schueler.get('vorname', '')
            nachname = schueler.get('nachname', '')

            if schueler_id is None:
                failed += 1
                print(f"[{idx}/{total}] {vorname} {nachname}: ⚠️  Keine ID im Cache")
                continue

            jahrgang_kuerzel = resolve_jahrgang_kuerzel(schueler, jahrgang_id_to_kuerzel)

            # Handle Kindergarten for grades 01-04
            if jahrgang_kuerzel in KINDERGARTEN_JAHRGAENGE and not erwachsene:
                if not kindergaerten_ids:
                    skipped += 1
                    print(f"[{idx}/{total}] {vorname} {nachname}: ↷ Keine Kindergärten verfügbar")
                    continue

                try:
                    kindergarten_id = RAND.choice(kindergaerten_ids)
                    dauerbesuch_id = RAND.choice([4, 5])

                    patch_resp = patch_kindergarten(
                        base_url,
                        session,
                        schueler_id,
                        kindergarten_id,
                        dauerbesuch_id,
                    )

                    if patch_resp.status_code in (200, 201, 204):
                        patched += 1
                        print(
                            f"[{idx}/{total}] {vorname} {nachname} ({jahrgang_kuerzel}): "
                            f"✓ Kindergarten {kindergarten_id}, Besuchsdauer {dauerbesuch_id}"
                        )
                    else:
                        failed += 1
                        error_text = patch_resp.text[:180].replace('\n', ' ')
                        print(
                            f"[{idx}/{total}] {vorname} {nachname} ({jahrgang_kuerzel}): "
                            f"✗ PATCH fehlgeschlagen (HTTP {patch_resp.status_code}) - {error_text}"
                        )
                except requests.exceptions.RequestException as exc:
                    failed += 1
                    print(f"[{idx}/{total}] {vorname} {nachname} ({jahrgang_kuerzel}): ✗ Request-Fehler: {exc}")
                continue

            # Handle Grundschule for grades 05-Q2
            if jahrgang_kuerzel not in TARGET_JAHRGAENGE and not erwachsene:
                skipped += 1
                print(f"[{idx}/{total}] {vorname} {nachname}: ↷ Jahrgang {jahrgang_kuerzel or '-'} nicht im Zielbereich")
                continue

            try:
                geburtsdatum = schueler.get('geburtsdatum')
                existing_einschulungsjahr = None

                if extract_year_prefix(geburtsdatum) is None:
                    schulbesuch = fetch_schulbesuch(base_url, session, schueler_id)
                    existing_einschulungsjahr = parse_optional_int(schulbesuch.get('einschulungsjahrGrundschule'))

                grundschule_id = RAND.choice(grundschulen_ids)
                vorige_entlassdatum = resolve_vorige_entlassdatum(schueler.get('aufnahmedatum'), stichtag)
                sek1_wechsel = resolve_year_from_aufnahmedatum(schueler.get('aufnahmedatum'), stichtag)
                if (schueler.get('zuzug') or erwachsene) and extract_year_prefix(geburtsdatum) is not None:
                    # Zugezogene sind nicht erst mit der Aufnahme hier in die Sek I gewechselt
                    sek1_wechsel = extract_year_prefix(geburtsdatum) + 10
                grundschule_einschulungsjahr = resolve_grundschule_einschulungsjahr(
                    geburtsdatum,
                    stichtag,
                    existing_einschulungsjahr,
                )

                patch_resp = patch_schulbesuch(
                    base_url,
                    session,
                    schueler_id,
                    grundschule_id,
                    vorige_entlassdatum,
                    grundschule_einschulungsjahr,
                    sek1_wechsel,
                    sek1_erste_schulform,
                    id_uebergangsempfehlung,
                )
                if patch_resp.status_code in (200, 201, 204):
                    patched += 1
                    print(
                        f"[{idx}/{total}] {vorname} {nachname} ({jahrgang_kuerzel}): "
                        f"✓ {SCHULBESUCH_PATCH_KEY}={grundschule_id}, "
                        f"vorigeEntlassdatum={vorige_entlassdatum}, "
                        f"grundschuleEinschulungsjahr={grundschule_einschulungsjahr}, "
                        f"sekIWechsel={sek1_wechsel}, sekIErsteSchulform={sek1_erste_schulform}"
                    )
                else:
                    failed += 1
                    error_text = patch_resp.text[:220].replace('\n', ' ')
                    print(
                        f"[{idx}/{total}] {vorname} {nachname} ({jahrgang_kuerzel}): "
                        f"✗ PATCH fehlgeschlagen (HTTP {patch_resp.status_code}) - {error_text}"
                    )
            except requests.exceptions.RequestException as exc:
                failed += 1
                print(f"[{idx}/{total}] {vorname} {nachname} ({jahrgang_kuerzel}): ✗ Request-Fehler: {exc}")

        print(f"\nErgebnis: {patched} gepatcht, {skipped} übersprungen, {failed} fehlgeschlagen")
        if failed == 0:
            print('✓ Schüler-Schulbesuch erfolgreich aktualisiert!')
        else:
            print(f'⚠️  {failed} Schüler konnten nicht gepatcht werden')

        return patched, skipped, failed


if __name__ == '__main__':
    from check_server import load_config

    cfg = load_config()
    patch_schueler_schulbesuch(cfg)
