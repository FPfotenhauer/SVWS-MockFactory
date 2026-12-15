"""
Legt die Abgänger der früheren Schuljahre an (nur mit "zeitraum" und jahreZurueck > 0).

Je früherem Schuljahr verlässt ein Abschlussjahrgang die Schule: Schüler mit Status 8
(Abschluss), deren letzter Lernabschnitt im 2. Halbjahr dieses Schuljahres in der
obersten Jahrgangsstufe liegt. Sie werden an .schueler_cache.json angehängt, damit die
Patch-Schritte und die Leistungsdaten sie mit versorgen.
"""

import json
from datetime import date
from pathlib import Path
from typing import List, Tuple

import requests
from requests.auth import HTTPBasicAuth
from urllib3.exceptions import InsecureRequestWarning

from pruefungsordnung import lade_katalog
from klassendaten import (
    OHNE_ALLGEMEINBILDENDE_FORM, ergaenze_lernabschnitt, lade_foerderschwerpunkte,
    lernabschnitt_felder, schulprofil, waehle_foerderschwerpunkt,
)
from populate_schueler import (
    RAND,
    build_religion_buckets,
    build_gender_mix,
    fetch_religionen,
    fetch_stammdaten,
    load_nachnamen,
    load_vornamen,
    pick_first_names,
    random_birthdate_for_age_range,
    resolve_age_range,
    start_yeargroup_level_for_form,
    weighted_pick_religion_id,
    yeargroup_level,
)
from zeitraum import lies_zeitraum

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

STATUS_ABSCHLUSS = 8
ENTLASSGRUND_NORMALER_ABSCHLUSS = 2
REQUEST_TIMEOUT = 20
SCHUELER_CACHE = Path(__file__).parent / '.schueler_cache.json'
HISTORY_CACHE = Path(__file__).parent / '.klassen_historie_cache.json'


def abschlussart(schulform: str, level: int):
    """Schlüssel des allgemeinbildenden Abschlusses (Katalog SchulabschlussAllgemeinbildend) oder None."""
    if level >= 13:
        return 'K'  # Abitur
    if level == 10:
        if schulform == 'H':
            return 'D'  # Erweiterter Erster Schulabschluss
        return RAND.choice(['F', 'G'])  # Mittlerer Schulabschluss ohne/mit Oberstufenberechtigung
    return None


def _load(path: Path) -> list:
    if not path.exists():
        return []
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def populate_abgaenger(config) -> Tuple[int, int]:
    """
    Returns:
        Tuple of (created_count, failed_count)
    """
    print('\n=== Lege die Abgänger früherer Schuljahre an ===\n')

    zeitraum = lies_zeitraum(config)
    if zeitraum is None or zeitraum.jahre_zurueck == 0:
        print('ℹ️  Ohne frühere Schuljahre ("zeitraum.jahreZurueck") gibt es keine Abgänger.')
        return 0, 0

    history = _load(HISTORY_CACHE)
    cache = _load(SCHUELER_CACHE)
    if not history or not cache:
        print('❌ Bitte zuerst --populate-classes und --populate-schueler ausführen.')
        return 0, 1
    if any(s.get('abgaenger') for s in cache):
        print('ℹ️  Die Abgänger sind bereits angelegt.')
        return 0, 0

    try:
        stammdaten = fetch_stammdaten(config)
        schulform = (stammdaten.get('schulform') or '').upper()
        religion_buckets = build_religion_buckets(fetch_religionen(config))
    except requests.exceptions.RequestException as exc:
        print(f'❌ Fehler beim Laden der Stammdaten: {exc}')
        return 0, 1

    nachnamen = load_nachnamen()
    vornamen_m = load_vornamen('vornamen_m.json')
    vornamen_w = load_vornamen('vornamen_w.json')

    # Ein Abschlussjahrgang ist so groß wie ein heutiger Jahrgang im Schnitt
    regulaer = [s for s in cache if s.get('statusOverride') != 0]
    jahrgaenge = {s.get('jahrgangKuerzel') for s in regulaer}
    if not jahrgaenge:
        print('❌ Keine Schüler als Vorlage für die Jahrgangsstärke vorhanden.')
        return 0, 1
    staerke = round(len(regulaer) / len(jahrgaenge))

    db = config['database']
    base_url = f"https://{db['server']}:{db['httpsport']}/db/{db['schema']}"
    session = requests.Session()
    session.auth = HTTPBasicAuth(db['username'], db['password'])
    session.verify = False

    profil = schulprofil(stammdaten)
    foerderschwerpunkte = {}
    if profil.foerderschwerpunkte:
        try:
            foerderschwerpunkte = lade_foerderschwerpunkte(session, base_url)
        except requests.exceptions.RequestException as exc:
            print(f'⚠️  Förderschwerpunkte konnten nicht geladen werden: {exc}')

    katalog = []
    try:
        katalog = lade_katalog(session, base_url)
    except requests.exceptions.RequestException as exc:
        print(f"⚠️  Prüfungsordnungen konnten nicht geladen werden: {exc}")

    created = 0
    failed = 0
    neue: List[dict] = []
    start_level = start_yeargroup_level_for_form(schulform)

    for jahr in sorted({a['schuljahr'] for a in history[:-1] if a['schuljahr'] < zeitraum.schuljahr}):
        abschnitt = [a for a in history if a['schuljahr'] == jahr][-1]
        # Oberste Jahrgangsstufe: Klassen ohne Folgeklasse
        klassen = [k for k in abschnitt['klassen'] if k['folge'] is None]
        if not klassen:
            continue
        kuerzel_jg = klassen[0]['kuerzel']
        kuerzel_jg = kuerzel_jg if kuerzel_jg in ('EF', 'Q1', 'Q2') else kuerzel_jg[:2]
        level = yeargroup_level(kuerzel_jg)
        if level is None:
            continue
        aufnahmejahr = jahr - (level - start_level)
        min_age, max_age = resolve_age_range(schulform, kuerzel_jg, None)
        ok = 0

        for index, geschlecht in enumerate(build_gender_mix(staerke, db.get('schuelerDiversGeschlechtCode', 5))):
            klasse = klassen[index % len(klassen)]
            vorname, alle_vornamen = pick_first_names(geschlecht, vornamen_m, vornamen_w)
            daten = {
                'nachname': RAND.choice(nachnamen),
                'vorname': vorname,
                'alleVornamen': alle_vornamen,
                'geschlecht': geschlecht,
                'geburtsdatum': random_birthdate_for_age_range(min_age, max_age, date(jahr, 8, 1)),
                'anmeldedatum': date(aufnahmejahr, 2, 1).isoformat(),
                'aufnahmedatum': date(aufnahmejahr, 8, 1).isoformat(),
                'idReligion': weighted_pick_religion_id(religion_buckets),
                'idSchuljahresabschnitt': abschnitt['id'],
                'idJahrgang': klasse['idJahrgang'],
                'idKlasse': klasse['id'],
            }
            id_foerderschwerpunkt = waehle_foerderschwerpunkt(profil, foerderschwerpunkte, RAND)
            try:
                payload = {**daten, 'status': STATUS_ABSCHLUSS}
                resp = session.post(f'{base_url}/schueler/create', json=payload, timeout=REQUEST_TIMEOUT)
                # Der Server nimmt nicht jeden Divers-Code an
                if resp.status_code == 400 and 'Geschlecht' in resp.text:
                    daten['geschlecht'] = payload['geschlecht'] = RAND.choice([3, 4])
                    resp = session.post(f'{base_url}/schueler/create', json=payload, timeout=REQUEST_TIMEOUT)
                if resp.status_code not in (200, 201):
                    failed += 1
                    print(f"  {vorname} {daten['nachname']}: ❌ HTTP {resp.status_code} - {resp.text[:150]}")
                    continue
                schueler_id = resp.json()['id']
                if schulform not in OHNE_ALLGEMEINBILDENDE_FORM:
                    fehler = ergaenze_lernabschnitt(
                        session, base_url, schueler_id, lernabschnitt_felder(jahr, profil, id_foerderschwerpunkt, kuerzel_jg, katalog, klasse))
                    if fehler:
                        failed += 1
                        print(f"  {vorname} {daten['nachname']}: ❌ Organisationsform/Klassenart: {fehler}")

                entlassung = {
                    'entlassdatumDieseSchule': date(jahr + 1, 7, 31).isoformat(),
                    'idEntlassjahrgangDieseSchule': klasse['idJahrgang'],
                    'idEntlassgrundDieseSchule': ENTLASSGRUND_NORMALER_ABSCHLUSS,
                }
                art = abschlussart(schulform, level)
                if art:
                    entlassung['schluesselAbschlussartAllgemeinbildendDieseSchule'] = art
                patch = session.patch(f'{base_url}/schueler/{schueler_id}/schulbesuch',
                                      json=entlassung, timeout=REQUEST_TIMEOUT)
                if patch.status_code not in (200, 204):
                    failed += 1
                    print(f"  {vorname} {daten['nachname']}: ❌ Entlassdaten HTTP {patch.status_code} - {patch.text[:150]}")
            except requests.exceptions.RequestException as exc:
                failed += 1
                print(f"  {vorname} {daten['nachname']}: ❌ Fehler: {exc}")
                continue

            created += 1
            ok += 1
            neue.append({
                **daten,
                'id': schueler_id,
                'requestedGeschlecht': geschlecht,
                'jahrgangKuerzel': kuerzel_jg,
                'klassenKuerzel': klasse['kuerzel'],
                'statusOverride': STATUS_ABSCHLUSS,
                'abgaenger': True,
                'idFoerderschwerpunkt': id_foerderschwerpunkt,
            })

        print(f'Abschluss {jahr + 1}: {ok} Schüler aus Jahrgang {kuerzel_jg}')

    if neue:
        with open(SCHUELER_CACHE, 'w', encoding='utf-8') as f:
            json.dump(cache + neue, f, indent=2, ensure_ascii=False)

    print(f'\nErgebnis: {created} erfolgreich, {failed} fehlgeschlagen')
    return created, failed


if __name__ == '__main__':
    from check_server import load_config

    populate_abgaenger(load_config())
