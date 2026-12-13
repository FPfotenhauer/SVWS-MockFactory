"""
Fachwahlen der Oberstufe (GY, GE): für jeden Schüler in EF, Q1 und Q2 eine Laufbahn von
EF.1 bis Q2.2 nach APO-GOSt, mit zwei Leistungskursen und vier Abiturfächern.

Kontrolliert wird mit der Belegprüfung des Servers. Schüler, die schon Fachwahlen
haben, bleiben unverändert.
"""

import collections
import json
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from oberstufe import NEUE_SPRACHE, OBERSTUFE, SCHULFORMEN, ZWEITE_SPRACHEN

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 60
BASE_DIR = Path(__file__).parent

# Halbjahre: 0/1 = EF.1/EF.2, 2/3 = Q1.1/Q1.2, 4/5 = Q2.1/Q2.2
EF = (0, 1)
Q1 = (2, 3)
Q2 = (4, 5)
Q = Q1 + Q2
ALLE = EF + Q

GESELLSCHAFT = ('GE', 'SW', 'EK', 'PA')
NATUR = ('BI', 'CH', 'PH')
KUNST_MUSIK = ('KU', 'MU')
# Wochenstunden, die eine Laufbahn in der Q1 mindestens haben soll
STUNDEN_SOLL = 34

# Profile: (Gewicht, LK1, LK2, 3. Abiturfach, 4. Abiturfach); 'GW' und 'NW' stehen für die
# gewählte Gesellschafts- bzw. Naturwissenschaft des Schülers
PROFILE = [
    (3, 'D', 'E', 'GW', 'M'),
    (2, 'E', 'GW', 'M', 'D'),
    (3, 'D', 'NW', 'M', 'GW'),
    (3, 'M', 'NW', 'D', 'GW'),
    (2, 'M', 'E', 'GW', 'NW'),
    (2, 'D', 'GW', 'M', 'NW'),
]


def plane_wahlen(schueler_id: int, religion: Optional[str], sprache: Optional[str],
                 neu_einsetzend: bool) -> Dict[str, Tuple[List[Optional[str]], Optional[int]]]:
    """
    Args:
        religion: 'ER', 'KR' oder None (dann Philosophie als Ersatzfach)
        sprache: zweite Fremdsprache ('F', 'L', 'S') oder None
        neu_einsetzend: die zweite Fremdsprache beginnt erst in der EF

    Returns: {Fachkürzel: (Belegung je Halbjahr, Nummer des Abiturfachs oder None)}
    """
    rand = random.Random(f'fachwahl/{schueler_id}')
    gewicht = [p[0] for p in PROFILE]
    _, lk1, lk2, ab3, ab4 = rand.choices(PROFILE, weights=gewicht)[0]
    gw = rand.choice(GESELLSCHAFT)
    nw, nw2 = rand.sample(NATUR, 2)
    kunst = rand.choice(KUNST_MUSIK)
    ersetzen = {'GW': gw, 'NW': nw}
    lk1, lk2, ab3, ab4 = (ersetzen.get(f, f) for f in (lk1, lk2, ab3, ab4))

    # Fremdsprache der Sek I fortführen oder Naturwissenschaft als zweiten Schwerpunkt wählen;
    # eine neu einsetzende Sprache muss bis Q2.2 bleiben
    zweite_fs = NEUE_SPRACHE[0] if neu_einsetzend else sprache
    fs_bis_abitur = bool(zweite_fs) and (neu_einsetzend or rand.random() < 0.4)

    wahl: Dict[str, List[Optional[str]]] = collections.defaultdict(lambda: [None] * 6)

    def belege(fach, halbjahre, art):
        for h in halbjahre:
            wahl[fach][h] = art

    # Einführungsphase
    for fach in ('D', 'E', 'M', gw, nw):
        belege(fach, EF, 'S')
    belege(kunst, EF, 'M')
    belege('SP', EF, 'M')
    belege(religion or 'PL', EF, 'M')
    if zweite_fs:
        belege(zweite_fs, EF, 'S')
    belege(nw2, EF, 'M')
    belege('IF', EF, 'M')

    # Qualifikationsphase
    belege('D', Q, 'S')
    belege('E', Q, 'S')
    belege('M', Q, 'S')
    belege(gw, Q, 'M')
    belege(nw, Q, 'M')
    belege(kunst, Q1, 'M')
    belege(religion or 'PL', Q, 'M')
    belege('SP', Q, 'M')
    if fs_bis_abitur:
        belege(zweite_fs, Q, 'S')
    else:
        # Naturwissenschaftlicher Schwerpunkt: eine der beiden durchgehend schriftlich
        belege(nw, Q, 'S')
        belege(nw2, Q, 'M')

    # Zweite Gesellschaftswissenschaft in der EF, als Reserve für die Qualifikationsphase
    gw2 = rand.choice([f for f in GESELLSCHAFT if f != gw])
    belege(gw2, EF, 'M')

    # Geschichte und Sozialwissenschaften, sonst als Zusatzkurs in Q2
    for fach in ('GE', 'SW'):
        if not any(wahl[fach][h] for h in Q):
            belege(fach, Q2, 'ZK')

    abitur = {lk1: 1, lk2: 2, ab3: 3, ab4: 4}
    belege(lk1, Q, 'LK')
    belege(lk2, Q, 'LK')
    for fach in (ab3, ab4):
        belege(fach, Q, 'S')
    wahl[ab4][5] = 'M'
    # Im letzten Halbjahr werden nur die Abiturfächer geschrieben
    for fach, halbjahre in wahl.items():
        if fach not in abitur and halbjahre[5] == 'S':
            halbjahre[5] = 'M'

    # Bis zur Sollstundenzahl mit Grundkursen aus der EF auffüllen. Maßgeblich ist die Q1, damit
    # sie in 11 Schienen passt; in der Q2 fällt Kunst bzw. Musik weg
    for fach in (nw2, gw2, 'IF'):
        if min(_stunden(wahl, h) for h in Q1) >= STUNDEN_SOLL:
            break
        for h in Q:
            if not wahl[fach][h] or wahl[fach][h] == 'ZK':
                wahl[fach][h] = 'M'

    # Im Schnitt der Qualifikationsphase sind 34 Stunden nötig; dafür Kunst bzw. Musik bis Q2.2
    if sum(_stunden(wahl, h) for h in Q) < STUNDEN_SOLL * len(Q):
        belege(kunst, Q2, 'M')

    return {fach: (halbjahre, abitur.get(fach)) for fach, halbjahre in wahl.items()}


def _stunden(wahl: dict, halbjahr: int) -> int:
    neu = NEUE_SPRACHE[0]
    return sum(5 if h[halbjahr] == 'LK' else 4 if fach == neu else 3
               for fach, h in wahl.items() if h[halbjahr])


def _zweite_sprache(belegungen: list) -> Tuple[Optional[str], bool]:
    """(Sprache, neu einsetzend) aus den Sprachbelegungen des Schülers."""
    for b in sorted(belegungen, key=lambda b: b.get('reihenfolge') or 99):
        if b.get('sprache') in ZWEITE_SPRACHEN:
            return b['sprache'], b.get('belegungVonJahrgang') == 'EF'
    return None, False


def _religion(bezeichnung: str) -> Optional[str]:
    text = (bezeichnung or '').lower()
    if 'evang' in text:
        return 'ER'
    return 'KR' if 'kath' in text else None


def _ohne_lernabschnitt(lernabschnitte: list, jahrgang: str, abschnitt: int) -> List[int]:
    """
    Vergangene Halbjahre ab EF.1 (bis zum laufenden), für die der Schüler keinen gewerteten
    Lernabschnitt hat. Dafür nimmt der Server keine Fachwahlen an. Das betrifft etwa
    Wiederholer und Datenbanken mit kurzer Historie.

    Args:
        jahrgang: Jahrgang der Laufbahn ('EF', 'Q1' oder 'Q2')
        abschnitt: laufender Abschnitt der Schule (1 oder 2)
    """
    vorhanden = {(a.get('jahrgang'), a.get('abschnitt')) for a in lernabschnitte if a.get('istGewertet')}
    aktuell = 2 * OBERSTUFE.index(jahrgang) + abschnitt - 1
    return [h for h in range(aktuell + 1) if (OBERSTUFE[h // 2], h % 2 + 1) not in vorhanden]


def populate_fachwahlen(config) -> Tuple[int, int]:
    """Returns: (Schüler mit neuen Fachwahlen, Fehler)"""
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    def get(pfad):
        resp = session.get(f'{base_url}/{pfad}', timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    ergaenzt = 0
    fehler: List[str] = []
    try:
        schule = get('schule/stammdaten')
        if (schule.get('schulform') or '').upper() not in SCHULFORMEN:
            print('↷ Schulform ohne gymnasiale Oberstufe')
            return 0, 0
        abschnitt = next(a['abschnitt'] for a in schule['abschnitte'] if a['id'] == schule['idSchuljahresabschnitt'])
        religionen = {r['id']: _religion(f"{r.get('bezeichnung')} {r.get('bezeichnungZeugnis')}")
                      for r in get('schule/religionen')}
        jahrgaenge = [a for a in get('gost/abiturjahrgaenge') if a['abiturjahr'] > 0]
        if not jahrgaenge:
            print('↷ Keine Abiturjahrgänge (--populate-oberstufe)')
            return 0, 0

        for jahrgang in jahrgaenge:
            abi = jahrgang['abiturjahr']
            faecher = {f['kuerzelAnzeige']: f['id'] for f in get(f'gost/abiturjahrgang/{abi}/faecher')}
            neu = 0
            unvollstaendig = 0
            for eintrag in get(f'gost/abiturjahrgang/{abi}/belegpruefung/EF1'):
                schueler = eintrag['schueler']
                if eintrag['hatFachwahlen'] or schueler.get('status') not in (0, 2):
                    continue
                id_ = schueler['id']
                sprache, neu_einsetzend = _zweite_sprache(get(f'schueler/{id_}/sprachen/belegungen'))
                wahlen = plane_wahlen(
                    id_, religionen.get(get(f'schueler/{id_}/stammdaten').get('religionID')), sprache, neu_einsetzend)
                fehlend = sorted(f for f in wahlen if f not in faecher)
                if fehlend:
                    fehler.append(f"{schueler['nachname']}: Fächer fehlen: {', '.join(fehlend)}")
                luecken = _ohne_lernabschnitt(
                    get(f'schueler/{id_}/lernabschnitte'), jahrgang['jahrgang'], abschnitt)
                unvollstaendig += bool(luecken)
                for fach, (halbjahre, abiturfach) in wahlen.items():
                    halbjahre = [None if h in luecken else art for h, art in enumerate(halbjahre)]
                    if fach not in faecher or not any(halbjahre):
                        continue
                    resp = session.patch(f'{base_url}/gost/schueler/{id_}/fachwahl/{faecher[fach]}',
                                         json={'halbjahre': halbjahre, 'abiturFach': abiturfach}, timeout=TIMEOUT)
                    if resp.status_code not in (200, 204):
                        fehler.append(f"{schueler['nachname']} {fach}: HTTP {resp.status_code} {resp.text[:150]}")
                neu += 1
            ergaenzt += neu
            print(f"✓ Abitur {abi} ({jahrgang['jahrgang']}): {neu} Schüler mit Fachwahlen")
            if unvollstaendig:
                print(f'  ⚠️  {unvollstaendig} Laufbahnen mit Lücken, weil Lernabschnitte vergangener Halbjahre fehlen '
                      f'("zeitraum.jahreZurueck": mindestens {OBERSTUFE.index(jahrgang["jahrgang"])}, bei Wiederholern mehr)')
            _berichte_belegpruefung(get, abi)
    except requests.exceptions.RequestException as exc:
        print(f'❌ {exc}')
        return ergaenzt, len(fehler) + 1

    for f in fehler[:10]:
        print(f'❌ {f}')
    print(f'\nErgebnis: {ergaenzt} Schüler, {len(fehler)} Fehler')
    return ergaenzt, len(fehler)


def _berichte_belegpruefung(get, abiturjahr: int) -> None:
    """Gibt aus, wie viele Laufbahnen die Gesamtprüfung des Servers bestehen."""
    ergebnisse = [e for e in get(f'gost/abiturjahrgang/{abiturjahr}/belegpruefung/gesamt') if e['hatFachwahlen']]
    fehlerhaft = collections.Counter()
    texte = {}
    bestanden = 0
    for eintrag in ergebnisse:
        ergebnis = eintrag['ergebnis']
        bestanden += ergebnis['erfolgreich']
        if not ergebnis['erfolgreich']:
            for f in ergebnis['fehlercodes']:
                if f.get('art') != 'HINWEIS':
                    fehlerhaft[f['code']] += 1
                    texte[f['code']] = f['beschreibung']
    print(f'  Belegprüfung: {bestanden} von {len(ergebnisse)} Laufbahnen ohne Fehler')
    for code, anzahl in fehlerhaft.most_common(5):
        print(f'  ⚠️  {code} ({anzahl}x): {texte[code][:110]}')


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_fachwahlen(json.load(fh))
