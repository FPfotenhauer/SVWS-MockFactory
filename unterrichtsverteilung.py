"""
Unterrichtsverteilung (App Unterrichte) für den aktuellen Schuljahresabschnitt.

In der Schule entsteht zuerst die Unterrichtsverteilung (UV), dann werden die Oberstufe
geplant und geblockt, und zuletzt baut die Stundenplanung den Plan. Die MockFactory erzeugt
die Daten in anderer Reihenfolge; dieses Skript baut die UV deshalb rückwärts aus dem, was
schon da ist:

- Grunddaten: UV-Fächer, UV-Lehrkräfte (Pflichtstundensoll und Anrechnungen per Import aus den
  Personalabschnittsdaten), Räume und Zeitraster aus dem Stundenplan, Stundentafeln je
  Jahrgang der Sek I aus dem Unterricht des Halbjahrs
- Planungsabschnitt für das Halbjahr mit Lehrkräften, Schülern (Server-Import, legt die
  UV-Klassen mit Schülergruppen an), Zeitraster und Klassenleitungen
- Lerngruppen: Klassenunterricht je Klasse und Fach; Kurse per Kursimport mit Schülergruppe,
  Lehrkräften und Schienen. Die Schienen der Oberstufe kommen aus der Blockung (je Jahrgang
  eigene), Kurse der Sek I, die im Stundenplan gleichzeitig liegen, bilden ebenfalls eine Schiene.
- Unterrichte: je Wochenstunde eine Einheit mit Lage, Raum und Lehrkraft aus dem Stundenplan;
  Stunden, die der Stundenplan nicht unterbringen konnte, bleiben ohne Lage.

Voraussetzung ist ein Stundenplan für den aktuellen Abschnitt (stundenplan.py). Gibt es für das
Halbjahr schon einen Planungsabschnitt, bleibt alles unverändert. Vorhandene Grunddaten werden
wiederverwendet.
"""

import collections
import json
from pathlib import Path
from typing import Dict, List, Tuple

import requests
import urllib3
from requests.auth import HTTPBasicAuth

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TIMEOUT = 300
BASE_DIR = Path(__file__).parent
UV = 'unterrichtsverteilung'
OBERSTUFE = {'EF', 'Q1', 'Q2'}
ZEITRASTER = 'Standard'


def _modus(werte: List[float]) -> float:
    """Häufigster Wert, bei Gleichstand der größere."""
    zaehler = collections.Counter(werte)
    return max(zaehler, key=lambda w: (zaehler[w], w))


def populate_unterrichtsverteilung(config) -> Tuple[int, int]:
    """Returns: (angelegte Unterrichte, Fehler)"""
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

    try:
        schule = call('GET', 'schule/stammdaten')
        abschnitt = next(a for a in schule['abschnitte'] if a['id'] == schule['idSchuljahresabschnitt'])
        jahr = abschnitt['schuljahr']
        ab, bis = ((f'{jahr}-08-01', f'{jahr + 1}-01-31') if abschnitt['abschnitt'] == 1
                   else (f'{jahr + 1}-02-01', f'{jahr + 1}-07-31'))
        if any(p['gueltigVon'] <= bis and (p.get('gueltigBis') or '9999') >= ab
               for p in call('GET', f'{UV}/planungsabschnitte/schuljahr/{jahr}')):
            print('↷ Für das aktuelle Halbjahr gibt es schon einen Planungsabschnitt')
            return 0, 0
        plaene = [p for p in call('GET', f"stundenplan/liste/{abschnitt['id']}") if p.get('aktiv')]
        if not plaene:
            print('⚠️  Kein aktiver Stundenplan im aktuellen Abschnitt, zuerst --populate-stundenplan')
            return 0, 0
        id_plan = plaene[0]['id']
        plan = call('GET', f'stundenplan/{id_plan}')
        sp_uv = call('GET', f'stundenplan/{id_plan}/unterrichtsverteilung')
        sp_unterrichte = call('GET', f'stundenplan/{id_plan}/unterrichte')
        kurse = call('GET', f"kurse/abschnitt/{abschnitt['id']}")
        faecher = call('GET', 'faecher')
        lehrer = call('GET', 'lehrer')
        jahrgaenge = {j['id']: j['kuerzel'] for j in call('GET', 'jahrgaenge')}
        klassen = [call('GET', f"klassen/{k['id']}") for k in sp_uv['klassen']]
    except (requests.exceptions.RequestException, RuntimeError, StopIteration) as exc:
        print(f'❌ {exc}')
        return 0, 1

    fehler = 0
    try:
        # --- Grunddaten: vorhandene wiederverwenden, fehlende anlegen
        grund = call('GET', f'{UV}/collections/grunddaten')

        def gueltig(x):
            return x['gueltigVon'] <= ab and (x.get('gueltigBis') or '9999') >= ab

        uv_fach = {f['idFach']: f['id'] for f in grund['faecher'] if gueltig(f)}
        neu = [{'idFach': f['id'], 'gueltigVon': ab} for f in faecher if f['id'] not in uv_fach]
        if neu:
            uv_fach.update({f['idFach']: f['id'] for f in call('POST', f'{UV}/faecher/create/multiple', json=neu)})

        uv_lehrer = {l['idKLehrer']: l['id'] for l in grund['lehrer'] if l.get('idKLehrer')}
        neu = [{'idKLehrer': l['id'], 'kuerzel': l['kuerzel'], 'nachname': l['nachname'], 'vorname': l['vorname']}
               for l in lehrer if l['id'] not in uv_lehrer and l.get('istAktiv', True)]
        if neu:
            angelegt = call('POST', f'{UV}/lehrer/create/multiple', json=neu)
            uv_lehrer.update({l['idKLehrer']: l['id'] for l in angelegt})
            ids = [l['id'] for l in angelegt]
            call('POST', f'{UV}/lehrer/pflichtstundensoll/import/personalabschnittsdaten', json=ids)
            call('POST', f'{UV}/lehrer/anrechnungsstunden/import/personalabschnittsdaten', json=ids)

        uv_raum = {r['kuerzel']: r['id'] for r in grund['raeume'] if gueltig(r)}
        neu = [{'kuerzel': r['kuerzel'], 'beschreibung': r.get('beschreibung'), 'groesse': r.get('groesse') or 30,
                'gueltigVon': ab} for r in plan['raeume'] if r['kuerzel'] not in uv_raum]
        if neu:
            uv_raum.update({r['kuerzel']: r['id'] for r in call('POST', f'{UV}/raeume/create/multiple', json=neu)})

        raster = next((z for z in grund['zeitraster'] if z.get('bezeichnung') == ZEITRASTER and gueltig(z)), None)
        if raster is None:
            raster = call('POST', f'{UV}/zeitraster/create', json={'bezeichnung': ZEITRASTER, 'gueltigVon': ab})
        uv_slot = {(e['wochentag'], e['stunde']): e['id'] for e in grund['zeitrastereintraege']
                   if e['idZeitraster'] == raster['id']}
        neu = [{'idZeitraster': raster['id'], 'wochentag': z['wochentag'], 'stunde': z['unterrichtstunde'],
                'beginn': z['stundenbeginn'], 'ende': z['stundenende']}
               for z in plan['zeitraster'] if (z['wochentag'], z['unterrichtstunde']) not in uv_slot]
        if neu:
            uv_slot.update({(e['wochentag'], e['stunde']): e['id']
                            for e in call('POST', f'{UV}/zeitraster/eintraege/create/multiple', json=neu)})

        # --- Planungsabschnitt mit Lehrkräften, Schülern, Klassen und Zeitraster
        pa = call('POST', f'{UV}/planungsabschnitte/create', json={
            'schuljahr': jahr, 'aktiv': True, 'gueltigVon': ab, 'gueltigBis': bis,
            'beschreibung': f"{abschnitt['abschnitt']}. Halbjahr {jahr}/{(jahr + 1) % 100:02d}"})
        id_pa = pa['id']
        aktive = {l['id'] for l in lehrer if l.get('istAktiv', True)}
        call('POST', f'{UV}/planungsabschnitt/lehrer/create/multiple', json=[
            {'idPlanungsabschnitt': id_pa, 'idLehrer': uv_lehrer[l]} for l in sorted(aktive) if l in uv_lehrer])
        bundle = call('POST', f'{UV}/planungsabschnitt/{id_pa}/schueler/import', json={
            'idSchuljahresabschnitt': abschnitt['id'], 'folgejahrgang': False, 'klassenzuweisungenUebernehmen': True,
            'versetzungsvermerkeBeruecksichtigen': False, 'createMissingKlassen': True})
        uv_klasse = {k['kuerzel']: k for k in bundle['klassen']}
        jahrgang_je_schueler = {s['idSchueler']: s['idJahrgang'] for s in bundle['planungsabschnittschueler']}
        call('POST', f'{UV}/planungsabschnitt/zeitraster/create', json={
            'idPlanungsabschnitt': id_pa, 'idZeitraster': raster['id'], 'idsJahrgaenge': sorted(jahrgaenge)})
        for k in klassen:
            for i, l in enumerate(k.get('klassenLeitungen') or []):
                if k['kuerzel'] in uv_klasse and l in uv_lehrer:
                    call('POST', f'{UV}/klassen/lehrer/create', json={
                        'idPlanungsabschnitt': id_pa, 'idKlasse': uv_klasse[k['kuerzel']]['id'],
                        'idLehrer': uv_lehrer[l], 'reihenfolge': i + 1})

        # --- Stundentafeln je Jahrgang (ohne Oberstufe) aus dem Unterricht des Halbjahrs
        schild_klasse = {k['id']: k for k in klassen}
        stunden_je_jg: Dict[int, Dict[int, List[float]]] = collections.defaultdict(lambda: collections.defaultdict(list))
        for ku in sp_uv['klassenunterricht']:
            jg = schild_klasse[ku['idKlasse']]['idJahrgang']
            if ku.get('wochenstunden'):
                stunden_je_jg[jg][ku['idFach']].append(ku['wochenstunden'])
        for k in kurse:
            for jg in k['idJahrgaenge']:
                stunden_je_jg[jg][k['idFach']].append(k['wochenstunden'])
        tafeln = {}
        for jg, je_fach in sorted(stunden_je_jg.items()):
            if jahrgaenge.get(jg) in OBERSTUFE:
                continue
            tafel = call('POST', f'{UV}/stundentafeln/create', json={
                'idJahrgang': jg, 'bezeichnung': f'Stundentafel Jahrgang {jahrgaenge[jg]}', 'gueltigVon': ab})
            tafeln[jg] = tafel['id']
            for fach, werte in sorted(je_fach.items()):
                for halbjahr in (1, 2):
                    call('POST', f'{UV}/stundentafeln/faecher/create', json={
                        'idStundentafel': tafel['id'], 'abschnitt': halbjahr, 'idFach': uv_fach[fach],
                        'wochenstunden': _modus(werte), 'davonErgaenzungsstunden': 0})
        patch = [{'id': uv_klasse[k['kuerzel']]['id'], 'idStundentafel': tafeln[k['idJahrgang']]}
                 for k in klassen if k['idJahrgang'] in tafeln and k['kuerzel'] in uv_klasse]
        if patch:
            call('PATCH', f'{UV}/klassen/patch/multiple', json=patch)

        # --- Lerngruppen für den Klassenunterricht
        lerngruppe_klasse: Dict[Tuple[int, int], int] = {}
        lerngruppenlehrer = []
        for ku in sp_uv['klassenunterricht']:
            kuerzel = schild_klasse[ku['idKlasse']]['kuerzel']
            if not ku.get('wochenstunden') or kuerzel not in uv_klasse:
                continue
            lg = call('POST', f'{UV}/lerngruppen/create', json={
                'id': -1, 'idPlanungsabschnitt': id_pa, 'idKlasse': uv_klasse[kuerzel]['id'],
                'idFach': uv_fach[ku['idFach']], 'wochenstunden': ku['wochenstunden'],
                'wochenstundenUnterrichtet': ku['wochenstunden']})
            lerngruppe_klasse[(ku['idKlasse'], ku['idFach'])] = lg['id']
            lerngruppenlehrer += [{'idPlanungsabschnitt': id_pa, 'idLerngruppe': lg['id'], 'idLehrer': uv_lehrer[l],
                                   'reihenfolge': i + 1, 'wochenstunden': ku['wochenstunden'],
                                   'wochenstundenAngerechnet': ku['wochenstunden']}
                                  for i, l in enumerate(ku.get('lehrer') or []) if l in uv_lehrer]
        if lerngruppenlehrer:
            call('POST', f'{UV}/lerngruppen/lehrer/create/multiple', json=lerngruppenlehrer)

        # --- Kurse per Kursimport (wie der Client: Schülergruppe, Kurs, Lerngruppe mit temporären IDs)
        lagen_je_kurs: Dict[int, frozenset] = collections.defaultdict(frozenset)
        for u in sp_unterrichte:
            if u.get('idKurs'):
                lagen_je_kurs[u['idKurs']] |= {u['idZeitraster']}
        sek1_schiene = {}
        gleichzeitig = collections.defaultdict(list)
        for k in kurse:
            if not k['schienen'] and lagen_je_kurs.get(k['id']):
                gleichzeitig[(tuple(sorted(k['idJahrgaenge'])), lagen_je_kurs[k['id']])].append(k['id'])
        nummer_band = collections.Counter()
        for (jgs, _), ids in sorted(gleichzeitig.items(), key=lambda x: (x[0][0], sorted(x[1]))):
            if len(ids) > 1:
                nummer_band[jgs] += 1
                for kid in ids:
                    sek1_schiene[kid] = (jgs, f'Band {nummer_band[jgs]}', 100 + nummer_band[jgs])

        daten = {k: [] for k in ('planungsabschnittlehrer', 'schienen', 'schuelergruppen', 'kurse', 'lerngruppen',
                                 'lerngruppenlehrer', 'lerngruppenschienen', 'schuelergruppenschueler')}
        temp = [0]

        def temp_id():
            temp[0] -= 1
            return temp[0]

        kursnummer = collections.Counter()
        schienen = {}
        sortierung = {}
        kurs_je_schluessel = {}
        for k in kurse:
            if k['idFach'] not in uv_fach:
                continue
            jgs = sorted({jahrgang_je_schueler[s['id']] for s in k['schueler'] if s['id'] in jahrgang_je_schueler}) \
                or sorted(k['idJahrgaenge'])
            name_jg = '/'.join(jahrgaenge.get(j, str(j)) for j in jgs)
            gruppe = {'id': temp_id(), 'idPlanungsabschnitt': id_pa, 'bezeichnung': f"{name_jg} {k['kuerzel']}",
                      'idsJahrgaengeErlaubt': jgs, 'idsGruppenErlaubt': []}
            daten['schuelergruppen'].append(gruppe)
            schluessel = (uv_fach[k['idFach']], k['kursartAllg'])
            kursnummer[schluessel] += 1
            kurs_je_schluessel[schluessel + (kursnummer[schluessel],)] = k
            kurs = {'id': temp_id(), 'idPlanungsabschnitt': id_pa, 'idSchuljahresabschnitt': abschnitt['id'],
                    'idFach': uv_fach[k['idFach']], 'kursart': k['kursartAllg'], 'kursnummer': kursnummer[schluessel],
                    'idSchuelergruppe': gruppe['id']}
            daten['kurse'].append(kurs)
            lg = {'id': temp_id(), 'idPlanungsabschnitt': id_pa, 'idKurs': kurs['id'],
                  'wochenstunden': k['wochenstunden'], 'wochenstundenUnterrichtet': k['wochenstunden']}
            daten['lerngruppen'].append(lg)
            kurslehrer = ([k['idLehrer']] if k.get('idLehrer') else []) + [w['idLehrer'] for w in k['weitereLehrer']]
            daten['lerngruppenlehrer'] += [
                {'idPlanungsabschnitt': id_pa, 'idLerngruppe': lg['id'], 'idLehrer': uv_lehrer[l], 'reihenfolge': i + 1,
                 'wochenstunden': k['wochenstunden'], 'wochenstundenAngerechnet': k['wochenstunden']}
                for i, l in enumerate(kurslehrer) if l in uv_lehrer]
            daten['schuelergruppenschueler'] += [
                {'idPlanungsabschnitt': id_pa, 'idSchuelergruppe': gruppe['id'], 'idSchueler': s['id']}
                for s in k['schueler'] if s['id'] in jahrgang_je_schueler]
            bezeichnungen = [(tuple(jgs), f'Schiene {n}', n) for n in k['schienen']]
            if k['id'] in sek1_schiene:
                bezeichnungen.append(sek1_schiene[k['id']])
            for jg_schiene, name, nr in bezeichnungen:
                if (jg_schiene, name) not in schienen:
                    sortierung[(jg_schiene, name)] = (min(jg_schiene), nr)
                    schienen[(jg_schiene, name)] = {
                        'id': temp_id(), 'idPlanungsabschnitt': id_pa, 'nummer': 0,
                        'bezeichnung': f"{'/'.join(jahrgaenge.get(j, str(j)) for j in jg_schiene)} {name}",
                        'idsJahrgaengeErlaubt': list(jg_schiene)}
                    daten['schienen'].append(schienen[(jg_schiene, name)])
                daten['lerngruppenschienen'].append({'idPlanungsabschnitt': id_pa, 'idLerngruppe': lg['id'],
                                                     'idSchiene': schienen[(jg_schiene, name)]['id']})
        # Schienen nach Jahrgang und Nummer durchzählen
        for nr, schluessel in enumerate(sorted(schienen, key=lambda x: sortierung[x]), start=1):
            schienen[schluessel]['nummer'] = nr
        importiert = call('POST', f'{UV}/planungsabschnitt/{id_pa}/kurse/import', json=daten)
        uv_kurs = {(x['idFach'], x['kursart'], x['kursnummer']): x['id'] for x in importiert['kurse']}
        lerngruppe_kurs = {}
        lerngruppe_je_uvkurs = {lg['idKurs']: lg['id'] for lg in importiert['lerngruppen']}
        for schluessel, k in kurs_je_schluessel.items():
            if schluessel in uv_kurs:
                lerngruppe_kurs[k['id']] = lerngruppe_je_uvkurs[uv_kurs[schluessel]]

        # --- Unterrichte mit Lage, Raum und Lehrkraft aus dem Stundenplan
        alle = call('GET', f'{UV}/collections/planungsabschnitte/{id_pa}')
        ids_lerngruppen = [lg['id'] for lg in alle['lerngruppen']]
        einheiten = collections.defaultdict(list)
        for u in call('POST', f'{UV}/unterrichte/create/lerngruppe/multiple', json=ids_lerngruppen):
            einheiten[u['idLerngruppe']].append(u['id'])
        lgl = {(x['idLerngruppe'], x['idLehrer']): x['id'] for x in alle['lerngruppenlehrer']}
        sp_slot = {z['id']: (z['wochentag'], z['unterrichtstunde']) for z in plan['zeitraster']}
        sp_raum = {r['id']: r['kuerzel'] for r in plan['raeume']}
        lagen, raeume, lehrkraefte = [], [], []
        ohne_lerngruppe = 0
        for u in sorted(sp_unterrichte, key=lambda u: sp_slot[u['idZeitraster']]):
            if u.get('idKurs'):
                id_lg = lerngruppe_kurs.get(u['idKurs'])
            else:
                id_lg = lerngruppe_klasse.get((u['klassen'][0], u['idFach'])) if u.get('klassen') else None
            if id_lg is None or not einheiten[id_lg]:
                ohne_lerngruppe += 1
                continue
            id_u = einheiten[id_lg].pop(0)
            lagen.append({'id': id_u, 'idZeitrasterEintrag': uv_slot[sp_slot[u['idZeitraster']]]})
            raeume += [{'idPlanungsabschnitt': id_pa, 'idUnterricht': id_u, 'idRaum': uv_raum[sp_raum[r]]}
                       for r in u.get('raeume') or []]
            lehrkraefte += [{'idPlanungsabschnitt': id_pa, 'idUnterricht': id_u,
                             'idLerngruppenLehrer': lgl[(id_lg, uv_lehrer[l])]}
                            for l in u.get('lehrer') or [] if (id_lg, uv_lehrer.get(l)) in lgl]
        for i in range(0, len(lagen), 500):
            call('PATCH', f'{UV}/unterrichte/patch/multiple', json=lagen[i:i + 500])
        for r in raeume:
            call('POST', f'{UV}/unterrichte/raeume/create', json=r)
        for l in lehrkraefte:
            call('POST', f'{UV}/unterrichte/lerngruppenlehrer/create', json=l)
    except (requests.exceptions.RequestException, RuntimeError, KeyError) as exc:
        print(f'❌ {exc}')
        return 0, fehler + 1

    gesamt = sum(len(v) for v in einheiten.values()) + len(lagen)
    print(f"✓ Unterrichtsverteilung {pa['beschreibung']}: {len(alle['lerngruppen'])} Lerngruppen "
          f"({len(lerngruppe_klasse)} Klassenunterricht, {len(lerngruppe_kurs)} Kurse), {len(daten['schienen'])} Schienen, "
          f"{len(tafeln)} Stundentafeln")
    print(f'  Unterrichte: {gesamt}, davon {len(lagen)} mit Lage, {len(raeume)} Raum- und '
          f'{len(lehrkraefte)} Lehrkraftzuordnungen')
    if gesamt > len(lagen):
        print(f'  ⚠️  {gesamt - len(lagen)} Unterrichte ohne Lage (im Stundenplan nicht verplant)')
    if ohne_lerngruppe:
        print(f'  ⚠️  {ohne_lerngruppe} Stunden des Stundenplans ohne passende Lerngruppe')
    return gesamt, fehler


if __name__ == '__main__':
    with open(BASE_DIR / 'config.json', encoding='utf-8') as fh:
        populate_unterrichtsverteilung(json.load(fh))
