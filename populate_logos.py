"""
Erzeugt für alle fünf Logoarten der Logoverwaltung ein eigenes Musterlogo (SVG) aus den
Stammdaten der Schule. Vorhandene Logos bleiben unverändert.

Der Server (1.6.0) hat zwei POST-Methoden auf /schule/logoverwaltung/logos (ZIP-Download
und Anlegen) und beantwortet jede mit dem ZIP-Download. Schlägt das Anlegen deshalb fehl,
wird das Logo direkt in die Tabelle Logo geschrieben.
"""

import base64
import json
import zlib
from pathlib import Path
from typing import Dict, Tuple
from xml.sax.saxutils import escape

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from testschule import _connect

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 30
BASE_DIR = Path(__file__).parent

# (Hauptfarbe, Akzentfarbe), je Schule fest ausgewählt
FARBEN = [
    ('#1d4e89', '#f2a900'), ('#2e6b3f', '#c9d65b'), ('#7a2142', '#e8a0a8'),
    ('#4a3b7c', '#59c3c3'), ('#9a3b12', '#f4c27a'), ('#0f5f66', '#ff8a65'),
]
TRAEGERFARBE = '#37474f'
SCHRIFT = "font-family=\"Noto Sans, Arial, Helvetica, sans-serif\""


def _text(x, y, inhalt, groesse, farbe, max_breite=None, anker='middle', fett=False) -> str:
    """Textzeile; ist sie breiter als max_breite, wird sie zusammengeschoben."""
    zusatz = ' font-weight="bold"' if fett else ''
    if max_breite and len(inhalt) * groesse * 0.56 > max_breite:
        zusatz += f' textLength="{max_breite}" lengthAdjust="spacingAndGlyphs"'
    return (f'<text x="{x}" y="{y}" font-size="{groesse}" fill="{farbe}" text-anchor="{anker}" '
            f'{SCHRIFT}{zusatz}>{escape(inhalt)}</text>')


def _svg(breite: int, hoehe: int, inhalt: str) -> str:
    """Breite und Höhe in Millimetern, gezeichnet wird in Zehntelmillimetern."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{breite}mm" height="{hoehe}mm" '
            f'viewBox="0 0 {breite * 10} {hoehe * 10}">{inhalt}</svg>')


def _buch(x, y, faktor, farbe, akzent) -> str:
    """Aufgeschlagenes Buch mit Sonne darüber, das Zeichen der Schule."""
    return (f'<g transform="translate({x},{y}) scale({faktor})">'
            f'<circle cx="0" cy="-45" r="28" fill="{akzent}"/>'
            f'<path d="M0,0 C-30,-25 -70,-25 -100,-10 L-100,60 C-70,45 -30,45 0,70 Z" fill="{farbe}"/>'
            f'<path d="M0,0 C30,-25 70,-25 100,-10 L100,60 C70,45 30,45 0,70 Z" fill="{farbe}" opacity="0.75"/>'
            '</g>')


def _traegerzeichen(x, y, faktor) -> str:
    """Rathaus mit Giebel als neutrales Zeichen des Schulträgers (kein Wappen)."""
    saeulen = ''.join(f'<rect x="{sx}" y="0" width="22" height="80" fill="{TRAEGERFARBE}"/>'
                      for sx in (-77, -33, 11, 55))
    return (f'<g transform="translate({x},{y}) scale({faktor})">'
            f'<path d="M-100,-10 L0,-75 L100,-10 Z" fill="{TRAEGERFARBE}"/>{saeulen}'
            f'<rect x="-100" y="88" width="200" height="18" fill="{TRAEGERFARBE}"/></g>')


def erzeuge_logos(stammdaten: dict) -> Dict[str, str]:
    """{Kennung der Logoart: SVG}"""
    schulform = stammdaten.get('schulform') or ''
    nummer = str(stammdaten.get('schulNr') or '')
    ort = stammdaten.get('ort') or ''
    zeilen = [z for z in (stammdaten.get(f'bezeichnung{i}') for i in (1, 2, 3)) if z]
    name = zeilen[0] if zeilen else f'Schule {nummer}'
    zusatz = ' '.join(zeilen[1:])
    strasse = ' '.join(str(t) for t in (stammdaten.get('strassenname'), stammdaten.get('hausnummer')) if t)
    anschrift = ' · '.join(t for t in (strasse, f"{stammdaten.get('plz') or ''} {ort}".strip()) if t)
    kontakt = ' · '.join(t for t in (
        f"Tel. {stammdaten['telefon']}" if stammdaten.get('telefon') else '', stammdaten.get('email') or '') if t)
    farbe, akzent = FARBEN[zlib.crc32(nummer.encode()) % len(FARBEN)]
    muster = lambda x, y, anker='end': _text(x, y, 'Musterlogo (Testdaten)', 16, '#999999', anker=anker)

    # SchILD-Logo: rundes Siegel
    siegel = (f'<circle cx="225" cy="225" r="215" fill="#ffffff" stroke="{farbe}" stroke-width="16"/>'
              f'<circle cx="225" cy="225" r="180" fill="none" stroke="{akzent}" stroke-width="5"/>'
              + _text(225, 115, ort, 38, farbe, 220, fett=True)
              + _buch(225, 210, 1.15, farbe, akzent)
              + _text(225, 345, schulform, 52, farbe, fett=True)
              + _text(225, 390, nummer, 30, farbe))

    # Quadratisches Schullogo: farbige Kachel
    kachel = (f'<rect width="400" height="400" rx="50" fill="{farbe}"/>'
              f'<rect y="290" width="400" height="14" fill="{akzent}"/>'
              + _text(200, 210, schulform, 160, '#ffffff', 340, fett=True)
              + _text(200, 355, ort, 44, '#ffffff', 340))

    # Schulträger: neutrales Gebäude
    traeger = ('<rect width="400" height="400" fill="#ffffff"/>'
               + _traegerzeichen(200, 140, 1.25)
               + _text(200, 325, f'Stadt {ort}', 44, TRAEGERFARBE, 370, fett=True)
               + _text(200, 370, 'Schulträger', 32, TRAEGERFARBE))

    # Briefkopf nach DIN 5008: Zeichen links, Anschrift daneben
    briefkopf = ('<rect width="1900" height="450" fill="#ffffff"/>'
                 + _buch(170, 200, 1.4, farbe, akzent)
                 + _text(370, 130, name, 76, farbe, 1480, 'start', True)
                 + _text(370, 205, zusatz or f'Schulnummer {nummer}', 46, farbe, 1480, 'start')
                 + f'<rect x="370" y="245" width="1500" height="8" fill="{akzent}"/>'
                 + _text(370, 315, anschrift, 40, '#333333', 1480, 'start')
                 + _text(370, 375, kontakt, 40, '#333333', 1480, 'start')
                 + muster(1870, 435))

    # Zeugniskopf: Schullogo, Bezeichnung mittig, Schulträger
    zeugnis = ('<rect width="1900" height="320" fill="#ffffff"/>'
               + _buch(150, 140, 1.2, farbe, akzent)
               + _traegerzeichen(1750, 130, 0.9)
               + _text(950, 110, name, 70, farbe, 1300, fett=True)
               + _text(950, 180, zusatz or ort, 44, farbe, 1300)
               + _text(950, 240, anschrift, 34, '#333333', 1300)
               + _text(1750, 275, f'Stadt {ort}', 30, TRAEGERFARBE, 260)
               + f'<rect y="290" width="1900" height="12" fill="{farbe}"/>'
               + muster(950, 275, 'middle'))

    return {
        'SCHULLOGO_SCHILD': _svg(45, 45, siegel),
        'SCHULLOGO_QUADRATISCH': _svg(40, 40, kachel),
        'SCHULTRAEGERLOGO_QUADRATISCH': _svg(40, 40, traeger),
        'DIN5008_BRIEFKOPF': _svg(190, 45, briefkopf),
        'ZEUGNISKOPF': _svg(190, 32, zeugnis),
    }


def _in_datenbank(config, logos: Dict[str, str]) -> None:
    """Schreibt {Kennung: Base64} in die Tabelle Logo; die ID vergibt die Datenbank."""
    verbindung = _connect(config)
    try:
        with verbindung.cursor() as cursor:
            cursor.executemany('INSERT INTO Logo (kennung, logoBase64, hinzugefuegtAm) VALUES (%s, %s, CURDATE())',
                               list(logos.items()))
        verbindung.commit()
    finally:
        verbindung.close()


def populate_logos(config) -> Tuple[int, int]:
    """Returns: (angelegte Logos, Fehler)"""
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}/schule"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    try:
        resp = session.get(f'{base_url}/stammdaten', timeout=TIMEOUT)
        resp.raise_for_status()
        stammdaten = resp.json()
        resp = session.get(f'{base_url}/logoverwaltung/logos', timeout=TIMEOUT)
        resp.raise_for_status()
        vorhanden = {logo['kennung'] for logo in resp.json() if logo.get('logoBase64')}
    except requests.exceptions.RequestException as exc:
        print(f'❌ {exc}')
        return 0, 1

    angelegt = 0
    offen: Dict[str, str] = {}
    for kennung, svg in erzeuge_logos(stammdaten).items():
        if kennung in vorhanden:
            print(f'↷ {kennung}: bereits vorhanden')
            continue
        daten = base64.b64encode(svg.encode('utf-8')).decode('ascii')
        try:
            resp = session.post(f'{base_url}/logoverwaltung/logos',
                                json={'kennung': kennung, 'logoBase64': 'data:image/svg+xml;base64,' + daten},
                                timeout=TIMEOUT)
        except requests.exceptions.RequestException as exc:
            print(f'❌ {kennung}: {exc}')
            return angelegt, 1
        if resp.status_code == 201:
            angelegt += 1
            print(f'✓ {kennung}')
        else:
            offen[kennung] = daten

    if offen:
        try:
            _in_datenbank(config, offen)
        except Exception as exc:  # ohne MariaDB-Zugang bleiben die Logos weg
            print(f'❌ Logos nicht angelegt (API und Datenbank): {exc}')
            return angelegt, len(offen)
        angelegt += len(offen)
        print(f"✓ direkt in die Datenbank: {', '.join(offen)}")
    return angelegt, 0


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_logos(json.load(fh))
