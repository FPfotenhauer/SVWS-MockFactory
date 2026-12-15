"""
Organisationsform, Klassenart, Schulgliederung und Förderschwerpunkt für Klassen
und Lernabschnitte (allgemeinbildende Schulformen).

Ganztag, Gliederung und Förderschwerpunkte der Schule kommen aus der Schuldatei.
Die Katalog-IDs aus allinone.json sind je Schuljahr versioniert.
"""

import json
import random
from functools import lru_cache
from pathlib import Path
from typing import Dict, NamedTuple, Optional, Tuple

import requests

from pruefungsordnung import OHNE_KATALOG, STANDARD, variante, waehle
from schuldatei import MERKMAL_GANZTAGSBETRIEB, current, finde

REQUEST_TIMEOUT = 20
ALLINONE = Path(__file__).parent / 'katalogdaten' / 'allinone.json'

# Schulformen mit eigenen Katalogen für die Organisationsform
OHNE_ALLGEMEINBILDENDE_FORM = {'BK', 'SB', 'WB'}


def bildungsgang_modul(schulform: str):
    """Das Modul für Schulformen mit Klassen nach Bildungsgängen (BK, SB, WB), sonst None."""
    if schulform in ('BK', 'SB'):
        import berufskolleg
        return berufskolleg
    if schulform == 'WB':
        import weiterbildungskolleg
        return weiterbildungskolleg
    return None

FOERDERSCHULEN = {'S', 'SG', 'SR', 'KS', 'WF'}
# Anteil der Schüler mit Förderschwerpunkt an anderen Schulen (Gemeinsames Lernen)
ANTEIL_GEMEINSAMES_LERNEN = 0.05
OFFENER_GANZTAG = {'G', 'PS'}

# Gliederungen, die für die ganze Schule gelten. Andere Einträge der Schuldatei sind
# zusätzliche Bildungsgänge einzelner Klassen.
SCHULWEITE_GLIEDERUNGEN = {
    'G': ('GMS', 'EVB', 'RKB'),
    'GY': ('GY9', 'GY8'),
    'R': ('R01',),
}
# Gliederung, wenn die Schuldatei keine nennt und die Standardgliederung (***) nicht zulässig ist
STANDARD_GLIEDERUNG = {'KS': 'AB'}
# Waldorfschulen melden nur den Fremdsprachenunterricht: erster Jahrgang der beiden Sprachen
NUR_FREMDSPRACHEN = {'FW': '01', 'WF': '05'}
# Schulformen, deren Gliederung vom Jahrgang abhängt
GLIEDERUNG_JE_JAHRGANG = {
    'HI': {'07': 'H01', '08': 'H01', '09': 'H01', '10': 'H01',   # Berufsgrundbildung
           '11': 'H02', '12': 'H02'},                             # Berufsausbildung
}


class Schulprofil(NamedTuple):
    schulform: str
    ganztag: bool = False
    gliederung: Optional[str] = None
    foerderschwerpunkte: Tuple[str, ...] = ()


def schulprofil(stammdaten: dict) -> Schulprofil:
    """Profil der Schule laut Schuldatei; ohne Eintrag nur die Schulform."""
    schulform = (stammdaten.get('schulform') or '').upper()
    try:
        oe = finde(stammdaten.get('schulNr'))
    except RuntimeError as e:
        print(f"⚠ Schulprofil nicht verfügbar: {e}")
        oe = None
    if oe is None:
        return Schulprofil(schulform, gliederung=STANDARD_GLIEDERUNG.get(schulform))

    gliederungen = current(oe.get('gliederung'))
    codes = {g['gliederung'] for g in gliederungen}
    return Schulprofil(
        schulform=schulform,
        ganztag=any(m['merkmal'] == MERKMAL_GANZTAGSBETRIEB for m in current(oe.get('merkmal'))),
        gliederung=next((c for c in SCHULWEITE_GLIEDERUNGEN.get(schulform, ()) if c in codes),
                        STANDARD_GLIEDERUNG.get(schulform)),
        foerderschwerpunkte=tuple(sorted({g['foerderschwerpunkt'] for g in gliederungen if g['foerderschwerpunkt']})),
    )


def id_organisationsform(schuljahr: int, profil: Schulprofil) -> int:
    """Halbtag, offener oder gebundener Ganztag (Katalog AllgemeinbildendOrganisationsformen)."""
    if profil.ganztag and profil.schulform in OFFENER_GANZTAG:
        return 3004000
    basis = 3002000 if profil.ganztag else 3001000
    return basis + 1 if schuljahr >= 2023 else basis


def id_klassenart(schuljahr: int) -> int:
    """Regelklasse (Katalog Klassenart)."""
    if schuljahr >= 2024:
        return 7002
    return 7001 if schuljahr == 2023 else 7000


@lru_cache(maxsize=1)
def _gliederungen() -> list:
    with open(ALLINONE, 'r', encoding='utf-8') as f:
        return [h for e in json.load(f)['Schulgliederung']['daten'] for h in e['historie']]


def id_schulgliederung(schuljahr: int, profil: Schulprofil, jahrgang: Optional[str] = None) -> Optional[int]:
    """Die im Schuljahr gültige ID der Gliederung der Schule, sonst None."""
    # Ohne besondere Gliederung gilt die Standardgliederung der Schulform (***, ID 0)
    schluessel = GLIEDERUNG_JE_JAHRGANG.get(profil.schulform, {}).get(jahrgang, profil.gliederung or '***')
    for h in _gliederungen():
        if (h['schluessel'] == schluessel and profil.schulform in h['schulformen']
                and (h['gueltigVon'] or 0) <= schuljahr <= (h['gueltigBis'] or 9999)):
            return h['id']
    return None


def lade_foerderschwerpunkte(session: requests.Session, base_url: str) -> Dict[str, int]:
    """Kürzel -> ID der Förderschwerpunkte im Katalog der Datenbank."""
    resp = session.get(f'{base_url}/foerderschwerpunkte', timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return {e['kuerzelStatistik']: e['id'] for e in resp.json()}


def waehle_foerderschwerpunkt(profil: Schulprofil, ids: Dict[str, int], rand: random.Random) -> Optional[int]:
    """An Förderschulen hat jeder Schüler einen Förderschwerpunkt, sonst nur wenige."""
    moeglich = [ids[k] for k in profil.foerderschwerpunkte if k in ids]
    if not moeglich:
        return None
    if profil.schulform not in FOERDERSCHULEN and rand.random() >= ANTEIL_GEMEINSAMES_LERNEN:
        return None
    return rand.choice(moeglich)


def lernabschnitt_felder(schuljahr: int, profil: Schulprofil, id_foerderschwerpunkt: Optional[int] = None,
                         jahrgang: Optional[str] = None, katalog: Optional[list] = None,
                         klasse: Optional[dict] = None) -> dict:
    """Felder eines neuen Lernabschnitts; mit dem Katalog der Prüfungsordnungen auch diese."""
    felder = {
        'idOrganisationsform': id_organisationsform(schuljahr, profil),
        'idKlassenart': id_klassenart(schuljahr),
    }
    gliederung = id_schulgliederung(schuljahr, profil, jahrgang)
    if gliederung is not None:
        felder['idSchulgliederung'] = gliederung
    if id_foerderschwerpunkt is not None:
        felder['foerderschwerpunkt1ID'] = id_foerderschwerpunkt
        felder['hatAOSF'] = True
    if katalog and jahrgang and profil.schulform not in OHNE_KATALOG:
        schluessel = GLIEDERUNG_JE_JAHRGANG.get(profil.schulform, {}).get(jahrgang, profil.gliederung or STANDARD)
        klasse = klasse or {}
        po = waehle(katalog, profil.schulform, schluessel, jahrgang, schuljahr,
                    id_foerderschwerpunkt is not None, variante(klasse.get('kuerzel'), klasse.get('id', 0)))
        if po:
            felder['pruefungsOrdnung'] = po
    return felder


def ergaenze_lernabschnitt(
    session: requests.Session,
    base_url: str,
    schueler_id: int,
    felder: dict,
) -> Optional[str]:
    """
    Füllt die Felder im Lernabschnitt eines neu angelegten Schülers,
    schueler/create lässt sie leer.

    Returns:
        None bei Erfolg, sonst die Fehlermeldung
    """
    try:
        resp = session.get(f'{base_url}/schueler/{schueler_id}/lernabschnitte', timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        for eintrag in resp.json():
            patch = session.patch(f"{base_url}/schueler/lernabschnittsdaten/{eintrag['id']}",
                                  json=felder, timeout=REQUEST_TIMEOUT)
            if patch.status_code not in (200, 204):
                return f'HTTP {patch.status_code} {patch.text[:120]}'
    except requests.exceptions.RequestException as exc:
        return str(exc)
    return None
