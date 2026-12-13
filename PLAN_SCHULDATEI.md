# Plan: Schuldatei und neue SVWS-Endpunkte für die MockFactory

Stand: 13.12.2026. Geprüft gegen den lokalen SVWS-Server (1.6.0-SNAPSHOT, `dev` @ 677983e3c5).

## Ausgangslage

- `openAPI/server.json` (1.4 → 1.6, 686 → 857 Pfade) und `katalogdaten/allinone.json` sind aktualisiert.
- Die Schuldatei enthält 18 Testschulen der MockFactory: **593001–593018** (Art 15, `amtsbez3 = "Mockingfactory"`, alle in Wuppertal). Weitere 59er-Nummern sind BiPo-Testschulen ("Testschule DZP") oder Landesbehörden.

| Nr. | Schulform | Nr. | Schulform |
|---|---|---|---|
| 593001 | Grundschule | 593010 | Hibernia |
| 593002 | Hauptschule | 593011 | Waldorfförderschule |
| 593003 | Volksschule | 593012 | Gymnasium |
| 593004 | Förderschule | 593013 | Weiterbildungskolleg |
| 593005 | Realschule | 593014 | Berufskolleg |
| 593006 | PRIMUS | 593015 | Klinikschule |
| 593007 | Sekundarschule | 593016 | Förderschule Realschule |
| 593008 | Gesamtschule | 593017 | Förderschule Gymnasium |
| 593009 | Freie Waldorfschule | 593018 | Förderschule Berufskolleg |

## Testschulen anlegen: Init mit Vorlage-Schule, dann umschreiben

`init/593001` usw. liefern **404**: Der Server akzeptiert nur Art 1 (Testschulen haben Art 15), und die ausgelieferte Schuldatei enthält 593001–593018 nicht. `PATCH schulNr` ist gesperrt.

Bewährter Umweg, am 13.12.2026 mit 192806 → 593008 nachgestellt: mit einer echten Schule gleicher Schulform initialisieren, dann Schulnummer und Adresse direkt in der Datenbank ändern.

## Phase 0: Umweg in der MockFactory (umgesetzt)

`testschule.py`, aufgerufen über `--testschule NR` zusammen mit `--setup`, `--init-db` oder `--full-setup` (siehe README). Vorlage wählen, initialisieren, per SQL umschreiben, Schuldatei abrufen, Stammdaten prüfen. `init_schooldata.py` überschreibt Testschulen nicht mehr.

Einschränkung: `GET /schuldatei/schule/593008` (auch `/schultraeger`, `/schulaufsicht`) liefert 500, vermutlich weil nur 100000–199999 vorgesehen ist. `/schuldatei/organisationseinheit/{nr}` und `/teilstandorte/{nr}/{abschnitt}` funktionieren.

Optional später im SVWS-Server: Init für Art 15 zulassen und die ausgelieferte Schuldatei aktualisieren (`./gradlew :svws-schulen:updateSchuldatei`). Dann entfällt der Umweg.

## Phase 1: MockFactory an die API 1.6 anpassen (umgesetzt)

Behoben: Förderschwerpunkte (`bezeichnung`), Staatsangehörigkeit der Erzieher (`idStaatsangehoerigkeit`), Anlage von Fächern (keine `id` und `referenziertInAnderenTabellen` mehr), Fachschlüssel `NA` → `NW`, Lesen von `einschulungsjahrGrundschule`, Leistungsdaten seriell (parallel: HTTP 500). Die geprüften Pfade bei Telefon und Betrieben waren in Ordnung.

Referenz: `--full-setup` mit 192806 (GE) ohne HTTP-Fehler in 1:19 Minuten. Andere Schulformen sind noch nicht durchgelaufen.

Offen: Für EF, Q1 und Q2 gibt es keine Stundentafel, diese Schüler bekommen keine Leistungsdaten (gehört zu Block D).

## Phase 2: Schuldatei nutzen

Neues Modul `schuldatei.py` mit zwei Quellen (der Direktabruf aus `testschule.py` zieht dorthin um):

- **Vor dem Init:** Direktabruf von `.../export/json/konten` und `/katalog`, lokal gecacht (ca. 30 MB, per `.gitignore` ausgeschlossen).
- **Nach dem Init:** `POST /schuldatei/abruf/0`, dann `GET /schuldatei/konten`, `/kataloge`, `/organisationseinheit/{nr}`. Der Abruf wurde am lokalen Server erfolgreich getestet.

Damit:

1. Schulen-Katalog aus der Schuldatei füllen (Art 1, nicht aufgelöst; Auswahl nach Region und Schulform statt 190 fester Zeilen). `Schulen.csv`, `SchulenTest.csv`, `schulen.json`, `convert_schulen_csv_to_json.py` und `SCHULFORM_MAPPING` entfallen.
2. Neue Option `--alle-testschulen`: je Schule ein Schema (`testschule_593008`) und ein kompletter Lauf.
3. Gliederungen, Förderschwerpunkte und Merkmale der Schule aus der Schuldatei übernehmen und die Datengenerierung danach steuern.

Die Testschulen sind dort noch dünn gepflegt (Gliederungen nur bei 593004, 593011, 593012, 593015). Für Ganztag, Teilstandorte oder Bildungsgänge (BK) müssten die Einträge in der Schuldatei ergänzt werden.

## Phase 3: Bessere Demo-Daten mit neuen Endpunkten

In dieser Reihenfolge, jeder Block einzeln nutzbar:

| Block | Inhalt | Endpunkte (unter `/db/{schema}`) |
|---|---|---|
| A. Historie | Mehrere Schuljahre je Schüler mit Noten, Abschlüssen, Vorschulen | `schule/schuljahresabschnitte/vor-erstem`, `schueler/lernabschnittsdaten`, `schueler/leistungsdaten/create/multiple`, `schueler/bisherigeSchule/multiple`, `schueler/schulbesuch` |
| B. Lehrkräfte | Lehramt, Fächer, Funktionen, Schulleitung, Stunden, Unterricht | `lehrer/personaldaten/...`, `lehrer/funktionen`, `lehrer/schulleitung`, `lehrer/personalabschnittsdaten`, `lehrer/unterrichtsdaten/{abschnitt}/unterricht/create` |
| C. Unterricht | Kurse, Unterrichtsverteilung, Zeitraster, Stundenplan | `kurse/create`, `kurse/kursLehrer/create/multiple`, `unterrichtsverteilung/...` (u. a. `lerngruppen/create/from/klassen`, `stundentafeln/import`), `stundenplan/...` |
| D. Oberstufe | Fachwahlen, Klausurplanung, Abitur (GY, GE, WBK) | `gost/schueler/...`, `gost/klausuren/...`, `abitur` |
| E. Schulformen | BK-Klassen (heute übersprungen), Gliederungen, Ankreuzkompetenzen | `fachklassen/create`, `schule/schulgliederungen/create`, `schule/ankreuzkompetenzen/...` |
| F. Extras | Logo, Schulwechsel, Wiedervorlagen, Zusatzerhebungen | `schule/logoverwaltung/logos`, `schulwechsel/...`, `wiedervorlage/neu`, `statistik/zusatzerhebungen/...` |

Nicht aufrufen: `email/send`, `statistik/abgabe` und die Laufbahnplanungs-E-Mail, weil sie nach außen senden.

Sinnvoll vor Block A: die HTTP-Aufrufe (Auth, Basis-URL, Retry) in einen gemeinsamen Client ziehen. Heute baut jedes Skript sie selbst.

## Offene Fragen

1. Wie gibt man beim Endpunkt `konten` Schulnummern an? `/konten/593001` liefert 401, die probierten Query-Parameter werden ignoriert.
2. Gefunden wurden 18 statt 16 Testschulen: sollen alle unterstützt werden?
