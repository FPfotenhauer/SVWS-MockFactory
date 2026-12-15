"""
Populate Schüler Leistungsdaten based on Stundentafeln.json.

Steps:
  1. Schulform aus Stammdaten → passende Stundentafel wählen
  2. Alle Fächer der Stundentafel in der DB sicherstellen (erstellen falls fehlend,
     ungültige Schlüssel werden übersprungen und geloggt)
  3. Pro Klasse: Fach→Lehrer-Zuordnung aufbauen
     - Unterrichten darf, wer das Fach als Unterrichtsfach hat (.lehrer_cache.json),
       unter diesen die Lehrkraft mit den bisher wenigsten Stunden
     - Fächer mit gleichem ASD-Kürzel unterrichtet in einer Klasse dieselbe Lehrkraft
     - Klassenleitung (aus GET /klassen/{id}) erhält bis zu 2 ihrer Fächer
  4. Pro Schüler: lernabschnittID ermitteln → Leistungsdaten anlegen

Mit "zeitraum" (Klassen aus .klassen_historie_cache.json) bekommt jeder Schüler zusätzlich
die früheren Lernabschnitte an der Schule samt Noten, zurück bis zu seiner Aufnahme.
"""

import json
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from requests.auth import HTTPBasicAuth
from urllib3.exceptions import InsecureRequestWarning
from pruefungsordnung import lade_katalog
from klassendaten import OHNE_ALLGEMEINBILDENDE_FORM, bildungsgang_modul, lernabschnitt_felder, schulprofil
from oberstufe import (
    SCHULFORMEN, ZWEITE_SPRACHEN, beginn_zweite_sprache, mit_zweiter_sprache, zweite_sprache)

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

REQUEST_TIMEOUT = 20
RETRY_BACKOFF_SECONDS = 0.2
# Parallele POSTs führen auf dem Server zu HTTP 500 (ID-Kollisionen), daher seriell
DEFAULT_WORKERS = '1'
POST_RETRIES = 2

_THREAD_LOCAL = threading.local()
_THREAD_SESSIONS: List[requests.Session] = []
_THREAD_SESSIONS_LOCK = threading.Lock()

RAND = random.Random()

# Notenverteilung: glockenförmig um 3
_NOTEN = ['1', '1-', '2+', '2', '2-', '3+', '3', '3-', '4+', '4', '4-', '5+', '5', '6']
_NOTEN_WEIGHTS = [1, 2, 3, 5, 5, 6, 8, 6, 5, 5, 3, 2, 2, 1]
# Jahr vor einer Wiederholung: deutlich mehr 5 und 6
_NOTEN_WEIGHTS_SCHWACH = [0, 0, 1, 1, 1, 2, 4, 4, 6, 8, 8, 8, 10, 4]


def _random_note(schwach: bool = False) -> str:
    return RAND.choices(_NOTEN, weights=_NOTEN_WEIGHTS_SCHWACH if schwach else _NOTEN_WEIGHTS, k=1)[0]


# ---------------------------------------------------------------------------
# HTTP session management
# ---------------------------------------------------------------------------

def _create_session(auth: HTTPBasicAuth) -> requests.Session:
    s = requests.Session()
    s.auth = auth
    s.verify = False
    return s


def _get_thread_session(auth: HTTPBasicAuth) -> requests.Session:
    session = getattr(_THREAD_LOCAL, 'session', None)
    if session is None:
        session = _create_session(auth)
        _THREAD_LOCAL.session = session
        with _THREAD_SESSIONS_LOCK:
            _THREAD_SESSIONS.append(session)
    return session


def _close_all_sessions() -> None:
    with _THREAD_SESSIONS_LOCK:
        sessions = list(_THREAD_SESSIONS)
        _THREAD_SESSIONS.clear()
    for s in sessions:
        try:
            s.close()
        except Exception:
            pass


def _request(
    session: requests.Session,
    method: str,
    url: str,
    payload=None,
    success_codes: Tuple[int, ...] = (200, 201),
    retries: int = POST_RETRIES,
) -> Tuple[Optional[requests.Response], Optional[str]]:
    last_error: Optional[str] = None
    for attempt in range(1, retries + 1):
        try:
            resp = session.request(method=method, url=url, json=payload, timeout=REQUEST_TIMEOUT)
        except requests.exceptions.RequestException as exc:
            resp = None
            last_error = str(exc)

        if resp is not None and resp.status_code in success_codes:
            return resp, None

        should_retry = resp is None or resp.status_code >= 500
        if attempt < retries and should_retry:
            time.sleep(RETRY_BACKOFF_SECONDS * attempt)
            continue

        return resp, last_error

    return None, last_error


# ---------------------------------------------------------------------------
# Stundentafel-Hilfsfunktionen
# ---------------------------------------------------------------------------

# Stundentafeln, aus denen sich die einer Schulform zusammensetzt (die erste gewinnt je Jahrgang)
STUNDENTAFEL_AUS = {'SG': ('GY',), 'KS': ('G', 'H'), 'HI': ('G', 'GE'), 'PS': ('G', 'GE'), 'V': ('G', 'H')}
# Jahrgänge ohne eigene Stundentafel: (Schulform) -> {Jahrgang: Vorbild}
JAHRGANG_WIE = {'HI': {'11': '10', '12': '10'}}


# Fächer der Lehrkräfte an Schulen, die nur Fremdsprachen melden (unterrichtet wird mehr)
LEHRFAECHER_AUS = {'FW': ('G', 'GE'), 'WF': ('GE',)}


def lehrer_stundentafel(stundentafeln: dict, schulform: str) -> Optional[dict]:
    """Die Stundentafel, nach der die Lehrkräfte ihre Fächer bekommen."""
    if schulform == 'WB':
        return bildungsgang_modul(schulform).stundentafel()
    tafel = _get_stundentafel_for_schulform(stundentafeln, schulform)
    if schulform not in LEHRFAECHER_AUS:
        return tafel
    jahrgaenge = {}
    for name in LEHRFAECHER_AUS[schulform]:
        jahrgaenge.update(stundentafeln['schulformen'][name]['jahrgaenge'])
    for jg, sprachen in tafel['jahrgaenge'].items():
        kuerzel = {f['schluessel'] for f in sprachen}
        jahrgaenge[jg] = [f for f in jahrgaenge.get(jg, []) if f['schluessel'] not in kuerzel] + sprachen
    return {**tafel, 'jahrgaenge': jahrgaenge}


def _load_stundentafeln() -> dict:
    path = Path(__file__).parent / 'katalogdaten' / 'Stundentafeln.json'
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def _get_stundentafel_for_schulform(stundentafeln: dict, schulform: str) -> Optional[dict]:
    """
    Gibt die Stundentafel für die gegebene Schulform zurück.
    Probiert auch Präfixe (z.B. 'GY' aus 'GY8') und Fallbacks.
    """
    sf_map = stundentafeln.get('schulformen', {})

    # Schulformen ohne eigene Stundentafel: Jahrgänge aus denen anderer Schulformen
    if schulform in STUNDENTAFEL_AUS:
        teile = [sf_map[k] for k in STUNDENTAFEL_AUS[schulform]]
        jahrgaenge = {}
        for teil in teile:
            jahrgaenge.update({jg: f for jg, f in teil['jahrgaenge'].items() if jg not in jahrgaenge})
        for jg, vorbild in JAHRGANG_WIE.get(schulform, {}).items():
            jahrgaenge[jg] = jahrgaenge[vorbild]
        return {**teile[-1], 'bezeichnung': ' + '.join(t.get('bezeichnung', '') for t in teile),
                'jahrgaenge': jahrgaenge}

    # Direkte Übereinstimmung
    if schulform in sf_map:
        return sf_map[schulform]

    # Präfix-Suche (z.B. schulform='GY8' → 'GY')
    for key in sf_map:
        if schulform.startswith(key):
            return sf_map[key]

    # Fallback: Gymnasium als Standardschulform
    return sf_map.get('GY')


def _asd(fach: dict) -> str:
    """ASD-Kürzel eines Stundentafel-Fachs, z.B. 'D' für Lesen, Sprachgebrauch und Rechtschreibung."""
    return fach.get('statistik') or fach['schluessel']


def _collect_fachschluessel(stundentafel_schulform: dict) -> Dict[str, dict]:
    """
    Sammelt alle eindeutigen Fachschlüssel aus allen Jahrgängen.
    Gibt {schluessel: {'text': ..., 'statistik': ..., 'max_wochenstunden': ...}} zurück.
    """
    result: Dict[str, dict] = {}
    for jahrgang_faecher in stundentafel_schulform.get('jahrgaenge', {}).values():
        for fach in jahrgang_faecher:
            schluessel = fach['schluessel']
            if schluessel not in result:
                result[schluessel] = {'text': fach['text'], 'statistik': _asd(fach),
                                      'max_wochenstunden': fach['wochenstunden']}
            else:
                # Höchste Wochenstundenzahl über alle Jahrgänge merken (für Fach-Erstellung)
                if fach['wochenstunden'] > result[schluessel]['max_wochenstunden']:
                    result[schluessel]['max_wochenstunden'] = fach['wochenstunden']
    return result


# ---------------------------------------------------------------------------
# Fächer in der DB sicherstellen
# ---------------------------------------------------------------------------

def _fetch_faecher(base_url: str, session: requests.Session) -> List[dict]:
    resp = session.get(f'{base_url}/faecher', timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def _try_create_fach(base_url: str, session: requests.Session, schluessel: str, text: str,
                     statistik: str) -> Optional[int]:
    """
    Versucht ein Fach anzulegen. Gibt die neue ID zurück, oder None bei Fehler.
    Ungültige Schlüssel werden vom Server abgelehnt → dann None.
    """
    payload = {
        'kuerzel': schluessel,
        'kuerzelStatistik': statistik,
        'bezeichnung': text,
        'aufZeugnis': True,
        'istFremdsprache': False,
        'istSichtbar': True,
        'istPruefungsordnungsRelevant': True,
        'istNachpruefungErlaubt': False,
        'istSchriftlichZK': False,
        'istSchriftlichBA': False,
        'istFHRFach': False,
        'holeAusAltenLernabschnitten': False,
        'istOberstufenFach': False,
        'istMoeglichAlsNeueFremdspracheInSekII': False,
        'sortierung': 32000,
    }
    resp, err = _request(session, 'POST', f'{base_url}/faecher/create', payload=payload)
    if resp is not None and resp.status_code in (200, 201):
        try:
            return resp.json().get('id')
        except Exception:
            pass
    # Response ist bei Fehlerstatus 'falsy', daher explizit auf None prüfen
    code = resp.status_code if resp is not None else 'n/a'
    detail = (resp.text[:100] if resp is not None else err or '').replace('\n', ' ')
    print(f"  ⚠️  Fach '{schluessel}' ({text}): HTTP {code} {detail} → wird übersprungen")
    return None


def _ensure_faecher(
    base_url: str,
    session: requests.Session,
    alle_schluessel: Dict[str, dict],
) -> Dict[str, int]:
    """
    Stellt sicher, dass alle Fächer in der DB vorhanden sind.
    Gibt {schluessel: fach_id} zurück (nur erfolgreich aufgelöste).
    """
    existing = _fetch_faecher(base_url, session)
    existing_by_kuerzel: Dict[str, int] = {f['kuerzel']: f['id'] for f in existing}

    result: Dict[str, int] = {}
    for schluessel, info in alle_schluessel.items():
        if schluessel in existing_by_kuerzel:
            fach_id = existing_by_kuerzel[schluessel]
            print(f"  ✓ Fach '{schluessel}' ({info['text']}) vorhanden (ID {fach_id})")
            result[schluessel] = fach_id
        else:
            fach_id = _try_create_fach(base_url, session, schluessel, info['text'], info['statistik'])
            if fach_id is not None:
                print(f"  ✓ Fach '{schluessel}' ({info['text']}) erstellt (ID {fach_id})")
                result[schluessel] = fach_id

    return result


# ---------------------------------------------------------------------------
# Klassen und Lehrer-Zuweisung
# ---------------------------------------------------------------------------

def _fetch_klasse_detail(base_url: str, session: requests.Session, klasse_id: int) -> Optional[dict]:
    resp, _ = _request(session, 'GET', f'{base_url}/klassen/{klasse_id}', success_codes=(200,))
    if resp is None:
        return None
    try:
        return resp.json()
    except Exception:
        return None


def _fetch_jahrgaenge(base_url: str, session: requests.Session) -> Dict[int, str]:
    """Gibt {jahrgang_id: kuerzel} zurück."""
    resp = session.get(f'{base_url}/jahrgaenge', timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return {j['id']: j['kuerzel'] for j in resp.json() if isinstance(j.get('id'), int)}


def _build_klassen_fach_lehrer(
    base_url: str,
    session: requests.Session,
    klassen_cache: List[dict],
    jahrgang_map: Dict[int, str],
    stundentafel_jahrgaenge: Dict[str, List[dict]],
    faecher_db: Dict[str, int],
    lehrer_faecher: Dict[int, List[str]],
    lehrer_seed: str,
) -> Dict[int, Dict[str, Tuple[int, int]]]:
    """
    Baut pro Klasse eine Zuordnung: fach_schluessel → (fach_id, lehrer_id)

    - Klassenleitung erhält bis zu 2 Fächer, für die sie qualifiziert ist
    - Übrige Fächer gehen an die qualifizierte Lehrkraft mit den wenigsten Stunden
    - Ohne hinterlegte Fächer (lehrer_faecher leer je Lehrkraft) kommen alle in Frage
    - Gleicher lehrer_seed und gleiches Klassenkürzel ergeben dieselbe Verteilung
    """
    klassen_fach_lehrer: Dict[int, Dict[str, Tuple[int, int]]] = {}
    alle_lehrer_ids = list(lehrer_faecher)
    stunden_je_lehrer: Dict[int, int] = {lehrer_id: 0 for lehrer_id in alle_lehrer_ids}

    for klasse_entry in klassen_cache:
        klasse_id = klasse_entry['id']

        detail = _fetch_klasse_detail(base_url, session, klasse_id)
        if detail is None:
            print(f"  ⚠️  Klasse {klasse_id}: API-Fehler, nutze Fallback-Lehrer")
            klassen_leiter_ids = []
        else:
            klassen_leiter_ids = detail.get('klassenLeitungen') or []

        jahrgang_kuerzel = jahrgang_map.get(detail.get('idJahrgang') if detail else None)
        if jahrgang_kuerzel is None:
            # Fallback: aus Cache-Kürzel ableiten (z.B. "05a" → "05")
            raw_kuerzel = klasse_entry.get('kuerzel', '')
            jahrgang_kuerzel = raw_kuerzel[:2] if raw_kuerzel[:2].isdigit() else raw_kuerzel

        # Fächer für diesen Jahrgang laut Stundentafel
        # BK/SB: Stundentafel je Bildungsgang und Halbjahr (berufskolleg.py)
        stunden_faecher = stundentafel_jahrgaenge.get(klasse_entry.get('stundentafel') or jahrgang_kuerzel)
        if not stunden_faecher:
            print(f"  ↷ Klasse {klasse_entry.get('kuerzel')} (Jg {jahrgang_kuerzel}): kein Stundentafel-Eintrag → übersprungen")
            klassen_fach_lehrer[klasse_id] = {}
            continue

        # Nur Fächer nehmen, die erfolgreich in der DB aufgelöst wurden
        gueltige_faecher = [
            f for f in stunden_faecher if f['schluessel'] in faecher_db
        ]
        if not gueltige_faecher:
            klassen_fach_lehrer[klasse_id] = {}
            continue

        # Lehrer-Pool aufbauen
        lehrer_pool = list(alle_lehrer_ids)
        random.Random(f"{lehrer_seed}/{klasse_entry.get('kuerzel')}").shuffle(lehrer_pool)

        # Klassenleiter bestimmen (ersten nehmen, falls vorhanden)
        klassen_leiter_ids = [i for i in klassen_leiter_ids if i in lehrer_faecher]
        klassenleiter_id = klassen_leiter_ids[0] if klassen_leiter_ids else (lehrer_pool[0] if lehrer_pool else None)

        zuordnung: Dict[str, Tuple[int, int]] = {}
        lehrer_je_asd: Dict[str, int] = {}
        leiter_faecher = 0
        for fach in gueltige_faecher:
            schluessel = fach['schluessel']
            fach_id = faecher_db[schluessel]
            wochenstunden = fach['wochenstunden']

            asd = _asd(fach)
            qualifiziert = [i for i in lehrer_pool if asd in lehrer_faecher[i]]
            if asd in lehrer_je_asd:
                lehrer_id = lehrer_je_asd[asd]
            elif leiter_faecher < 2 and klassenleiter_id is not None and (
                    klassenleiter_id in qualifiziert or not qualifiziert):
                lehrer_id = klassenleiter_id
                leiter_faecher += 1
            else:
                kandidaten = qualifiziert or lehrer_pool
                lehrer_id = min(kandidaten, key=lambda i: stunden_je_lehrer.get(i, 0)) if kandidaten else None
            lehrer_je_asd[asd] = lehrer_id
            if lehrer_id is not None:
                stunden_je_lehrer[lehrer_id] = stunden_je_lehrer.get(lehrer_id, 0) + wochenstunden

            # Kursart und Abiturfach nur, wenn die Stundentafel sie vorgibt (BK)
            extra = {k: fach[k] for k in ('kursart', 'abifach') if fach.get(k) is not None}
            zuordnung[schluessel] = (fach_id, lehrer_id, wochenstunden, extra)

        klassen_fach_lehrer[klasse_id] = zuordnung

    return klassen_fach_lehrer


# ---------------------------------------------------------------------------
# Lernabschnitt
# ---------------------------------------------------------------------------

def _create_lernabschnitt(
    base_url: str,
    session: requests.Session,
    schueler_id: int,
    abschnitt: dict,
    klasse: dict,
) -> Tuple[Optional[int], str]:
    """Legt einen Lernabschnitt an. Gibt (id, '') oder (None, Fehlermeldung) zurück."""
    jahr = abschnitt['schuljahr']
    if abschnitt['abschnitt'] == 1:
        anfang, ende = f'{jahr}-08-01', f'{jahr + 1}-01-31'
    else:
        anfang, ende = f'{jahr + 1}-02-01', f'{jahr + 1}-07-31'
    payload = {
        'schuelerID': schueler_id,
        'schuljahresabschnitt': abschnitt['id'],
        'jahrgangID': klasse['idJahrgang'],
        'klassenID': klasse['id'],
        'datumAnfang': anfang,
        'datumEnde': ende,
        'datumZeugnis': ende,
        'istGewertet': True,
        'istWiederholung': abschnitt.get('istWiederholung', False),
    }
    payload.update(abschnitt.get('felder') or {})
    # Ohne Wiederholung, damit kein Lernabschnitt doppelt entsteht
    resp, err = _request(session, 'POST', f'{base_url}/schueler/lernabschnittsdaten',
                         payload=payload, retries=1)
    if resp is not None and resp.status_code in (200, 201):
        return resp.json()['id'], ''
    if resp is None:
        return None, err or 'unbekannt'
    return None, f'HTTP {resp.status_code} {resp.text[:120]}'


def _hat_leistungsdaten(base_url: str, session: requests.Session, lernabschnitt_id: int) -> bool:
    resp, _ = _request(session, 'GET', f'{base_url}/schueler/lernabschnittsdaten/{lernabschnitt_id}',
                       success_codes=(200,))
    return resp is not None and resp.status_code == 200 and bool(resp.json().get('leistungsdaten'))


def _laufbahn(history: List[dict], schueler: dict, id_aktuell: int) -> List[Tuple[dict, dict]]:
    """
    Die Lernabschnitte des Schülers als [(abschnitt, klasse)], ältester zuerst. Der letzte ist
    der eigene Abschnitt (aktuell, bei Abgängern der letzte an der Schule). Davor wird die
    Klasse rückwärts verfolgt, bis zum Schuljahr der Aufnahme.
    """
    index = next((i for i, a in enumerate(history) if a['id'] == schueler.get('idSchuljahresabschnitt')), None)
    if index is None:
        return [({'id': id_aktuell}, {'id': schueler.get('idKlasse')})]
    history = history[:index + 1]
    klasse = next((k for k in history[-1]['klassen'] if k['id'] == schueler.get('idKlasse')), None)
    if klasse is None:
        return [(history[-1], {'id': schueler.get('idKlasse')})]

    result = [(history[-1], klasse)]
    datum = str(schueler.get('aufnahmedatum') or '')
    aufnahme = datum[:4]
    if aufnahme.isdigit() and datum[5:7] < '08':
        aufnahme = str(int(aufnahme) - 1)
    # Neuaufnahmen (Status 0) waren vorher nicht an der Schule
    if schueler.get('statusOverride') == 0 or not aufnahme.isdigit():
        return result

    for abschnitt, danach in zip(reversed(history[:-1]), reversed(history[1:])):
        if abschnitt['schuljahr'] < int(aufnahme):
            break
        # Bei einer Wiederholung war der Schüler im Jahr davor in derselben Klassenstufe
        aufgestiegen = (abschnitt['schuljahr'] != danach['schuljahr']
                        and danach['schuljahr'] != schueler.get('wiederholtSchuljahr'))
        kandidaten = [
            k for k in abschnitt['klassen']
            if (k['folge'] if aufgestiegen else k['kuerzel']) == klasse['kuerzel']
        ]
        if not kandidaten:
            break
        # Mehrere Vorgänger (10a, 10b -> EF): zufällig, aber je Schüler immer gleich
        klasse = random.Random(f"{schueler['id']}/{abschnitt['schuljahr']}").choice(kandidaten)
        result.append((abschnitt, klasse))
    return result[::-1]


# ---------------------------------------------------------------------------
# Cache-Loader
# ---------------------------------------------------------------------------

def _load_cache(filename: str) -> List[dict]:
    path = Path(__file__).parent / filename
    if not path.exists():
        return []
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Hauptfunktion
# ---------------------------------------------------------------------------

def populate_schueler_leistungsdaten(config) -> Tuple[int, int, int]:
    """
    Legt Leistungsdaten für alle Schüler aus .schueler_cache.json an, mit "zeitraum"
    auch die früheren Lernabschnitte. Vorhandene Leistungsdaten bleiben unverändert.
    Fächerzuordnung erfolgt laut Stundentafeln.json für die Schulform der Schule.

    Returns:
        (created, skipped, failed)
    """
    print('\nLade Schüler aus Cache...')
    schueler_list = _load_cache('.schueler_cache.json')
    if not schueler_list:
        print('❌ .schueler_cache.json nicht gefunden. Bitte zuerst --populate-schueler ausführen.')
        return 0, 0, 0

    lehrer_list = _load_cache('.lehrer_cache.json')
    if not lehrer_list:
        print('❌ .lehrer_cache.json nicht gefunden. Bitte zuerst --populate-lehrer ausführen.')
        return 0, 0, len(schueler_list)

    klassen_cache = _load_cache('.klassen_cache.json')
    if not klassen_cache:
        print('❌ .klassen_cache.json nicht gefunden. Bitte zuerst --populate-classes ausführen.')
        return 0, 0, len(schueler_list)

    lehrer_faecher = {l['id']: l.get('faecher') or [] for l in lehrer_list if isinstance(l.get('id'), int)}
    zugangsjahr = {l['id']: l.get('zugangsjahr', 0) for l in lehrer_list if isinstance(l.get('id'), int)}
    if not any(lehrer_faecher.values()):
        print('  ⚠️  Keine Unterrichtsfächer im Cache (--populate-lehrer-qualifikation) → zufällige Zuordnung')

    db = config['database']
    auth = HTTPBasicAuth(db['username'], db['password'])
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"

    # ---------------------------------------------------------------------------
    # Setup-Phase (sequenziell)
    # ---------------------------------------------------------------------------
    print('\nLade Schulstammdaten...')
    try:
        with _create_session(auth) as s:
            stammdaten = s.get(f'{base_url}/schule/stammdaten', timeout=REQUEST_TIMEOUT)
            stammdaten.raise_for_status()
            stammdaten = stammdaten.json()
            id_schuljahresabschnitt = stammdaten['idSchuljahresabschnitt']
            schulform = stammdaten.get('schulform') or stammdaten.get('schulformKuerzel') or 'GY'
            print(f'  Schulform: {schulform}, Schuljahresabschnitt: {id_schuljahresabschnitt}')
            profil = schulprofil(stammdaten)
            katalog = lade_katalog(s, base_url, REQUEST_TIMEOUT)

            # Stundentafel wählen
            stundentafeln = _load_stundentafeln()
            st_schulform = _get_stundentafel_for_schulform(stundentafeln, schulform)
            modul = bildungsgang_modul(schulform)
            if modul:
                # Stundentafel je Bildungsgang, Jahrgang und Halbjahr aus der Klassenhistorie
                st_schulform = modul.stundentafel(_load_cache('.klassen_historie_cache.json'))
                if not st_schulform['jahrgaenge']:
                    print('  ℹ️  Keine Bildungsgänge in .klassen_historie_cache.json → nur Lernabschnitte')
            if st_schulform is None:
                print(f'❌ Keine Stundentafel für Schulform "{schulform}" gefunden.')
                return 0, 0, len(schueler_list)
            print(f'  Stundentafel: {st_schulform.get("bezeichnung", schulform)}')
            if schulform in SCHULFORMEN:
                st_schulform = {**st_schulform, 'jahrgaenge': mit_zweiter_sprache(
                    st_schulform.get('jahrgaenge', {}), beginn_zweite_sprache(profil.gliederung))}

            # Alle Fachschlüssel aus der Stundentafel
            alle_schluessel = _collect_fachschluessel(st_schulform)
            print(f'  Fachschlüssel in Stundentafel: {", ".join(sorted(alle_schluessel))}')

            # Fächer in DB sicherstellen
            print('\nStelle Fächer in der Datenbank sicher...')
            faecher_db = _ensure_faecher(base_url, s, alle_schluessel)
            print(f'  {len(faecher_db)}/{len(alle_schluessel)} Fächer verfügbar')

            if not faecher_db and alle_schluessel:
                print('❌ Keine Fächer verfügbar. Abbruch.')
                return 0, 0, len(schueler_list)

            # Jahrgangsmapping laden
            jahrgang_map = _fetch_jahrgaenge(base_url, s)

            # Frühere Abschnitte gibt es nur, wenn die Historie zum aktuellen Abschnitt passt
            history = _load_cache('.klassen_historie_cache.json')
            if history and history[-1]['id'] != id_schuljahresabschnitt:
                print('  ⚠️  .klassen_historie_cache.json passt nicht zum aktuellen Abschnitt → ohne Historie')
                history = []

            # Klassen-Fach-Lehrer-Zuordnung aufbauen
            print('\nBaue Fach→Lehrer-Zuordnung pro Klasse auf...')
            seed = str(RAND.random())
            aktuell = history[-1]['schuljahr'] if history else None
            abschnitte = history[:-1] + [{'schuljahr': aktuell, 'klassen': klassen_cache}]
            if modul and history:
                # Die Klassen der Historie kennen ihren Bildungsgang, auch im aktuellen Abschnitt
                for abschnitt in history:
                    for klasse in abschnitt['klassen']:
                        klasse['stundentafel'] = modul.stundentafel_schluessel(klasse, abschnitt)
                abschnitte = history
            klassen_fach_lehrer = {}
            for abschnitt in abschnitte:
                klassen_fach_lehrer.update(_build_klassen_fach_lehrer(
                    base_url, s,
                    abschnitt['klassen'], jahrgang_map,
                    st_schulform.get('jahrgaenge', {}),
                    faecher_db,
                    {i: f for i, f in lehrer_faecher.items()
                     if abschnitt['schuljahr'] is None or zugangsjahr[i] <= abschnitt['schuljahr']},
                    f"{seed}/{abschnitt['schuljahr']}",
                ))
            print(f'  {len(klassen_fach_lehrer)} Klassen in {len(abschnitte)} Abschnitt(en)')

    except requests.exceptions.RequestException as exc:
        print(f'❌ Server nicht erreichbar: {exc}')
        return 0, 0, len(schueler_list)

    # ---------------------------------------------------------------------------
    # Parallelphase: Leistungsdaten pro Schüler anlegen
    # ---------------------------------------------------------------------------
    workers_raw = db.get('leistung_workers', os.getenv('SVWS_LEISTUNG_WORKERS', DEFAULT_WORKERS))
    try:
        workers = max(1, min(16, int(workers_raw)))
    except Exception:
        workers = 1

    total = len(schueler_list)
    created = 0
    skipped = 0
    failed = 0

    print(f'\nVerarbeite {total} Schüler mit {workers} Worker(n)...')

    def _felder(schuljahr: int, klasse: dict, schueler: dict) -> Optional[dict]:
        """Organisationsform usw. für einen neuen Lernabschnitt; BK/SB aus dem Bildungsgang der Klasse."""
        if schulform not in OHNE_ALLGEMEINBILDENDE_FORM:
            return lernabschnitt_felder(schuljahr, profil, schueler.get('idFoerderschwerpunkt'),
                                        jahrgang_map.get(klasse.get('idJahrgang')), katalog, klasse)
        if klasse.get('bildungsgang'):
            return modul.lernabschnitt_felder_bk(klasse, schueler.get('idFoerderschwerpunkt'))
        return None

    def process_student(args: Tuple[int, dict]) -> Tuple[int, int, int, List[str]]:
        idx, schueler = args
        lines: List[str] = []

        schueler_id = schueler.get('id')
        vorname = schueler.get('vorname', '')
        nachname = schueler.get('nachname', '')
        klasse_id = schueler.get('idKlasse')
        jahrgang = schueler.get('jahrgangKuerzel', '')
        label = f'[{idx}/{total}] {vorname} {nachname} ({jahrgang})'

        if not isinstance(schueler_id, int):
            lines.append(f'{label}: ⚠️  Ungültige ID im Cache')
            return 0, 0, 1, lines

        session = _get_thread_session(auth)

        resp, _ = _request(session, 'GET', f'{base_url}/schueler/{schueler_id}/lernabschnitte',
                           success_codes=(200,))
        if resp is None or resp.status_code != 200:
            lines.append(f'{label}: ✗ Lernabschnitte konnten nicht geladen werden')
            return 0, 0, 1, lines
        vorhanden = {e.get('schuljahresabschnitt'): e.get('id') for e in resp.json()}

        student_created = 0
        student_skipped = 0
        student_failed = 0
        neue_abschnitte = 0

        ziele = _laufbahn(history, schueler, id_schuljahresabschnitt)
        eigener_abschnitt = ziele[-1][0]['id']
        wiederholt = schueler.get('wiederholtSchuljahr')

        for abschnitt, klasse in ziele:
            ist_wiederholung = bool(wiederholt) and abschnitt.get('schuljahr') == wiederholt
            schwach = bool(wiederholt) and abschnitt.get('schuljahr') == wiederholt - 1
            fach_zuordnung = klassen_fach_lehrer.get(klasse['id'], {})
            if schulform in SCHULFORMEN:
                # von den zweiten Fremdsprachen nur die eigene
                sprache = zweite_sprache(schueler_id, schulform)
                fach_zuordnung = {k: v for k, v in fach_zuordnung.items()
                                  if k not in ZWEITE_SPRACHEN or k == sprache}
            lernabschnitt_id = vorhanden.get(abschnitt['id'])

            if lernabschnitt_id is None:
                if abschnitt['id'] == eigener_abschnitt:
                    lines.append(f"{label}: ↷ Kein Lernabschnitt für Abschnitt {abschnitt['id']}")
                    student_skipped += 1
                    continue
                lernabschnitt_id, fehler = _create_lernabschnitt(
                    base_url, session, schueler_id,
                    {**abschnitt, 'istWiederholung': ist_wiederholung,
                     'felder': _felder(abschnitt['schuljahr'], klasse, schueler)}, klasse)
                if lernabschnitt_id is None:
                    student_failed += 1
                    lines.append(f"{label} - {abschnitt['schuljahr']}/{abschnitt['abschnitt']}: ✗ {fehler}")
                    continue
                neue_abschnitte += 1
                vorhanden_vorher = False
            else:
                vorhanden_vorher = True
                if ist_wiederholung:
                    resp, _ = _request(session, 'PATCH', f'{base_url}/schueler/lernabschnittsdaten/{lernabschnitt_id}',
                                       payload={'istWiederholung': True}, success_codes=(200, 204))
                    if resp is None or resp.status_code not in (200, 204):
                        student_failed += 1
                        lines.append(f'{label}: ✗ Wiederholung konnte nicht gesetzt werden')

            if vorhanden_vorher and fach_zuordnung and _hat_leistungsdaten(base_url, session, lernabschnitt_id):
                student_skipped += len(fach_zuordnung)
                continue

            if not fach_zuordnung:
                if abschnitt['id'] == eigener_abschnitt:
                    lines.append(f'{label}: ↷ Keine Fachzuordnung für Klasse {klasse_id}')
                    student_skipped += 1
                continue

            payload = []
            for fach_id, lehrer_id, wochenstunden, extra in fach_zuordnung.values():
                fehlstunden_gesamt = RAND.randint(0, 10)
                payload.append({
                    'lernabschnittID': lernabschnitt_id,
                    'fachID': fach_id,
                    'lehrerID': lehrer_id,
                    'wochenstunden': wochenstunden,
                    'aufZeugnis': True,
                    'note': _random_note(schwach),
                    'istGemahnt': False,
                    'istEpochal': False,
                    'fehlstundenGesamt': fehlstunden_gesamt,
                    'fehlstundenUnentschuldigt': RAND.randint(0, min(3, fehlstunden_gesamt)),
                    **extra,
                })

            resp, err = _request(
                session, 'POST',
                f'{base_url}/schueler/leistungsdaten/create/multiple',
                payload=payload,
            )
            if resp is not None and resp.status_code in (200, 201):
                student_created += len(payload)
            else:
                student_failed += len(payload)
                detail = (resp.text[:120].replace('\n', ' ') if resp is not None else err) or 'unbekannt'
                lines.append(f'{label}: ✗ Leistungsdaten: {detail}')

        if student_failed == 0:
            lines.append(
                f'{label}: ✓ {student_created} erstellt, {student_skipped} übersprungen, '
                f'{neue_abschnitte} frühere Lernabschnitte'
            )

        return student_created, student_skipped, student_failed, lines

    try:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            for loc_created, loc_skipped, loc_failed, lines in executor.map(
                process_student,
                enumerate(schueler_list, start=1),
            ):
                created += loc_created
                skipped += loc_skipped
                failed += loc_failed
                for line in lines:
                    print(line)
    finally:
        _close_all_sessions()

    print(f'\nErgebnis: {created} erstellt, {skipped} übersprungen, {failed} fehlgeschlagen')
    if failed == 0:
        print('✓ Leistungsdaten erfolgreich angelegt!')
    else:
        print(f'⚠️  {failed} Leistungsdaten konnten nicht angelegt werden')

    return created, skipped, failed


if __name__ == '__main__':
    from check_server import load_config
    cfg = load_config()
    populate_schueler_leistungsdaten(cfg)
