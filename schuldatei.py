#!/usr/bin/env python3
"""
Zugriff auf die Schuldatei NRW.

Reihenfolge: gespeicherter Abruf der letzten 24 Stunden, neuer Abruf, älterer
Zwischenstand, und zuletzt der Stand aus dem Repository (katalogdaten/schuldatei/).

    python schuldatei.py --stand-speichern    # Stand im Repository erneuern
"""

import gzip
import json
import re
import time
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

import requests

BASE_URL = "https://www.schulministerium.nrw.de/BiPo/Schuldatei/SchuldateiDatenService/export/json"
CACHE_FILE = Path(__file__).parent / '.schuldatei_konten_cache.json'
CACHE_MAX_AGE_SECONDS = 24 * 60 * 60
STAND_DIR = Path(__file__).parent / 'katalogdaten' / 'schuldatei'
ALLINONE = Path(__file__).parent / 'katalogdaten' / 'allinone.json'

ART_SCHULE = '1'
ART_TESTSCHULE = '15'
KENNUNG_TESTSCHULEN = 'Mockingfactory'
MERKMAL_GANZTAGSBETRIEB = 32
CODEKEY_EMAIL, CODEKEY_TELEFON, CODEKEY_FAX, CODEKEY_WEB = '01', '02', '04', '09'


def _download(name: str) -> bytes:
    response = requests.get(f'{BASE_URL}/{name}', timeout=300)
    response.raise_for_status()
    return response.content


def _konten(content: bytes) -> list:
    return json.loads(content)['organisationseinheit']


def _stand_datum() -> str:
    path = STAND_DIR / 'stand.txt'
    return path.read_text(encoding='utf-8').strip() if path.exists() else 'unbekannt'


@lru_cache(maxsize=1)
def load_konten() -> list:
    """
    Die Organisationseinheiten der Schuldatei.

    Raises:
        RuntimeError: wenn weder ein Abruf noch ein gespeicherter Stand vorliegt
    """
    cached = CACHE_FILE.exists()
    if cached and time.time() - CACHE_FILE.stat().st_mtime <= CACHE_MAX_AGE_SECONDS:
        return _konten(CACHE_FILE.read_bytes())
    try:
        print("Lade Schuldatei (ca. 30 MB)...")
        content = _download('konten')
        konten = _konten(content)  # nur gültige Antworten speichern
        CACHE_FILE.write_bytes(content)
        return konten
    except (requests.exceptions.RequestException, ValueError, KeyError) as e:
        print(f"⚠ Die Schuldatei ist nicht erreichbar: {e}")
        if cached:
            print("  Verwende den zuletzt abgerufenen Stand.")
            return _konten(CACHE_FILE.read_bytes())
        stand = STAND_DIR / 'konten.json.gz'
        if not stand.exists():
            raise RuntimeError("Die Schuldatei ist nicht erreichbar und es liegt kein Stand im Repository.") from e
        print(f"  Verwende den Stand aus dem Repository vom {_stand_datum()}.")
        return _konten(gzip.decompress(stand.read_bytes()))


def speichere_stand() -> None:
    """Ruft Konten und Kataloge ab und legt sie gepackt im Repository ab."""
    konten, katalog = _download('konten'), _download('katalog')
    anzahl = len(_konten(konten))
    json.loads(katalog)['katalog']
    STAND_DIR.mkdir(exist_ok=True)
    # mtime=0: gleicher Inhalt ergibt die gleiche Datei
    (STAND_DIR / 'konten.json.gz').write_bytes(gzip.compress(konten, 9, mtime=0))
    (STAND_DIR / 'katalog.json.gz').write_bytes(gzip.compress(katalog, 9, mtime=0))
    (STAND_DIR / 'stand.txt').write_text(date.today().isoformat() + '\n', encoding='utf-8')
    print(f"✓ Stand mit {anzahl} Organisationseinheiten in {STAND_DIR} gespeichert")


def current(entries) -> list:
    """Die unbefristet gültigen Einträge einer Liste der Schuldatei."""
    return [e for e in entries or [] if e.get('gueltigbis', '').endswith('9999')]


def schulform_wert(oe: dict, code: str = 'Schulform') -> str:
    for entry in current(oe['grunddaten'].get('schulform')):
        if entry['schulformcode'] == code:
            return entry['schulformwert']
    return ''


def hauptadresse(oe: dict) -> Optional[dict]:
    adressen = current(oe.get('adressen'))
    return next((a for a in adressen if a.get('hauptstandortadresse') == '1'), adressen[0] if adressen else None)


def erreichbarkeiten(oe: dict) -> dict:
    return {e['codekey']: e['codewert'] for e in current(oe.get('erreichbarkeiten'))}


def ist_aktive_schule(oe: dict) -> bool:
    return oe['oeart'] == ART_SCHULE and oe['aufloesung'].endswith('9999')


def finde(schulnummer) -> Optional[dict]:
    return next((o for o in load_konten() if o['schulnummer'] == str(schulnummer)), None)


def testschulen() -> List[int]:
    """Die Schulnummern der Testschulen der MockFactory."""
    return sorted(
        int(o['schulnummer']) for o in load_konten()
        if o['oeart'] == ART_TESTSCHULE and o.get('amtsbez3') == KENNUNG_TESTSCHULEN
    )


def split_strasse(strasse: str):
    """Zerlegt z.B. 'Briller Str. 187a' in Straßenname, Hausnummer und Zusatz."""
    match = re.match(r'^(.*?)\s+(\d+)\s*(.*)$', strasse.strip())
    if not match:
        return strasse.strip(), None, None
    name, nummer, zusatz = match.groups()
    return name, nummer, zusatz or None


@lru_cache(maxsize=1)
def _schulform_ids() -> dict:
    """Schulformschlüssel der Schuldatei -> (ID, Kürzel) aus dem Katalog."""
    with open(ALLINONE, 'r', encoding='utf-8') as f:
        daten = json.load(f)['Schulform']['daten']
    return {e['historie'][-1]['schluessel']: (e['historie'][-1]['id'], e['historie'][-1]['kuerzel']) for e in daten}


def eigene_schule_eintrag(stammdaten: dict) -> dict:
    """Eintrag der eigenen Schule für den Katalog "Schulen", z.B. als Stammschule der Lehrkräfte."""
    nummer = str(stammdaten.get('schulNr'))
    name = ' '.join(t.strip() for t in (stammdaten.get(f'bezeichnung{i}') for i in (1, 2, 3)) if t and t.strip())
    ids = {kuerzel: id_ for id_, kuerzel in _schulform_ids().values()}
    return {
        'kuerzel': None,
        'kurzbezeichnung': 'Eigene Schule',
        'schulnummerStatistik': nummer,
        'name': name[:120] or f'Schule {nummer}',
        'idSchulform': ids.get(stammdaten.get('schulform')),
        'strassenname': stammdaten.get('strassenname') or None,
        'hausnummer': stammdaten.get('hausnummer') or None,
        'zusatzHausnummer': stammdaten.get('hausnummerZusatz') or None,
        'plz': stammdaten.get('plz') or None,
        'ort': stammdaten.get('ort') or None,
        'telefon': stammdaten.get('telefon') or None,
        'fax': stammdaten.get('fax') or None,
        'email': stammdaten.get('email') or None,
        'schulleiter': None,
        'sortierung': 1,
        'istSichtbar': True,
    }


def katalog_schulen(config: dict, schulnummer: int) -> List[dict]:
    """
    Einträge für den Katalog "Schulen": aktive Schulen der gewählten Regionen.

    Ohne "schulenKatalog" in der config.json sind das die Schulen des Kreises,
    in dem die eigene Schule liegt.
    """
    einstellung = config.get('schulenKatalog') or {}
    regionen = einstellung.get('regionalschluessel')
    if not regionen:
        eigene = finde(schulnummer)
        adresse = hauptadresse(eigene) if eigene else None
        regionen = [(adresse or {}).get('regionalschluessel', '')[:5] or '05124']  # Wuppertal
    if not isinstance(regionen, list) or not all(isinstance(r, str) and r.isdigit() for r in regionen):
        raise ValueError('"schulenKatalog.regionalschluessel" muss eine Liste von Ziffernfolgen sein')
    schulformen = einstellung.get('schulformen')
    ids = _schulform_ids()

    eintraege = []
    for oe in load_konten():
        if not ist_aktive_schule(oe) or oe['schulnummer'] == str(schulnummer):
            continue
        adresse = hauptadresse(oe)
        if adresse is None or not adresse.get('regionalschluessel', '').startswith(tuple(regionen)):
            continue
        schulform = ids.get(schulform_wert(oe))
        if schulform is None or (schulformen and schulform[1] not in schulformen):
            continue
        strasse, hausnummer, zusatz = split_strasse(adresse['strasse'])
        kontakt = erreichbarkeiten(oe)
        name = ' '.join(t.strip() for t in (oe['amtsbez1'], oe['amtsbez2'], oe['amtsbez3']) if t and t.strip())
        eintraege.append({
            'kuerzel': None,
            'kurzbezeichnung': oe['grunddaten'].get('kurzbezeichnung') or None,
            'schulnummerStatistik': oe['schulnummer'],
            'name': name[:120].strip() or None,  # mehr nimmt der Server nicht
            'idSchulform': schulform[0],
            'strassenname': strasse or None,
            'hausnummer': hausnummer,
            'zusatzHausnummer': zusatz,
            'plz': adresse.get('postleitzahl') or None,
            'ort': adresse.get('ort') or None,
            'telefon': kontakt.get(CODEKEY_TELEFON),
            'fax': kontakt.get(CODEKEY_FAX),
            'email': kontakt.get(CODEKEY_EMAIL),
            'schulleiter': None,
            'sortierung': 32000,
            'istSichtbar': True,
        })
    return sorted(eintraege, key=lambda e: (e['kurzbezeichnung'] or '', e['schulnummerStatistik']))


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Schuldatei NRW')
    parser.add_argument('--stand-speichern', action='store_true',
                        help='Aktuellen Stand abrufen und im Repository ablegen')
    if parser.parse_args().stand_speichern:
        speichere_stand()
    else:
        parser.print_help()
