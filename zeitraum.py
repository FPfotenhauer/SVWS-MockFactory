#!/usr/bin/env python3
"""
Zeitraum der Datenbank aus der config.json:

    "zeitraum": {"schuljahr": 2025, "abschnitt": 1, "jahreZurueck": 4}

schuljahr/abschnitt ist der Stand der Datenbank (aktueller Abschnitt der Schule),
jahreZurueck die Anzahl der Schuljahre davor, jeweils ab dem 1. Halbjahr.
Ohne "zeitraum" bleibt die Datenbank im Abschnitt, den der Init angelegt hat.
"""

from datetime import date
from typing import NamedTuple, Optional

import requests
import urllib3

# Disable SSL warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

MAX_JAHRE_ZURUECK = 20
REQUEST_TIMEOUT = 60


class Zeitraum(NamedTuple):
    schuljahr: int
    abschnitt: int
    jahre_zurueck: int

    @property
    def ziel(self):
        return (self.schuljahr, self.abschnitt)

    @property
    def start(self):
        return (self.schuljahr - self.jahre_zurueck, 1)


def lies_zeitraum(config) -> Optional[Zeitraum]:
    """
    Liest und prüft den Block "zeitraum". Ohne Block None.

    Raises:
        ValueError: bei fehlenden oder ungültigen Angaben
    """
    block = config.get('zeitraum')
    if block is None:
        return None
    if not isinstance(block, dict):
        raise ValueError('"zeitraum" muss ein Objekt sein')
    unbekannt = set(block) - {'schuljahr', 'abschnitt', 'jahreZurueck'}
    if unbekannt:
        raise ValueError(f'"zeitraum" enthält unbekannte Angaben: {", ".join(sorted(unbekannt))}')

    def zahl(name, minimum, maximum, default=None):
        wert = block.get(name, default)
        if type(wert) is not int or not minimum <= wert <= maximum:
            raise ValueError(f'"zeitraum.{name}" muss eine ganze Zahl von {minimum} bis {maximum} sein')
        return wert

    return Zeitraum(
        schuljahr=zahl('schuljahr', 2000, 2100),
        abschnitt=zahl('abschnitt', 1, 2, default=1),
        jahre_zurueck=zahl('jahreZurueck', 0, MAX_JAHRE_ZURUECK, default=0),
    )


def bezugsdatum(config) -> date:
    """
    Das "heute" der Datenbank, für Alter, Aufnahme- und Vertragsdaten. Liegt das
    echte Datum im Zielabschnitt, gilt es, sonst der 1. Oktober bzw. 1. April.
    """
    zeitraum = lies_zeitraum(config)
    heute = date.today()
    if zeitraum is None:
        return heute
    jahr = zeitraum.schuljahr
    if zeitraum.abschnitt == 1:
        return heute if date(jahr, 8, 1) <= heute <= date(jahr + 1, 1, 31) else date(jahr, 10, 1)
    return heute if date(jahr + 1, 2, 1) <= heute <= date(jahr + 1, 7, 31) else date(jahr + 1, 4, 1)


def beginn_historie(config) -> date:
    """Erster Tag des frühesten Schuljahres; ohne "zeitraum" das heutige Datum."""
    zeitraum = lies_zeitraum(config)
    return date.today() if zeitraum is None else date(zeitraum.start[0], 8, 1)


def richte_zeitraum_ein(config) -> bool:
    """
    Legt die Schuljahresabschnitte vom Beginn der Historie bis zum Zielabschnitt an
    und schaltet die Schule auf den Zielabschnitt. Kann wiederholt werden.
    Angelegte Abschnitte lassen sich nicht wieder löschen.

    Returns:
        bool: True bei Erfolg oder ohne "zeitraum", sonst False
    """
    zeitraum = lies_zeitraum(config)
    if zeitraum is None:
        return True

    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = (db['username'], db['password'])
    session.verify = False

    def stammdaten():
        response = session.get(f'{base_url}/schule/stammdaten', timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def abschnitte():
        return {(a['schuljahr'], a['abschnitt']): a['id'] for a in stammdaten()['abschnitte']}

    def anlegen(richtung):
        return session.post(f'{base_url}/schule/schuljahresabschnitte/{richtung}', timeout=REQUEST_TIMEOUT)

    def umschalten(id_abschnitt):
        response = session.patch(f'{base_url}/schule/stammdaten',
                                 json={'idSchuljahresabschnitt': id_abschnitt}, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()

    print(f"\nRichte den Zeitraum ein: {zeitraum.start[0]}/1 bis {zeitraum.schuljahr}/{zeitraum.abschnitt}")
    try:
        vorhandene = abschnitte()
        while min(vorhandene) > zeitraum.start:
            anlegen('vor-erstem').raise_for_status()
            vorhandene = abschnitte()

        while max(vorhandene) < zeitraum.ziel:
            response = anlegen('nach-letztem')
            if response.status_code == 400:
                # Höchstens 3 Abschnitte hinter dem aktuellen: erst weiterschalten
                umschalten(vorhandene[max(vorhandene)])
                response = anlegen('nach-letztem')
            response.raise_for_status()
            vorhandene = abschnitte()

        umschalten(vorhandene[zeitraum.ziel])
        if stammdaten()['idSchuljahresabschnitt'] != vorhandene[zeitraum.ziel]:
            print("✗ Die Schule wurde nicht auf den Zielabschnitt umgeschaltet.")
            return False
    except requests.exceptions.RequestException as e:
        detail = e.response.text[:200] if getattr(e, 'response', None) is not None else ''
        print(f"✗ Zeitraum konnte nicht eingerichtet werden: {e} {detail}")
        return False

    print(f"✓ Aktueller Abschnitt: {zeitraum.schuljahr}/{zeitraum.abschnitt}, "
          f"{len(vorhandene)} Abschnitte vorhanden")
    return True
