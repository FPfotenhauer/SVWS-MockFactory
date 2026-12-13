"""
Organisationsform und Klassenart für Klassen und Lernabschnitte (allgemeinbildende Schulformen).

Die Katalog-IDs aus allinone.json sind je Schuljahr versioniert. Verwendet werden
Halbtagsunterricht und Regelklasse.
"""

from typing import Optional

import requests

REQUEST_TIMEOUT = 20

# Schulformen mit eigenen Katalogen für die Organisationsform
OHNE_ALLGEMEINBILDENDE_FORM = {'BK', 'SB', 'WB'}


def id_organisationsform(schuljahr: int) -> int:
    """Halbtagsunterricht (Katalog AllgemeinbildendOrganisationsformen)."""
    return 3001001 if schuljahr >= 2023 else 3001000


def id_klassenart(schuljahr: int) -> int:
    """Regelklasse (Katalog Klassenart)."""
    if schuljahr >= 2024:
        return 7002
    return 7001 if schuljahr == 2023 else 7000


def lernabschnitt_felder(schuljahr: int) -> dict:
    return {
        'idOrganisationsform': id_organisationsform(schuljahr),
        'idKlassenart': id_klassenart(schuljahr),
    }


def ergaenze_lernabschnitt(
    session: requests.Session,
    base_url: str,
    schueler_id: int,
    schuljahr: int,
) -> Optional[str]:
    """
    Füllt die beiden Felder im Lernabschnitt eines neu angelegten Schülers,
    schueler/create lässt sie leer.

    Returns:
        None bei Erfolg, sonst die Fehlermeldung
    """
    try:
        resp = session.get(f'{base_url}/schueler/{schueler_id}/lernabschnitte', timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        for eintrag in resp.json():
            patch = session.patch(f"{base_url}/schueler/lernabschnittsdaten/{eintrag['id']}",
                                  json=lernabschnitt_felder(schuljahr), timeout=REQUEST_TIMEOUT)
            if patch.status_code not in (200, 204):
                return f'HTTP {patch.status_code} {patch.text[:120]}'
    except requests.exceptions.RequestException as exc:
        return str(exc)
    return None
