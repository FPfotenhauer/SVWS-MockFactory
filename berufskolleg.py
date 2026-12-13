"""
Bildungsgänge, Fachklassen und Klassen am Berufskolleg (BK) und an der Förderschule im
Bereich Berufskolleg (SB).

Welche Bildungsgänge eine Schule anbieten darf, sollte aus der Schuldatei kommen. Deren
Export enthält für Berufskollegs aber bisher keine Gliederungen (auch der Katalog kennt die
Codes der Anlagen A bis E nicht), deshalb initialisiert der Server jedes BK nur mit A01.
Stehen in der Schuldatei BK-Gliederungen, werden nur die Bildungsgänge dieser Gliederungen
angelegt; sonst gilt das Angebot hier (ANGEBOT): je Bildungsgang die Gliederung (Anlage A bis E der APO-BK), die
Fachklasse aus dem Fachklassen-Katalog des Servers, ein Kurzzeichen für die Klassen, die
Dauer in Jahren und die Organisationsform.

- Gliederungen der Schule: fehlende werden angelegt (schule/schulgliederungen/create)
- Fachklassen der Schule: fehlende werden angelegt (fachklassen/create)
- Klassen für jeden Abschnitt der Historie. Eine Klasse heißt nach Bildungsgang und
  Einschulungsjahr (BM24A) und rückt jedes Schuljahr einen Jahrgang weiter, bis der
  Bildungsgang zu Ende ist. Vorgänger- und Folgeklassen sind verknüpft.

Wie viele Bildungsgänge eine Schule anbietet, hängt von anzahlschueler ab: Runde 1 bietet
jede Gliederung einmal an, weitere Runden kommen dazu, solange die Klassen im Schnitt voll
genug werden.

Andere Schulformen sind nicht betroffen: populate_classes.py ruft dieses Modul nur für BK
und SB auf.
"""

import json
import re
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 60
BASE_DIR = Path(__file__).parent
CACHE_FILE = BASE_DIR / '.klassen_cache.json'
HISTORY_CACHE_FILE = BASE_DIR / '.klassen_historie_cache.json'

# Schüler je Klasse, mit denen die Zahl der Bildungsgänge geschätzt wird
SCHUELER_JE_KLASSE = 22

# Organisationsform berufsbildend: Vollzeit bzw. Teilzeit-Berufsschule (Normalklasse)
ORGANISATIONSFORM = {'V': 1005000, 'A': 1002000}

# Gliederungen mit Doppelqualifikation (Berufsabschluss und Hochschulreife)
DOPPELQUALIFIKATION = {'C01', 'C12', 'C13', 'D01'}


class Bildungsgang(NamedTuple):
    gliederung: str     # Kürzel der Gliederung (Anlage und Nummer), z. B. A01
    fachklasse: str     # Fachklassenschlüssel aus Schlüssel und Schlüssel2, z. B. 60700
    kurz: str           # Kurzzeichen der Klassen
    jahre: int          # Dauer in Jahren = Anzahl Jahrgänge
    form: str           # Organisationsform: V (Vollzeit) oder A (Teilzeit-Berufsschule)
    runde: int          # 1 wird immer angeboten, höhere Runden je nach Schülerzahl


ANGEBOT: Dict[str, List[Bildungsgang]] = {
    'BK': [
        # Anlage A: duale Ausbildung (Teilzeit) und Ausbildungsvorbereitung
        Bildungsgang('A01', '60700', 'BM', 3, 'A', 1),   # Kaufmann/-frau für Büromanagement
        Bildungsgang('A01', '27600', 'IM', 3, 'A', 1),   # Industriemechaniker/-in
        Bildungsgang('A01', '18702', 'FI', 3, 'A', 2),   # Fachinformatiker/-in Systemintegration
        Bildungsgang('A01', '17702', 'EB', 3, 'A', 3),   # Elektroniker/-in für Betriebstechnik
        Bildungsgang('A12', '10700', 'AV', 1, 'V', 1),   # Ausbildungsvorbereitung Wirtschaft und Verwaltung
        Bildungsgang('A12', '10606', 'AM', 1, 'V', 3),   # Ausbildungsvorbereitung Metalltechnik
        # Anlage B: Berufsfachschule
        Bildungsgang('B06', '10700', 'BFW', 1, 'V', 1),  # Berufliche Kenntnisse/EESA
        Bildungsgang('B07', '10700', 'BFH', 1, 'V', 2),  # Berufliche Kenntnisse/Mittlerer Schulabschluss
        # Anlage C: Höhere Berufsfachschule und Fachoberschule
        Bildungsgang('C03', '11200', 'HH', 2, 'V', 1),   # Höhere Handelsschule
        Bildungsgang('C06', '11200', 'FOS', 1, 'V', 2),  # Fachoberschule Klasse 12S
        # Anlage D: Berufliches Gymnasium
        Bildungsgang('D02', '10200', 'GW', 3, 'V', 1),   # AHR / Betriebswirtschaftslehre
        Bildungsgang('D02', '11500', 'GI', 3, 'V', 2),   # AHR / Mathematik, Informatik
        Bildungsgang('D01', '10900', 'KAA', 3, 'V', 3),  # Kaufmännische/-r Assistent/-in / AHR
        # Anlage E: Fachschule
        Bildungsgang('E01', '13700', 'FSM', 2, 'V', 1),  # Fachschule Technik/Maschinenbautechnik
        Bildungsgang('E01', '14818', 'FSH', 2, 'V', 3),  # Fachschule Wirtschaft/Handelsmanagement
    ],
    'SB': [
        Bildungsgang('A12', '10200', 'AV', 1, 'V', 1),   # Ausbildungsvorbereitung Ernährung und Versorgung
        Bildungsgang('A16', '25700', 'HW', 3, 'V', 1),   # Hauswirtschafter/-in (Fachklasse nach § 2 BKAZVO)
        Bildungsgang('A16', '46300', 'VK', 2, 'V', 2),   # Verkäufer/-in
        Bildungsgang('B06', '10200', 'BFE', 1, 'V', 1),  # Berufliche Kenntnisse/EESA, Ernährung und Versorgung
        Bildungsgang('A12', '10606', 'AM', 1, 'V', 2),   # Ausbildungsvorbereitung Metalltechnik
    ],
}


def genehmigte_gliederungen(schulnummer) -> Optional[set]:
    """BK-Gliederungen der Schule laut Schuldatei (A01, C03 ...); None, wenn dort keine stehen."""
    try:
        from schuldatei import current, finde
        oe = finde(schulnummer)
    except (RuntimeError, ImportError) as exc:
        print(f'⚠️  Schuldatei nicht verfügbar: {exc}')
        return None
    codes = {g['gliederung'] for g in current((oe or {}).get('gliederung'))
             if re.fullmatch(r'[A-E]\d\d', g['gliederung'] or '')}
    return codes or None


def waehle_angebot(schulform: str, anzahl_schueler: int, genehmigt: Optional[set] = None) -> List[Bildungsgang]:
    """Runde 1 vollständig, danach weitere Runden, solange genug Schüler für die Klassen da sind."""
    angebot = [b for b in ANGEBOT.get(schulform, []) if genehmigt is None or b.gliederung in genehmigt]
    if genehmigt is not None and angebot and not any(b.runde == 1 for b in angebot):
        # Gibt es für die genehmigten Gliederungen nur spätere Runden, zählen sie als erste
        angebot = [b._replace(runde=1) if b.runde == min(x.runde for x in angebot) else b for b in angebot]
    klassen_moeglich = max(1, round(anzahl_schueler / SCHUELER_JE_KLASSE))
    auswahl = [b for b in angebot if b.runde == 1]
    for runde in sorted({b.runde for b in angebot} - {1}):
        neu = [b for b in angebot if b.runde == runde]
        if sum(b.jahre for b in auswahl + neu) > klassen_moeglich:
            break
        auswahl += neu
    return auswahl


def _gueltig(eintrag: dict, schuljahr: int) -> bool:
    return ((eintrag.get('gueltigVon') or 0) <= schuljahr
            and (eintrag.get('gueltigBis') or 9999) >= schuljahr)


def _ziel_abschnitte(stammdaten: dict, config) -> List[dict]:
    """Die Abschnitte der Historie bis zum aktuellen, älteste zuerst (wie populate_classes)."""
    from populate_classes import target_sections
    return target_sections(config, stammdaten)


def populate_berufskolleg_klassen(config, stammdaten: dict) -> Tuple[int, int]:
    """Returns: (angelegte Klassen, Fehler)"""
    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    def call(methode, pfad, **kwargs):
        resp = session.request(methode, f'{base_url}/{pfad}', timeout=TIMEOUT, **kwargs)
        if resp.status_code >= 300:
            raise RuntimeError(f'{methode} {pfad}: HTTP {resp.status_code} {resp.text[:200]}')
        return resp.json() if resp.text else None

    schulform = (stammdaten.get('schulform') or '').upper()
    aktuell = next(a for a in stammdaten['abschnitte'] if a['id'] == stammdaten['idSchuljahresabschnitt'])
    schuljahr = aktuell['schuljahr']
    genehmigt = genehmigte_gliederungen(stammdaten.get('schulNr'))
    if genehmigt is None:
        print('ℹ️  Keine BK-Gliederungen in der Schuldatei, nutze das Standardangebot')
    else:
        print(f"Gliederungen laut Schuldatei: {', '.join(sorted(genehmigt))}")
        ohne = sorted(genehmigt - {b.gliederung for b in ANGEBOT.get(schulform, [])})
        if ohne:
            print(f"⚠️  Für {', '.join(ohne)} ist kein Bildungsgang hinterlegt (ANGEBOT in berufskolleg.py)")
    angebot = waehle_angebot(schulform, db.get('anzahlschueler', 200), genehmigt)
    print(f"Bildungsgänge: {len(angebot)} ({', '.join(b.kurz for b in angebot)})")

    try:
        abschnitte = _ziel_abschnitte(stammdaten, config)
        katalog_gl = {g['kuerzel']: g for g in call('GET', 'schule/allgemein/schulgliederungen')
                      if g['istBK'] and schulform in g['schulformen'] and _gueltig(g, schuljahr)}
        katalog_fk = {}
        for index in call('GET', 'schule/allgemein/berufskolleg/fachklassen')['indizes']:
            for e in index['fachklassen']:
                gueltig = [h for h in e['historie'] if _gueltig(h, schuljahr) and not h['istAusgelaufen']]
                if gueltig:
                    katalog_fk[(index['index'], e['schluessel'] + e['schluessel2'])] = gueltig[-1]
        jahrgaenge = {j['kuerzel']: j['id'] for j in call('GET', 'jahrgaenge')}
        # DQR-Niveau je Gliederung und Fachklassenschlüssel (Schild-3-Zuordnung des Servers)
        dqr = {(z['Gliederung'], z['FKS']): int(z['DQR_Niveau'].rsplit('_', 1)[-1])
               for z in call('GET', 'schild3/dqr_niveaus')
               if _gueltig(z, schuljahr) and (z.get('DQR_Niveau') or '')[-1:].isdigit()}
    except (requests.exceptions.RequestException, RuntimeError, ValueError, StopIteration) as exc:
        print(f'❌ {exc}')
        return 0, 1

    fehler = 0
    gueltige = []
    for b in angebot:
        gl = katalog_gl.get(b.gliederung)
        fk = katalog_fk.get((gl['bkIndex'], b.fachklasse)) if gl else None
        if gl is None or fk is None:
            print(f'⚠️  {b.kurz}: Gliederung {b.gliederung} oder Fachklasse {b.fachklasse} nicht im Katalog')
            fehler += 1
            continue
        if any(f'{n:02d}' not in jahrgaenge for n in range(1, b.jahre + 1)):
            print(f'⚠️  {b.kurz}: Jahrgänge 01 bis {b.jahre:02d} fehlen')
            fehler += 1
            continue
        gueltige.append((b, gl, fk))

    try:
        # Gliederungen der Schule
        vorhanden = {g['idSchulgliederung'] for g in stammdaten.get('schulgliederungen') or []}
        neu_gl = []
        for b, gl, _ in gueltige:
            if gl['id'] not in vorhanden:
                call('POST', 'schule/schulgliederungen/create', json={
                    'idSchulgliederung': gl['id'], 'istDoppelqualifikation': b.gliederung in DOPPELQUALIFIKATION,
                    'sortierung': len(vorhanden) + 1, 'istSichtbar': True})
                vorhanden.add(gl['id'])
                neu_gl.append(b.gliederung)
        if neu_gl:
            print(f"✓ Gliederungen angelegt: {', '.join(neu_gl)}")

        # Fachklassen der Schule
        fachklassen = {(f['idSchulgliederung'], f['idFachklasse']): f for f in call('GET', 'fachklassen')}
        neu_fk = 0
        for b, gl, fk in gueltige:
            if (gl['id'], fk['id']) not in fachklassen:
                fachklassen[(gl['id'], fk['id'])] = call('POST', 'fachklassen/create', json={
                    'bezeichnung': fk['bezeichnung'], 'bezeichnungWeiblich': fk.get('bezeichnungW'),
                    'kuerzel': b.kurz, 'idFachklasse': fk['id'], 'idSchulgliederung': gl['id'],
                    'idDqrNiveau': dqr.get((b.gliederung, b.fachklasse)),
                    'istSichtbar': True, 'sortierung': len(fachklassen) + 1})
                neu_fk += 1
        print(f'✓ {neu_fk} Fachklassen angelegt')
    except (requests.exceptions.RequestException, RuntimeError) as exc:
        print(f'❌ {exc}')
        return 0, fehler + 1

    # Klassen je Abschnitt; eine Klasse behält ihr Kürzel und rückt jährlich einen Jahrgang weiter
    angelegt = 0
    historie = []
    vorige: Dict[str, dict] = {}
    for abschnitt in abschnitte:
        jahr = abschnitt['schuljahr']
        klassen = []
        for sortierung, (b, gl, fk) in enumerate(gueltige, start=1):
            for jg in range(1, b.jahre + 1):
                einschulung = jahr - (jg - 1)
                kuerzel = f'{b.kurz}{einschulung % 100:02d}A'
                vorgaenger = vorige.get(kuerzel)
                payload = {
                    'idSchuljahresabschnitt': abschnitt['id'], 'kuerzel': kuerzel,
                    'idJahrgang': jahrgaenge[f'{jg:02d}'], 'parallelitaet': 'A',
                    'sortierung': sortierung * 10 + jg,
                    'beschreibung': f"{fk['bezeichnung']} ({b.gliederung}), {jg}. Jahr",
                    'idSchulgliederung': gl['id'],
                    'idFachklasse': fachklassen[(gl['id'], fk['id'])]['id'],
                    'idBerufsbildendOrganisationsform': ORGANISATIONSFORM[b.form],
                    # Für BK und SB sieht der Katalog keine Klassenart vor
                    'idKlassenart': None,
                }
                if vorgaenger:
                    payload['idVorgaengerklasse'] = vorgaenger['id']
                try:
                    klasse = call('POST', 'klassen/create', json=payload)
                except (requests.exceptions.RequestException, RuntimeError) as exc:
                    print(f"  {jahr}/{abschnitt['abschnitt']} {kuerzel}: ❌ {exc}")
                    fehler += 1
                    continue
                angelegt += 1
                if vorgaenger:
                    try:
                        call('PATCH', f"klassen/{vorgaenger['id']}", json={'idFolgeklasse': klasse['id']})
                    except (requests.exceptions.RequestException, RuntimeError) as exc:
                        print(f'  {kuerzel} als Folgeklasse: ❌ {exc}')
                        fehler += 1
                # Folgeklasse im nächsten Schuljahr: gleiches Kürzel, solange der Bildungsgang läuft
                klassen.append({'id': klasse['id'], 'kuerzel': kuerzel, 'idJahrgang': payload['idJahrgang'],
                                'folge': kuerzel if jg < b.jahre else None,
                                'idVorgaengerklasse': payload.get('idVorgaengerklasse')})
        # Vorgänger: im selben Schuljahr die Klasse des 1. Halbjahrs, sonst die des Vorjahrs
        vorige = {k['kuerzel']: k for k in klassen}
        historie.append({'id': abschnitt['id'], 'schuljahr': jahr, 'abschnitt': abschnitt['abschnitt'],
                         'klassen': klassen})
        print(f"Abschnitt {jahr}/{abschnitt['abschnitt']}: {len(klassen)} Klassen")

    if historie and historie[-1]['klassen']:
        with open(CACHE_FILE, 'w', encoding='utf-8') as fh:
            json.dump([{'id': k['id'], 'kuerzel': k['kuerzel']} for k in historie[-1]['klassen']], fh,
                      indent=2, ensure_ascii=False)
        with open(HISTORY_CACHE_FILE, 'w', encoding='utf-8') as fh:
            json.dump(historie, fh, indent=2, ensure_ascii=False)
    print(f'Ergebnis: {angelegt} Klassen angelegt, {fehler} Fehler')
    return angelegt, fehler


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        cfg = json.load(fh)
    from populate_classes import fetch_stammdaten
    populate_berufskolleg_klassen(cfg, fetch_stammdaten(cfg))
