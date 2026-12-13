#!/usr/bin/env python3
"""
Anlegen der Testschulen (Schulnummern 590000-599999) aus der Schuldatei.

Der SVWS-Server kann diese Schulen nicht direkt anlegen (init liefert 404).
Deshalb wird das Schema mit einer echten Schule gleicher Schulform
initialisiert. Danach werden Schulnummer, Name, Adresse und Kontaktdaten
direkt in der Datenbank durch die Angaben der Testschule ersetzt.
"""

import requests
import urllib3

from schuldatei import (
    CODEKEY_EMAIL, CODEKEY_FAX, CODEKEY_TELEFON, CODEKEY_WEB, MERKMAL_GANZTAGSBETRIEB,
    current, erreichbarkeiten, finde, hauptadresse, ist_aktive_schule, load_konten,
    schulform_wert, split_strasse,
)

# Disable SSL warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

MAX_TEMPLATE_ATTEMPTS = 5


def is_testschule(schulnummer):
    """True, wenn die Schulnummer im Bereich der Testschulen liegt."""
    return 590000 <= int(schulnummer) <= 599999


def find_templates(oes, testschule):
    """
    Schulnummern echter, nicht aufgelöster Schulen mit gleicher Schulform,
    die am besten passenden zuerst (gleiche SchulformASD, dann gleiche Schulart).
    """
    wanted = {code: schulform_wert(testschule, code) for code in ('Schulform', 'SchulformASD', 'Schulart')}
    candidates = []
    for oe in oes:
        if not ist_aktive_schule(oe):
            continue
        if schulform_wert(oe, 'Schulform') != wanted['Schulform']:
            continue
        if schulform_wert(oe, 'SchulformASD') != wanted['SchulformASD']:
            continue
        candidates.append((schulform_wert(oe, 'Schulart') != wanted['Schulart'], oe['schulnummer']))
    return [int(schulnummer) for _, schulnummer in sorted(candidates)]


def schuldaten(testschule):
    """Die Werte für die Tabellen EigeneSchule und EigeneSchule_Teilstandorte."""
    adresse = hauptadresse(testschule)
    if adresse is None:
        raise RuntimeError("Die Testschule hat in der Schuldatei keine gültige Adresse.")
    strasse, hausnummer, zusatz = split_strasse(adresse['strasse'])
    kontakt = erreichbarkeiten(testschule)
    grunddaten = testschule['grunddaten']
    nummer = testschule['schulnummer']
    ganztag = any(m['merkmal'] == MERKMAL_GANZTAGSBETRIEB for m in current(testschule.get('merkmal')))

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
    from init_database import init_schule

    schulnummer = int(config['database']['schulnummer'])
    try:
        oes = load_konten()
        testschule = finde(schulnummer)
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
            if init_schule(template_config):
                break
        else:
            print("✗ Mit keiner Vorlage-Schule konnte initialisiert werden.")
            return False

        _rewrite_school(config, schule, anschrift)
        return _refresh_and_verify(config, schulnummer)
    except Exception as e:
        print(f"✗ Testschule konnte nicht angelegt werden: {e}")
        return False
