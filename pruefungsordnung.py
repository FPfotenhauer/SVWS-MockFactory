"""
Wahl der Prüfungsordnung aus dem Schild-Katalog (GET schild3/pruefungsordnungen).

Ein Eintrag passt, wenn Schulform, Gliederung des Lernabschnitts und Jahrgang zugelassen sind;
der Server prüft dieselben Angaben beim Speichern. Bleiben mehrere übrig:

  - Förderschüler (AOSF) bekommen die AOSF-Fassung, alle anderen nie.
  - Es gilt die jüngste Fassung, die im Schuljahr schon in Kraft ist (APO-SI 20 ab 2020/21).
  - Im Jahrgang 10 der Hauptschule gibt es Typ 10A und 10B. Sie gelten für ganze Klassen,
    abwechselnd; bei ungerader Zahl bekommt 10A die größere Hälfte.
  - Sonst gewinnt das kürzeste Kürzel (die allgemeine statt einer Fachklassen-Variante).

Fremdsprachen-Waldorf, Waldorf-Förderschule, Hibernia und Klinikschule haben im Katalog keine
Einträge und bleiben leer.
"""

import fnmatch
import re
from typing import List, Optional

OHNE_KATALOG = {'FW', 'WF', 'HI', 'KS'}
STANDARD = '***'
# 'APO-SI20', 'AO-GS05', 'AOSF-SI05', 'APO-BK-15', 'APO-GOSt(B)10', 'APO-WBK10'
_FASSUNG = re.compile(r'(?:A?PO|AO[A-Z]*)-[A-Za-z]+-?(?:\([A-Z]\))?(\d{2})')
_TYP_10 = re.compile(r'10[AB]$')


def fassung(krz: str) -> int:
    """Jahr der Fassung der Prüfungsordnung aus dem Kürzel, 0 ohne Angabe."""
    m = _FASSUNG.search(krz)
    if not m:
        return 0
    yy = int(m.group(1))
    return 2000 + yy if yy <= 50 else 1900 + yy


def _gliederung_passt(gliederung: str, sgl: str) -> bool:
    for token in filter(None, sgl.split('-')):
        if token == STANDARD or gliederung == STANDARD:
            if token == gliederung:
                return True
        elif fnmatch.fnmatchcase(gliederung, token):
            return True
    return False


def waehle(katalog: List[dict], schulform: str, gliederung: str, jahrgang: str, schuljahr: int,
           aosf: bool = False, variante: int = 0) -> Optional[str]:
    """Das Kürzel der Prüfungsordnung für einen Lernabschnitt, None ohne passenden Eintrag."""
    if schulform in OHNE_KATALOG:
        return None
    kandidaten = []
    for e in katalog:
        if e['PO_Schulform'] != schulform or f'-{jahrgang}-' not in (e['PO_Jahrgaenge'] or ''):
            continue
        if not _gliederung_passt(gliederung, e['PO_SGL'] or ''):
            continue
        if (e['gueltigVon'] or 0) > schuljahr or schuljahr > (e['gueltigBis'] or 9999):
            continue
        if ('AOSF' in e['PO_Krz']) != aosf:
            continue
        # "(Primus)" gilt nur für die ausdrücklich genannten Gliederungen, nicht für ***
        if gliederung == STANDARD and 'Primus' in (e['PO_Name'] or ''):
            continue
        kandidaten.append(e['PO_Krz'])
    if not kandidaten and aosf:
        return waehle(katalog, schulform, gliederung, jahrgang, schuljahr, False, variante)
    if not kandidaten:
        return None
    in_kraft = [k for k in kandidaten if fassung(k) <= schuljahr] or kandidaten
    neueste = max(fassung(k) for k in in_kraft)
    gruppe = sorted({k for k in in_kraft if fassung(k) == neueste})
    if all(_TYP_10.search(k) for k in gruppe):
        return gruppe[variante % len(gruppe)]
    return min(gruppe, key=lambda k: (len(k), k))


def variante(kuerzel: Optional[str], klasse_id: int) -> int:
    """Typ 10A (gerade) oder 10B (ungerade) einer Klasse: 'a' -> 0, 'b' -> 1, 'c' -> 0 ..."""
    letzter = (kuerzel or '')[-1:].lower()
    if letzter.isalpha():
        return ord(letzter) - ord('a')
    return klasse_id


def lade_katalog(session, base_url: str, timeout: int = 60) -> List[dict]:
    """Der Katalog der Prüfungsordnungen der Datenbank."""
    resp = session.get(f'{base_url}/schild3/pruefungsordnungen', timeout=timeout)
    resp.raise_for_status()
    return resp.json()
