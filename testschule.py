#!/usr/bin/env python3
"""
Anlegen der Testschulen (Schulnummern 590000-599999) aus der Schuldatei.

Der SVWS-Server kann diese Schulen nicht direkt anlegen (init liefert 404).
Deshalb wird das Schema mit einer echten Schule gleicher Schulform
initialisiert. Danach werden Schulnummer, Name, Adresse und Kontaktdaten
direkt in der Datenbank durch die Angaben der Testschule ersetzt.
"""

import json
import re
import time
from pathlib import Path

import requests
import urllib3

# Disable SSL warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

URL_KONTEN = "https://www.schulministerium.nrw.de/BiPo/Schuldatei/SchuldateiDatenService/export/json/konten"
CACHE_FILE = Path(__file__).parent / '.schuldatei_konten_cache.json'
CACHE_MAX_AGE_SECONDS = 24 * 60 * 60

ART_SCHULE = '1'
MERKMAL_GANZTAGSBETRIEB = 32
CODEKEY_EMAIL, CODEKEY_TELEFON, CODEKEY_FAX, CODEKEY_WEB = '01', '02', '04', '09'
MAX_TEMPLATE_ATTEMPTS = 5


def is_testschule(schulnummer):
    """True, wenn die Schulnummer im Bereich der Testschulen liegt."""
    return 590000 <= int(schulnummer) <= 599999


def load_konten():
    """
    Liefert die Organisationseinheiten der Schuldatei. Der Abruf wird einen Tag
    lang zwischengespeichert; schlägt er fehl, wird ein älterer Stand verwendet.
    """
    cached = CACHE_FILE.exists()
    if not cached or time.time() - CACHE_FILE.stat().st_mtime > CACHE_MAX_AGE_SECONDS:
        try:
            print("Lade Schuldatei (ca. 30 MB)...")
            response = requests.get(URL_KONTEN, timeout=300)
            response.raise_for_status()
            response.json()['organisationseinheit']  # nur gültige Antworten speichern
            CACHE_FILE.write_bytes(response.content)
        except (requests.exceptions.RequestException, ValueError, KeyError) as e:
            if not cached:
                raise RuntimeError(f"Die Schuldatei kann nicht abgerufen werden: {e}") from e
            print(f"⚠ Abruf fehlgeschlagen, verwende den gespeicherten Stand: {e}")
    with open(CACHE_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)['organisationseinheit']


def _current(entries):
    """Die unbefristet gültigen Einträge einer Liste der Schuldatei."""
    return [e for e in entries or [] if e.get('gueltigbis', '').endswith('9999')]


def _schulform(oe, code):
    for entry in _current(oe['grunddaten'].get('schulform')):
        if entry['schulformcode'] == code:
            return entry['schulformwert']
    return ''


def find_templates(oes, testschule):
    """
    Schulnummern echter, nicht aufgelöster Schulen mit gleicher Schulform,
    die am besten passenden zuerst (gleiche SchulformASD, dann gleiche Schulart).
    """
    wanted = {code: _schulform(testschule, code) for code in ('Schulform', 'SchulformASD', 'Schulart')}
    candidates = []
    for oe in oes:
        if oe['oeart'] != ART_SCHULE or not oe['aufloesung'].endswith('9999'):
            continue
        if _schulform(oe, 'Schulform') != wanted['Schulform']:
            continue
        if _schulform(oe, 'SchulformASD') != wanted['SchulformASD']:
            continue
        candidates.append((_schulform(oe, 'Schulart') != wanted['Schulart'], oe['schulnummer']))
    return [int(schulnummer) for _, schulnummer in sorted(candidates)]


def _split_strasse(strasse):
    """Zerlegt z.B. 'Briller Str. 187a' in Straßenname, Hausnummer und Zusatz."""
    match = re.match(r'^(.*?)\s+(\d+)\s*(.*)$', strasse.strip())
    if not match:
        return strasse.strip(), None, None
    name, nummer, zusatz = match.groups()
    return name, nummer, zusatz or None


def schuldaten(testschule):
    """Die Werte für die Tabellen EigeneSchule und EigeneSchule_Teilstandorte."""
    adressen = _current(testschule.get('adressen'))
    if not adressen:
        raise RuntimeError("Die Testschule hat in der Schuldatei keine gültige Adresse.")
    adresse = next((a for a in adressen if a.get('hauptstandortadresse') == '1'), adressen[0])
    strasse, hausnummer, zusatz = _split_strasse(adresse['strasse'])
    kontakt = {e['codekey']: e['codewert'] for e in _current(testschule.get('erreichbarkeiten'))}
    grunddaten = testschule['grunddaten']
    nummer = testschule['schulnummer']
    ganztag = any(m['merkmal'] == MERKMAL_GANZTAGSBETRIEB for m in _current(testschule.get('merkmal')))

    anschrift = {
        'Strassenname': strasse,
        'HausNr': hausnummer,
        'HausNrZusatz': zusatz,
        'PLZ': adresse['postleitzahl'],
        'Ort': adresse['ort'],
    }
    schule = {
        'SchulNr': int(nummer),
        'Bezeichnung1': testschule['amtsbez1'] or None,
        'Bezeichnung2': testschule['amtsbez2'] or None,
        'Bezeichnung3': testschule['amtsbez3'] or None,
        'SchultraegerArt': grunddaten.get('artdertraegerschaft') or None,
        'SchultraegerNr': grunddaten.get('schultraegernummer') or None,
        **anschrift,
        # Die Testschulen haben meist keine Erreichbarkeiten, dann Testwerte
        'Telefon': kontakt.get(CODEKEY_TELEFON, '012345-6876876'),
        'Fax': kontakt.get(CODEKEY_FAX, '012345-766766'),
        'Email': kontakt.get(CODEKEY_EMAIL, f'{nummer}@schule.example.com'),
        'WebAdresse': kontakt.get(CODEKEY_WEB, 'https://meineschule.de'),
        'Ganztags': '+' if ganztag else '-',
    }
    return schule, anschrift


def _connect(config):
    """Verbindung zur MariaDB des SVWS-Servers auf dem Schema der Konfiguration."""
    try:
        import pymysql
    except ImportError as e:
        raise RuntimeError("Für Testschulen wird PyMySQL benötigt: pip install -r requirements.txt") from e
    db = config['database']
    try:
        return pymysql.connect(
            host=db.get('mariadbhost') or db['server'],
            port=int(db.get('mariadbport') or 3306),
            user=db['mariadbroot'],
            password=db['mariadbdbrootpassword'],
            database=db['schema'],
            charset='utf8mb4',
        )
    except pymysql.MySQLError as e:
        raise RuntimeError(f"Keine Verbindung zur Datenbank: {e}") from e


def _update(cursor, table, values):
    columns = ', '.join(f'`{column}` = %s' for column in values)
    cursor.execute(f'UPDATE `{table}` SET {columns}', list(values.values()))


def _rewrite_school(config, schule, anschrift):
    connection = _connect(config)
    try:
        with connection.cursor() as cursor:
            _update(cursor, 'EigeneSchule', schule)
            _update(cursor, 'EigeneSchule_Teilstandorte', anschrift)
        connection.commit()
    finally:
        connection.close()


def _refresh_and_verify(config, schulnummer):
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    auth = (db['username'], db['password'])

    # Stand der Schuldatei des Schemas holen, der ausgelieferte enthält die Testschulen ggf. nicht
    response = requests.post(f"{base_url}/schuldatei/abruf/0", auth=auth, verify=False, timeout=600)
    if response.status_code != 200:
        print(f"⚠ Schuldatei konnte nicht abgerufen werden: HTTP {response.status_code}")

    response = requests.get(f"{base_url}/schule/stammdaten", auth=auth, verify=False, timeout=30)
    response.raise_for_status()
    stammdaten = response.json()
    if stammdaten['schulNr'] != schulnummer:
        print(f"✗ Der Server meldet die Schulnummer {stammdaten['schulNr']} statt {schulnummer}.")
        return False
    print(f"✓ Testschule {schulnummer} angelegt: {stammdaten['bezeichnung1']} ({stammdaten['schulform']})")
    return True


def init_testschule(config):
    """
    Initialisiert das (leere) Schema mit der Testschule aus der Konfiguration.

    Returns:
        bool: True bei Erfolg, sonst False
    """
    from init_database import init_database

    schulnummer = int(config['database']['schulnummer'])
    try:
        oes = load_konten()
        testschule = next((o for o in oes if o['schulnummer'] == str(schulnummer)), None)
        if testschule is None:
            print(f"✗ Die Testschule {schulnummer} ist nicht in der Schuldatei.")
            return False
        templates = find_templates(oes, testschule)
        if not templates:
            print(f"✗ Keine Vorlage-Schule mit passender Schulform für {schulnummer} gefunden.")
            return False
        schule, anschrift = schuldaten(testschule)
        _connect(config).close()  # vor dem Init prüfen, sonst bliebe die Vorlage stehen

        for template in templates[:MAX_TEMPLATE_ATTEMPTS]:
            print(f"\nInitialisiere mit der Vorlage-Schule {template}...")
            template_config = {**config, 'database': {**config['database'], 'schulnummer': template}}
            # Die mit dem Server ausgelieferte Schuldatei kennt nicht jede Schule, dann die nächste
            if init_database(template_config):
                break
        else:
            print("✗ Mit keiner Vorlage-Schule konnte initialisiert werden.")
            return False

        _rewrite_school(config, schule, anschrift)
        return _refresh_and_verify(config, schulnummer)
    except Exception as e:
        print(f"✗ Testschule konnte nicht angelegt werden: {e}")
        return False
