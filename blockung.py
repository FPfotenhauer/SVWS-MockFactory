"""
Kursblockung der Oberstufe (GY, GE) für alle Halbjahre von EF.1 bis zum laufenden Halbjahr.

Je Abiturjahrgang wird zu Beginn jedes Schuljahres (EF.1, Q1.1, Q2.1) eine Blockung angelegt
und vom Server gerechnet; danach bekommen die Kurse Lehrkräfte. Das beste Ergebnis wird aktiviert; dabei
legt der Server Kurse und Leistungsdaten an. Das zweite Halbjahr entsteht durch Hochschreiben,
so bleiben Kurse und Kurslehrer über das Schuljahr gleich.

Halbjahre, für die es schon eine Blockung gibt, bleiben unverändert.
"""

import collections
import json
import math
import random
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

from oberstufe import OBERSTUFE, SCHULFORMEN

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 120
BASE_DIR = Path(__file__).parent
HALBJAHRE = ('EF.1', 'EF.2', 'Q1.1', 'Q1.2', 'Q2.1', 'Q2.2')

# Rechenzeit des Servers je Blockung in Sekunden (überschreibbar mit "oberstufe.blockungRechenzeit")
RECHENZEIT = 30
# So viele der besten Ergebnisse bleiben je Blockung erhalten
ERGEBNISSE_BEHALTEN = 6
# Höchstens so viele Schüler je Kurs
KURSGROESSE = 25


def _basis(kuerzel: str) -> str:
    """Statistikkürzel ohne Jahrgangsziffer der Sprachen: 'F7' → 'F', 'S0' → 'S'."""
    return re.sub(r'\d+$', '', kuerzel or '')


def _bewertung(ergebnis: dict) -> Tuple[int, ...]:
    """Sortierschlüssel wie GostBlockungsergebnisBewertungComparator des Servers."""
    b = ergebnis['bewertung']
    return (len(b.get('regelVerletzungen') or []) + b['anzahlKurseNichtZugeordnet'],
            b['anzahlSchuelerNichtZugeordnet'] + b['anzahlSchuelerKollisionen'],
            b['kursdifferenzMax'],
            b['anzahlKurseMitGleicherFachartProSchiene'])


class Blocker:
    def __init__(self, config):
        db = config['database']
        self.base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
        self.session = requests.Session()
        self.session.auth = HTTPBasicAuth(db['username'], db['password'])
        self.session.verify = False
        self.rechenzeit = int((config.get('oberstufe') or {}).get('blockungRechenzeit', RECHENZEIT))
        # Wochenstunden der Lehrkräfte in der Oberstufe je Schuljahresabschnitt
        self.stunden: Dict[int, collections.Counter] = collections.defaultdict(collections.Counter)
        self.lehrer_im_abschnitt: Dict[int, List[int]] = {}
        self.lehrer_faecher: Dict[int, Set[str]] = {}
        self.fachfremd = 0

    def call(self, methode: str, pfad: str, timeout: int = TIMEOUT, **kwargs):
        resp = self.session.request(methode, f'{self.base_url}/{pfad}', timeout=timeout, **kwargs)
        if resp.status_code >= 300:
            raise RuntimeError(f'{methode} {pfad}: HTTP {resp.status_code} {resp.text[:200]}')
        return resp.json() if resp.text else None

    # ------------------------------------------------------------------ Lehrkräfte

    def lade_lehrer(self, faecher: Dict[int, str]) -> None:
        """Unterrichtsfächer der Sek II je Lehrkraft, als Statistikkürzel ohne Ziffer."""
        for lehrer in self.call('GET', 'lehrer'):
            if lehrer.get('personTyp') not in (None, 'LEHRKRAFT'):
                continue
            ufaecher = self.call('GET', f"lehrer/{lehrer['id']}/personaldaten/unterrichtsfach")
            self.lehrer_faecher[lehrer['id']] = {
                _basis(faecher[u['idFach']]) for u in ufaecher
                if u.get('idFach') in faecher and u.get('istSek2', True)}

    def lehrer(self, abschnitt_id: int) -> List[int]:
        if abschnitt_id not in self.lehrer_im_abschnitt:
            self.lehrer_im_abschnitt[abschnitt_id] = [
                l['id'] for l in self.call('GET', f'lehrer/abschnitt/{abschnitt_id}')
                if l['id'] in self.lehrer_faecher]
        return self.lehrer_im_abschnitt[abschnitt_id]

    def setze_kurslehrer(self, daten: dict, ergebnis_id: int, faecher: Dict[int, str], abschnitt_id: int,
                         rand: random.Random) -> None:
        """
        Je Kurs eine Lehrkraft mit passendem Fach, die bisher die wenigsten Stunden hat und in den
        Schienen des Kurses im Ergebnis noch frei ist.
        """
        schienen: Dict[int, Set[int]] = collections.defaultdict(set)
        for schiene in self.call('GET', f'gost/blockungen/zwischenergebnisse/{ergebnis_id}')['schienen']:
            for kurs in schiene['kurse']:
                schienen[kurs['id']].add(schiene['id'])
        belegt: Dict[int, Set[int]] = collections.defaultdict(set)
        stunden = self.stunden[abschnitt_id]
        lehrer = self.lehrer(abschnitt_id)
        if not lehrer:
            return

        def qualifiziert(kurs):
            fach = _basis(faecher.get(kurs['fach_id'], ''))
            return [l for l in lehrer if fach in self.lehrer_faecher[l]]

        # Fächer mit wenigen Lehrkräften zuerst, damit deren Lehrkräfte nicht schon ausgelastet sind
        for kurs in sorted(daten['kurse'], key=lambda k: (len(qualifiziert(k)), k['id'])):
            if kurs.get('lehrer'):
                continue
            kandidaten = qualifiziert(kurs)
            if not kandidaten:
                kandidaten = lehrer
                self.fachfremd += 1
            frei = [l for l in kandidaten if not belegt[l] & schienen[kurs['id']]]
            gewaehlt = min(frei or kandidaten, key=lambda l: (stunden[l], rand.random()))
            belegt[gewaehlt] |= schienen[kurs['id']]
            self.call('POST', f"gost/blockungen/kurse/{kurs['id']}/lehrer/{gewaehlt}/add")
            stunden[gewaehlt] += kurs['wochenstunden']

    def zaehle_kurslehrer(self, daten: dict, abschnitt_id: int) -> None:
        for kurs in daten['kurse']:
            for kl in kurs.get('lehrer') or []:
                self.stunden[abschnitt_id][kl['id']] += kl.get('wochenstunden') or kurs['wochenstunden']

    # ------------------------------------------------------------------ Blockung

    def neue_blockung(self, abi: int, hj: int, faecher: Dict[int, str], abschnitt_id: int) -> Optional[int]:
        """Legt eine Blockung an, rechnet sie und gibt die ID des besten Ergebnisses zurück."""
        bid = self.call('POST', f'gost/abiturjahrgang/{abi}/{hj}/blockungen/new')['id']
        daten = self.call('GET', f'gost/blockungen/{bid}')
        if not daten['fachwahlen']:
            self.call('DELETE', f'gost/blockungen/{bid}')
            return None

        # Der Server legt erst ab 10 Wahlen einen Kurs an; jede Wahl braucht einen Kurs
        wahlen = collections.Counter((f['fachID'], f['kursartID']) for f in daten['fachwahlen'])
        kurse = collections.Counter((k['fach_id'], k['kursart']) for k in daten['kurse'])
        for (fach, kursart), anzahl in wahlen.items():
            for _ in range(math.ceil(anzahl / KURSGROESSE) - kurse[(fach, kursart)]):
                self.call('POST', f'gost/blockungen/{bid}/fach/{fach}/kursart/{kursart}/add')

        neu = set(self.call('POST', f'gost/blockungen/{bid}/rechne/{self.rechenzeit * 1000}',
                            timeout=self.rechenzeit + TIMEOUT))
        ergebnisse = sorted((e for e in self.call('GET', f'gost/blockungen/{bid}')['ergebnisse']
                             if e['id'] in neu), key=_bewertung)
        if not ergebnisse:
            return None
        # Nur die besten Ergebnisse behalten, auch das leere Ergebnis vom Anlegen fällt weg
        behalten = {e['id'] for e in ergebnisse[:ERGEBNISSE_BEHALTEN]}
        alle = [e['id'] for e in self.call('GET', f'gost/blockungen/{bid}')['ergebnisse']]
        weg = [i for i in alle if i not in behalten]
        if weg:
            self.call('DELETE', 'gost/blockungen/zwischenergebnisse/multiple', json=weg)
        # Kurslehrer erst jetzt passend zu den Schienen des besten Ergebnisses; als Regel vorab
        # verschlechtern sie die Blockung deutlich
        self.setze_kurslehrer(self.call('GET', f'gost/blockungen/{bid}'), ergebnisse[0]['id'], faecher,
                              abschnitt_id, random.Random(f'blockung/{abi}/{hj}'))
        return ergebnisse[0]['id']

    def hochschreiben(self, abi: int, hj: int, ergebnis_id: int, abschnitt_id: int) -> Optional[int]:
        self.call('GET', f'gost/blockungen/zwischenergebnisse/{ergebnis_id}/hochschreiben')
        blockungen = self.call('GET', f'gost/abiturjahrgang/{abi}/{hj}/blockungen')
        if not blockungen:
            return None
        daten = self.call('GET', f"gost/blockungen/{blockungen[-1]['id']}")
        self.zaehle_kurslehrer(daten, abschnitt_id)
        return min(daten['ergebnisse'], key=_bewertung)['id']

    def beschreibe(self, ergebnis_id: int) -> str:
        b = self.call('GET', f'gost/blockungen/zwischenergebnisse/{ergebnis_id}')['bewertung']
        return (f"{b['anzahlSchuelerNichtZugeordnet']} Wahlen ohne Kurs, "
                f"{b['anzahlSchuelerKollisionen']} Kollisionen, "
                f"{len(b.get('regelVerletzungen') or [])} Regelverletzungen")


def populate_blockung(config) -> Tuple[int, int]:
    """Returns: (aktivierte Blockungen, Fehler)"""
    blocker = Blocker(config)
    aktiviert = 0
    fehler: List[str] = []
    try:
        schule = blocker.call('GET', 'schule/stammdaten')
        if (schule.get('schulform') or '').upper() not in SCHULFORMEN:
            print('↷ Schulform ohne gymnasiale Oberstufe')
            return 0, 0
        abschnitte = {(a['schuljahr'], a['abschnitt']): a['id'] for a in schule['abschnitte']}
        aktueller = next(a for a in schule['abschnitte'] if a['id'] == schule['idSchuljahresabschnitt'])
        jahrgaenge = [a for a in blocker.call('GET', 'gost/abiturjahrgaenge') if a['abiturjahr'] > 0]
        if not jahrgaenge:
            print('↷ Keine Abiturjahrgänge (--populate-oberstufe)')
            return 0, 0
        print(f'Rechenzeit je Blockung: {blocker.rechenzeit} s')

        for jahrgang in sorted(jahrgaenge, key=lambda j: j['abiturjahr']):
            abi = jahrgang['abiturjahr']
            faecher = {f['id']: f['kuerzel'] for f in blocker.call('GET', f'gost/abiturjahrgang/{abi}/faecher')}
            if not blocker.lehrer_faecher:
                blocker.lade_lehrer(faecher)
            aktuell = 2 * OBERSTUFE.index(jahrgang['jahrgang']) + aktueller['abschnitt'] - 1
            basis = None
            for hj in range(aktuell + 1):
                name = f'Abitur {abi} {HALBJAHRE[hj]}'
                abschnitt_id = abschnitte.get((abi - 3 + hj // 2, hj % 2 + 1))
                if abschnitt_id is None:
                    print(f'↷ {name}: Schuljahresabschnitt fehlt ("zeitraum.jahreZurueck" erhöhen)')
                    basis = None
                    continue
                vorhanden = blocker.call('GET', f'gost/abiturjahrgang/{abi}/{hj}/blockungen')
                if vorhanden:
                    aktiv = next((b for b in vorhanden if b.get('istAktiv')), None)
                    basis = aktiv['idAktivesErgebnis'] if aktiv else None
                    print(f'↷ {name}: Blockung vorhanden')
                    continue
                try:
                    start = time.time()
                    if hj % 2 == 1 and basis:
                        ergebnis = blocker.hochschreiben(abi, hj, basis, abschnitt_id)
                        art = 'hochgeschrieben'
                    else:
                        ergebnis = blocker.neue_blockung(abi, hj, faecher, abschnitt_id)
                        art = 'gerechnet'
                    if ergebnis is None:
                        print(f'↷ {name}: keine Fachwahlen')
                        basis = None
                        continue
                    blocker.call('POST', f'gost/blockungen/zwischenergebnisse/{ergebnis}/activate')
                    aktiviert += 1
                    basis = ergebnis
                    print(f'✓ {name} {art} ({time.time() - start:.0f} s): {blocker.beschreibe(ergebnis)}')
                except RuntimeError as exc:
                    fehler.append(f'{name}: {exc}')
                    print(f'❌ {name}: {exc}')
                    basis = None
    except (requests.exceptions.RequestException, RuntimeError) as exc:
        print(f'❌ {exc}')
        return aktiviert, len(fehler) + 1

    if blocker.fachfremd:
        print(f'⚠️  {blocker.fachfremd} Kurse ohne Lehrkraft mit passendem Fach, fachfremd besetzt')
    print(f'\nErgebnis: {aktiviert} Blockungen aktiviert, {len(fehler)} Fehler')
    return aktiviert, len(fehler)


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_blockung(json.load(fh))
