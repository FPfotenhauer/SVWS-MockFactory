# SVWS-MockFactory

Eine Factory um im SVWS-Server Demonstrationsdatenbanken zu erstellen über die API.

Dieses Python-Programm erstellt realistische Testdatenbanken für den SVWS-Server über dessen REST-API. Die Verbindungsdaten und Konfiguration sind in der `config.json` hinterlegt.

## Features

- ✓ **Server-Status prüfen**: Verbindung zum SVWS-Server testen
- ✓ **Datenbank-Schema verwalten**: Erstellen, löschen, auflisten
- ✓ **Datenbank initialisieren**: Schema mit Schulnummer und Schulinformationen initialisieren
- ✓ **Kataloge füllen**: Automatische Befüllung der Schuldatenbank-Kataloge
  - Schulen (aus der Schuldatei, ohne Einstellung die Schulen im Kreis der eigenen Schule)
  - Fahrschülerarten (15 Einträge)
  - Einwilligungsarten (7 Einträge aus katalogdaten/einwilligungen.json)
  - Förderschwerpunkte (10+ Einträge, schulformabhängig)
  - Floskelgruppen (11 Einträge aus katalogdaten/Floskelgruppenart.json)
  - Floskeln (47 Einträge aus katalogdaten/Floskeln.csv)
  - Haltestellen (10 Einträge aus katalogdaten/haltestellen.txt mit Zufallsdistanzen)
  - Lernplattformen (Einträge aus katalogdaten/lernplattformen.txt)
  - Vermerkarten (7 Einträge aus katalogdaten/vermerkarten.txt)
  - Betriebe (konfigurierbare Anzahl synthetischer Einträge mit je 2 Ansprechpartnern)
  - Kindergarten (20 synthetische Einträge, nur für Schulformen G, PS, S, V, WF)
  - Lehrkräfte (konfigurierbare Anzahl, standardmäßig 100 aus config.json)
  - Klassen (dynamisch basierend auf Schülerzahl und Schulform)
- ✓ **Schulstammdaten patchen**: Aktualisiert Schulinformationen nach der Initialisierung mit Test-Werten
- ✓ **Lehrkräfte generieren**: Realistische Lehrkräftedaten mit Geschlecht, Titel, Amtsbezeichnung, Adressen und Kontaktdaten
- ✓ **Klassen erstellen**: Dynamische Klassengenerierung basierend auf Schülerzahl (~25 Schüler/Klasse) mit schulformspezifischen Jahrgängen und automatischer Klassenleiterzuweisung
- ✓ **Schülerdaten generieren**: Realistische Schülerdaten erstellen (schulform-/jahrgangsbasiert)
- ✓ **Schüler-Telefonnummern anlegen**: Legt pro Schüler zwei Telefonnummern über Telefonarten an
- ✓ **Schüler-Schulbesuch patchen**: Setzt für Zieljahrgänge eine Grundschule aus dem Schulenkatalog
- ✓ **Schüler-Sprachbelegungen anlegen**: Legt für Zieljahrgänge zwei Sprachbelegungen (E/S) an
- ✓ **Schüler-Misc-Daten anlegen**: Legt pro Schüler drei zufällige Vermerke an und setzt Einwilligungen/Lernplattformen auf aktiv
- ✓ **Schüler-Erzieherdaten anlegen**: Legt pro Schüler zwei Erzieher-Personen an (1. Person weiblich, 2. Person männlich)
- ✓ **Schüler-Betrieb zuordnen**: Ordnet jedem Schüler einen zufälligen Betrieb zu

## Installation

### Voraussetzungen
- Python 3.8 oder höher
- Zugriff auf einen SVWS-Server

### Setup

1. Repository klonen und in das Verzeichnis wechseln:
```bash
cd SVWS-MockFactory
```

2. Virtuelle Umgebung erstellen und aktivieren:
```bash
python3 -m venv venv
source venv/bin/activate  # Unter Windows: venv\Scripts\activate
```

3. Abhängigkeiten installieren:
```bash
pip install -r requirements.txt
```

4. Konfiguration anpassen:
```bash
cp config.example.json config.json
# Dann config.json mit eigenen Werten bearbeiten
```

## Konfiguration

Die `config.json` enthält alle notwendigen Verbindungsdaten:

```json
{
  "database": {
    "server": "your-server-hostname",
    "httpsport": 8443,
    "schema": "your-schema-name",
    "mariadbroot": "your-mariadb-root-user",
    "mariadbdbrootpassword": "your-mariadb-root-password",
    "dbusername": "your-db-username",
    "dbpassword": "your-db-password",
    "username": "your-admin-username",
    "password": "your-admin-password",
    "schulnummer": 123456,
    "anzahllehrer": 100,
    "anzahlschueler": 1200,
    "anzahlbetriebe": 150,

  "language_workers": 1,
    "telefon_workers": 1,
    "misc_workers": 1,
    "parents_workers": 1,
    "company_workers": 1,

    "useOpenPlzStreetLookup": true,
    "openPlzRequestLimit": 150
  }
}
```

### Konfigurationsparameter

- **server**: Hostname oder IP-Adresse des SVWS-Servers
- **httpsport**: HTTPS-Port des Servers (Standard: 8443)
- **schema**: Name des Datenbankschemas
- **mariadbroot/mariadbdbrootpassword**: Root-Zugangsdaten für Admin-Operationen (Schema erstellen/löschen)
- **dbusername/dbpassword**: Zugangsdaten für Datenbankoperationen (Server-Status)
- **username/password**: Zugangsdaten für API-Operationen (Schema-Initialisierung)
- **schulnummer**: Schulnummer für die Initialisierung
- **anzahllehrer**: Anzahl zu generierender Lehrkräfte (Standard: 100)
- **anzahlschueler**: Anzahl zu generierender Schüler (für Klassenberechnung)
- **anzahlbetriebe**: Anzahl zu generierender Betriebe (Standard: 150)

Zusätzliche optionale Tuning-Parameter:
- **language_workers**: Parallelität für `--patch-schueler-language` (Default intern: 1 bei fehlender Konfiguration)
- **telefon_workers**: Parallelität für `--patch-schueler-telefon` (Default intern: 1 bei fehlender Konfiguration)
- **misc_workers**: Parallelität für `--patch-schueler-misc` (Default intern: 1 bei fehlender Konfiguration)
- **parents_workers**: Parallelität für `--patch-schueler-parents` (Default intern: 1 bei fehlender Konfiguration)
- **company_workers**: Parallelität für `--patch-schueler-company` (Default intern: 1 für den Create-Endpunkt bei fehlender Konfiguration)
- **leistung_workers**: Parallelität für `--populate-schueler-leistungsdaten` (Default intern: 1; parallele Anlage führt auf dem Server zu HTTP 500)
- **company_assignment_endpoint**: Erzwingt einen einzelnen Endpoint-Template-Pfad für Schüler-Betriebszuordnung
- **company_assignment_endpoints**: Priorisierte Liste von Endpoint-Template-Pfaden für den Endpunkt-Preflight

### Zeitraum der Datenbank (optional)

```json
"zeitraum": {
  "schuljahr": 2025,
  "abschnitt": 1,
  "jahreZurueck": 4
}
```

Der Block steht in der `config.json` neben `database` und `schooldata`.

- **schuljahr** / **abschnitt**: Stand der Datenbank, also der aktuelle Schuljahresabschnitt der Schule (2025 / 1 = 1. Halbjahr 2025/26). `abschnitt` ist optional (Standard: 1)
- **jahreZurueck**: Anzahl der Schuljahre davor, jeweils ab dem 1. Halbjahr (Standard: 0, höchstens 20)

Der Server initialisiert immer im aktuellen Abschnitt. Direkt danach (`--init-db`, `--setup`, `--full-setup`) legt die MockFactory die fehlenden Abschnitte an und schaltet auf den Zielabschnitt um. Alter, Aufnahme-, Zuzugs- und Vertragsdaten sowie die Förderschwerpunkte richten sich dann nach diesem Stand: Liegt das heutige Datum nicht im Zielabschnitt, gilt der 1. Oktober bzw. 1. April.

Beachte:
- Angelegte Abschnitte lassen sich nicht wieder löschen. Liegt das Ziel vor dem aktuellen Jahr, bleiben die späteren Abschnitte leer stehen.
- Den Block vor der Initialisierung setzen und für die weiteren Befüllungsschritte unverändert lassen.
- `--populate-classes` legt die Klassen in allen Abschnitten vom Beginn der Historie bis zum Ziel an (siehe [Klassen erstellen](#klassen-erstellen-dynamisch)).
- `--populate-schueler-leistungsdaten` ergänzt die früheren Lernabschnitte der Schüler samt Noten (siehe [Laufbahnen und Noten](#laufbahnen-und-noten)).

Ohne `zeitraum` bleibt die Datenbank im Abschnitt des Init, und es gilt das heutige Datum.

## Sicherheit

⚠️ **Wichtig**: Die `config.json` enthält sensitive Anmeldedaten und sollte **niemals** in die Versionskontrolle committed werden.

- `.gitignore` ist bereits konfiguriert, um `config.json` zu ignorieren
- Verwende `config.example.json` als Vorlage
- Alle Credentials im Repository sind Platzhalter und keine echten Zugangsdaten
- Schütze deine `config.json` vor unauthorisiertem Zugriff

## Verwendung

### Hauptanwendung

```bash
python3 mockfactory.py --help
```

### Komplettes Setup mit allen Katalogen (empfohlen)

Führt alle Schritte aus: Schema löschen → Schema erstellen → Datenbank initialisieren → alle Kataloge befüllen:

```bash
python3 mockfactory.py --full-setup
```

Dies ist die einfachste Methode für ein komplettes Setup mit allen Katalogen und wird empfohlen.

**Workflow** (25 Schritte):
1. Server-Erreichbarkeit prüfen
2. Datenbank-Schema erstellen
3. Datenbank initialisieren + Schulstammdaten mit Testwerten patchen
4. Fahrschülerarten befüllen (15 Einträge)
5. Einwilligungsarten befüllen (7 Einträge)
6. Förderschwerpunkte befüllen (schulformabhängig)
7. Floskelgruppen befüllen (11 Einträge)
8. Floskeln befüllen (47 Einträge)
9. Haltestellen befüllen (10 Einträge)
10. Lernplattformen befüllen (aus Textdatei)
11. Vermerkarten befüllen (7 Einträge aus Textdatei)
12. Betriebe befüllen (konfigurierbare Anzahl synthetischer Einträge mit je 2 Ansprechpartnern)
13. Kindergarten befüllen (20 Einträge, nur bei Schulformen G, PS, S, V, WF)
14. Schulen befüllen (aus der Schuldatei)
15. Lehrkräfte befüllen (konfigurierbare Anzahl, standardmäßig 100)
16. Lehrkräfte Personaldaten patchen
17. Klassen erstellen und Klassenleitungen zuweisen (dynamisch basierend auf Schülerzahl und Schulform)
18. Schülerdaten generieren (schulform-/jahrgangsgerechte Altersverteilung)
19. Schüler-Stammdaten patchen
20. Schüler-Schulbesuch patchen (Jahrgänge 05-10, EF, Q1, Q2)
21. Schüler-Sprachbelegungen anlegen (E/S für Jahrgänge 05-10, EF, Q1, Q2)
22. Schüler-Telefonnummern anlegen (2 Einträge pro Schüler)
23. Schüler-Misc-Daten anlegen (3 Vermerke + Einwilligungen + Lernplattformen)
24. Schüler-Erzieherdaten anlegen (2 Personen pro Schüler)
25. Schüler-Betrieb zuordnen (1 zufälliger Betrieb pro Schüler)

Einzeln ausführbar:

```bash
python mockfactory.py --patch-schueler-schulbesuch
```

API-Endpunkte dafür:
- `GET /db/{schema}/schule/schulen` (Katalog der Schulen, Filter auf Grundschulen)
- `GET /db/{schema}/schueler/allgemein/uebergangsempfehlung` (Katalog für Übergangsempfehlung, ID-Mapping)
- `GET /db/{schema}/schueler/{id}/schulbesuch`
- `PATCH /db/{schema}/schueler/{id}/schulbesuch`

Zieljahrgänge: `05`, `06`, `07`, `08`, `09`, `10`, `EF`, `Q1`, `Q2`

Einzeln ausführbar:

```bash
python mockfactory.py --patch-schueler-language
```

API-Endpunkt dafür:
- `POST /db/{schema}/schueler/{id}/sprachen/belegungen` (2 Einträge pro Schüler in Zieljahrgängen)

Hinweis zur Stabilität:
- Die Sprachbelegungs-Erzeugung läuft standardmäßig seriell (1 Worker) und ohne Retry beim `POST /schueler/{id}/sprachen/belegungen`, um Duplicate-Key-Races auf einigen Serverständen zu vermeiden.
- Optional kann die Parallelität explizit über `database.language_workers` oder `SVWS_LANGUAGE_WORKERS` erhöht werden.

Einzeln ausführbar:

```bash
python mockfactory.py --patch-schueler-telefon
```

API-Endpunkt dafür: `POST /db/{schema}/schueler/{id}/telefon` (zweimal pro Schüler, je Telefonnummer ein Request).

Hinweis zur Stabilität:
- Die Telefon-Erzeugung läuft standardmäßig seriell (1 Worker) und ohne Retry beim `POST /schueler/{id}/telefon`, um Duplicate-Key-Races auf einigen Serverständen zu vermeiden.
- Optional kann die Parallelität explizit über `database.telefon_workers` oder `SVWS_TELEFON_WORKERS` erhöht werden.

Einzeln ausführbar:

```bash
python mockfactory.py --patch-schueler-misc
```

API-Endpunkte dafür:
- `POST /db/{schema}/schueler/vermerke` (3 Einträge pro Schüler)
- `PATCH /db/{schema}/schueler/{id}/einwilligungen/{idEinwilligungsart}`
- `PATCH /db/{schema}/schueler/{id}/lernplattformen/{idLernplattform}`

Hinweis zur Stabilität:
- Die Vermerk-Erzeugung läuft standardmäßig seriell (1 Worker) und ohne Retry beim `POST /schueler/vermerke`, um Duplicate-Key-Races auf einigen Serverständen zu vermeiden.
- Optional kann die Parallelität explizit über `database.misc_workers` oder `SVWS_MISC_WORKERS` erhöht werden.

Einzeln ausführbar:

```bash
python mockfactory.py --patch-schueler-parents
```

API-Endpunkte dafür:
- `POST /db/{schema}/schueler/erzieher/new/{idSchueler}/1` (1. Person anlegen)
- `PATCH /db/{schema}/erzieher/{idErzieher}/stammdaten/2` (2. Person ergänzen)

Hinweis zur Stabilität:
- Die Erzieher-Erzeugung läuft standardmäßig seriell (1 Worker) und ohne Retry beim `POST /schueler/erzieher/new/...`, um Duplicate-Key-Races auf einigen Serverständen zu vermeiden.
- Optional kann die Parallelität explizit über `database.parents_workers` oder `SVWS_PARENTS_WORKERS` erhöht werden.

Einzeln ausführbar:

```bash
python mockfactory.py --patch-schueler-company
```

API-Endpunkte dafür:
- `GET /db/{schema}/schule/betriebe` (primär, Liste verfügbarer Betriebe)
- `GET /db/{schema}/betriebe` (Fallback für ältere Serverstände)
- `GET /db/{schema}/beschaeftigungsarten` – ist der Katalog leer, wird ein Standard-Satz
  (Ausbildung, Praktikum, Ferienbeschäftigung, Nebentätigkeit, FSJ) über
  `POST /db/{schema}/beschaeftigungsarten/create` angelegt; `idBeschaeftigungsart` ist optional
- `POST /db/{schema}/schueler/schueler-betriebe/create` (primär laut OpenAPI)
- `POST /db/{schema}/betriebe/schuelerbetrieb/new/schueler/{idSchueler}/betrieb/{idBetrieb}` (historisch)
- `POST /db/{schema}/schule/betriebe/schuelerbetrieb/new/schueler/{idSchueler}/betrieb/{idBetrieb}` (historischer Fallback-Kandidat)

Hinweis zu unterschiedlichen Serverständen:
- Der Zuordnungs-Schritt führt einen Endpunkt-Preflight aus und überspringt den Schritt sauber, wenn kein passender POST-Endpunkt gefunden wird.
- Optional kann der Endpunkt in `config.json` erzwungen werden:
  - `database.company_assignment_endpoint`: ein einzelnes Template, z. B. `/schule/betriebe/schuelerbetrieb/new/schueler/{schueler_id}/betrieb/{betrieb_id}`
  - `database.company_assignment_endpoints`: Liste von Templates in Prioritätsreihenfolge
- Für den Create-Endpunkt `/schueler/schueler-betriebe/create` läuft die Zuordnung standardmäßig seriell (1 Worker) und ohne Retry, um Duplicate-Key-Races auf einigen Serverständen zu vermeiden.
- Optional kann die Parallelität explizit gesetzt werden über `database.company_workers` oder die Umgebungsvariable `SVWS_COMPANY_WORKERS`.

### Schulstammdaten patchen

Aktualisiert die Schulstammdaten mit Testwerten nach der Datenbankinitialisierung:

```bash
python init_schooldata.py
```

**API-Endpunkt**: `PATCH /db/{schema}/schule/stammdaten`  
**Authentifizierung**: Basic Auth mit `username` und `password`  
**Test-Werte**:
- Bezeichnung 1: "Testschule aus gernerierten Daten"
- Bezeichnung 2: "MockFactory Schule"
- Bezeichnung 3: "Generierte Daten"
- Straße: "Hauptstraße 76"
- PLZ/Ort: "42287 Wuppertal"
- Telefon: "012345-6876876"
- Fax: "012345-6876877"
- E-Mail: "mockschule@schule.example.com"
- Web: "https://meineschule.de"

Dieses Modul wird automatisch während des `--full-setup` Workflows nach der Datenbankinitialisierung aufgerufen, kann aber auch standalone ausgeführt werden.

### Kindergarten befüllen (synthetisch)

Erzeugt konfigurierbare Anzahl Betriebe mit Zufallsdaten (Namen aus Nachnamen kombiniert, Straßen aus katalogdaten/Strassen.csv, zufällige Kontaktdaten) **inklusive je zwei Ansprechpartnern** (Herr aus vornamen_m.json, Frau aus vornamen_w.json, zufällige Telefonnummern, E-Mail: rufname.nachname@betrieb.example.com). Die Anzahl wird aus `config.json` (`anzahlbetriebe`) gelesen (Standardwert: 150):

```bash
python mockfactory.py --populate-betriebe
```

### Kindergarten befüllen (synthetisch)

Erzeugt 20 Kindergarten-Einträge mit Zufallsdaten. **Nur für Schulformen G, PS, S, V oder WF** - bei anderen Schulformen wird die Befüllung übersprungen.

```bash
python mockfactory.py --populate-kindergarten
```

### Lehrkräfte befüllen (synthetisch)

Erzeugt realistische Lehrkräfte-Datensätze mit zufällig generierten Daten. Die Anzahl wird aus `config.json` (`anzahllehrer`) gelesen (Standardwert: 100):

```bash
# Schritt 2: Lehrkräfte erstellen (mit Cache-Datei)
python mockfactory.py --populate-lehrer

# Kürzel für die Statistik (läuft bei --populate-lehrer mit; einzeln für vorhandene Datenbanken):
# vier Großbuchstaben oder Ziffern aus dem Lehrerkürzel, eindeutig (MUEL, MUE1, ...)
python mockfactory.py --patch-lehrer-statistikkuerzel

# Schritt 3: Personaldaten hinzufügen (optional, verwendet Cache)
python mockfactory.py --patch-lehrer-personaldaten

# Schritt 4: Lehrämter, Lehrbefähigungen und Unterrichtsfächer (verwendet Cache)
python mockfactory.py --populate-lehrer-qualifikation

# Schritt 5: Personalabschnittsdaten (verwendet Cache)
python mockfactory.py --populate-lehrer-abschnittsdaten

# Schritt 6: Schulleitung, Funktionen und Amtsbezeichnungen (verwendet Cache)
python mockfactory.py --populate-lehrer-funktionen
```

Oder kombiniert im `--full-setup` (Schritte 15 & 16).

Die Qualifikationen richten sich nach der Schule:
- Lehramt passend zur Schulform; an Förderschulen Sonderpädagogik (an der SG daneben überwiegend Lehramt Gymnasium/Gesamtschule), an Schulen mit Gemeinsamem Lernen (ab 8 Lehrkräften) einzelne Sonderpädagogen, jeweils mit zwei Fachrichtungen
- je zwei Fächer der Stundentafel, verteilt nach deren Stundenanteil; jedes Fach ist mindestens einmal vertreten
- reicht `anzahllehrer` dafür nicht, bekommen einzelne Lehrkräfte mehr Fächer (mit Warnung)
- Lehrkräfte, die schon ein Lehramt haben, bleiben unverändert

Die Personalabschnittsdaten entstehen für den aktuellen Abschnitt, mit `zeitraum` für jeden Abschnitt der Historie:
- Rechtsverhältnis (Beamte auf Probe oder Lebenszeit, Angestellte), Voll- oder Teilzeit, Pflichtstundensoll nach Schulform, Einsatzstatus und Stammschule (die eigene Schule, bei abgeordneten Lehrkräften eine andere); die eigene Schule wird dafür in den Katalog "Schulen" aufgenommen
- Anrechnungsstunden für besondere Aufgaben, vereinzelt Mehrarbeit, Ermäßigungen wegen Alters, Schwerbehinderung oder Wiedereingliederung
- mit `zeitraum` kommt etwa ein Fünftel der Lehrkräfte erst später an die Schule; vorher haben sie weder Abschnittsdaten noch Klassenleitung oder Unterricht
- vorhandene, ausgefüllte Abschnittsdaten bleiben unverändert

Leitung und Funktionen:
- Schulleitung und Stellvertretung mit Leitungspauschale; sie übernehmen keine Klassenleitung
- Amtsbezeichnungen nach Schulform, Lehramt und Rechtsverhältnis (z.B. Rektorin, OStD, SoL)
- schulinterne Funktionen je Abschnitt: Lehrerrat, Fachkonferenzvorsitze, Sicherheit, Gleichstellung; Digitalisierung, Ausbildung und SV passend zu den Anrechnungsstunden
- ist schon eine Schulleitung eingetragen, ändert sich nichts

**API-Endpunkte**:
- CREATE: `POST /db/{schema}/lehrer/create`
- PATCH: `PATCH /db/{schema}/lehrer/{id}/personaldaten`

**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quellen**: katalogdaten/nachnamen.json, vornamen_m.json, vornamen_w.json, Strassen.csv, /orte API

Das Programm generiert für jede Lehrkraft:

**Persönliche Daten**:
- Kürzel: 4 Buchstaben des Nachnamens (uppercase), bei Duplikaten: 3 Buchstaben + Ziffer
- Vorname: Zufällig aus vornamen_m.json (Männer) oder vornamen_w.json (Frauen)
- Nachname: Zufällig aus nachnamen.json
- Geschlecht: Balanciert 50% männlich (3) / 50% weiblich (4)
- Titel: 10% erhalten Dr.

**Amtsbezeichnung** (gewichtet):
- 60% StR (Studienrat/Studienrätin)
- 20% Lehrer
- 10% OStR (Oberstudienrat)
- 10% LiA (Lehramt in Ausbildung)

**Geburtsdatum**: Zufällig generiert (Alter: 30-60 Jahre)

**Staatsangehörigkeit**:
- 90% DEU (Deutschland)
- 5% TUR (Türkei)
- 5% ITA (Italien)

**Adresse**:
- Straße: Zufällig aus katalogdaten/Strassen.csv
- Hausnummer: Zufällig (1-199, ggf. mit Zusatz a, b, c)
- Wohnort: Zufällig aus Wuppertal (via `/orte` API)

**Kontaktdaten**:
- Telefon: Format `012345-XXXXXX` (6-stellige Zufallszahl)
- Telefon mobil: Format `012345-XXXXXX` (6-stellige Zufallszahl)
- Email privat: `vorname.nachname@privat.l.example.com`
- Email dienstlich: `vorname.nachname@dienstlich.l.example.com`

**Sichtbarkeit**:
- Alle Lehrkräfte sind sichtbar (`istSichtbar: true`)
- Alle Lehrkräfte sind relevant für Statistik (`istRelevantFuerStatistik: true`)

**Personaldaten** (via PATCH nach Erstellung):
- **identNrTeil1**: TTMMJJG (Tag + Monat + Jahr + Geschlecht)
- **identNrTeil2SerNr**: 3-stellige Zahl + 'X' (eindeutig pro Lehrkraft)
- **personalaktennummer**: PA + 8-stellige Zufallszahl
- **lbvPersonalnummer**: LB + 8-stellige Zufallszahl
- **lbvVerguetungsschluessel**: 'A' (fest)
- **zugangsdatum**: Bezugsdatum - 2 Jahre, spätestens der Beginn der Historie (siehe `zeitraum`)
- **zugangsgrund**: 'NEU' (fest)

**Workflow**: `populate_lehrer.py` speichert bei der Erstellung Lehrkräfte-Daten in `.lehrer_cache.json`. `patch_lehrer_personaldaten.py` liest diese Cache-Datei und ergänzt die Personaldaten via PATCH. Die Cache-Datei wird ignoriert (`.gitignore`).

### Klassen erstellen (dynamisch)

Erstellt Klassen basierend auf der Schülerzahl und Schulform der Schule, mit automatischer Zuweisung von zwei Klassenleitungen pro Klasse:

```bash
python mockfactory.py --populate-classes
```

**API-Endpunkte**:
- CREATE: `POST /db/{schema}/klassen/create`
- PATCH: `PATCH /db/{schema}/klassen/{id}` (für Klassenleitungen)
- GET: `GET /db/{schema}/schule/stammdaten` (für Schulform)
- GET: `GET /db/{schema}/jahrgaenge` (für Jahrgangs-IDs)
- GET: `GET /db/{schema}/lehrer` (für Lehrerliste)

**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quellen**: katalogdaten/klassenstruktur.json, config.json (anzahlschueler)

Das Programm generiert Klassen dynamisch:

**Berechnung**:
- Klassengröße: ~25 Schüler pro Klasse
- Anzahl Klassen = anzahlschueler / 25
- Verteilung auf Jahrgänge: gleichmäßig basierend auf Schulform

**Schulformspezifische Jahrgänge** (aus klassenstruktur.json):
- **Grundschule** (G): 01-04
- **Gymnasium, Gesamtschule, Förderschule im Bereich Gymnasium** (GY, GE, SG): 05-10, EF, Q1, Q2
  - Jahrgänge 05-10: Mehrere Parallelklassen (05a, 05b, 06a, ...)
  - **EF, Q1, Q2**: Jeweils **eine Klasse** ohne Suffix (EF, Q1, Q2) mit allen Schülern des Jahrgangs
- **Haupt-, Real-, Sekundarschulen** (H, SK, R, SR, S, WF): 05-10
- **PRIMUS, Klinikschule, Volksschule, Freie Waldorfschule** (PS, KS, V, FW): 01-10; an der Waldorfschule fehlen 11-13 noch
- **Hibernia** (HI): 01-12, ohne die Semester des Kollegs; Gliederung H01 (Berufsgrundbildung) in 07-10, H02 (Berufsausbildung) in 11-12
- **Berufskolleg** (BK, SB): Klassen nach Bildungsgängen, siehe [Berufskolleg](#berufskolleg-bk-und-sb)
- **Weiterbildungskolleg** (WB): Klassen nach Bildungsgängen im Semesterbetrieb, siehe [Weiterbildungskolleg](#weiterbildungskolleg-wb)

**Klassennamen**:
- Format: `{Prefix}{Jahrgang}{Suffix}` (z.B. "05a", "Fachklasse 01a")
- Suffix: a-z, dann aa-az, ba-bz, ... (unterstützt bis zu 676 Parallelklassen)
- Oberstufe (EF/Q1/Q2): Kein Suffix, nur Jahrgangsbezeichnung

**Klassenleitungen**:
- 2 Lehrer pro Klasse (automatisch zugewiesen)
- Verteilt werden je Abschnitt die Lehrkräfte mit den wenigsten Klassen; bei Lehrermangel mehr als 2 pro Lehrkraft (mit Warnung)
- Mit `zeitraum` wandert die Leitung mit der Klasse in den nächsten Abschnitt

**Historie** (mit `zeitraum`):
- Jeder Abschnitt vom Beginn der Historie bis zum Ziel bekommt dieselben Klassen
- Zwischen den Halbjahren ist die Vorgängerklasse die Klasse mit gleichem Kürzel, zum Schuljahreswechsel die Klasse darunter (05a → 06a); die Folgeklasse wird entsprechend gesetzt
- Gehen mehrere Klassen in eine Oberstufenklasse über (10a, 10b → EF), hat diese keine Vorgängerklasse und bekommt neue Klassenleitungen

**Spezielle API-Anforderungen**:
- Organisationsform (Halbtag) und Klassenart (Regelklasse) werden bei Klassen und Lernabschnitten gesetzt, mit der im jeweiligen Schuljahr gültigen Katalog-ID (`klassendaten.py`)
- Schulformen H/SK/R/SR/S: `idSchulgliederung` wird weggelassen (API-Validierung)
- Klinikschule (KS): Gliederung `AB` (allgemeinbildend), wenn die Schuldatei keine nennt
- Schulformen BK/SB: `idSchulgliederung`, `idFachklasse` und `idBerufsbildendOrganisationsform` (`berufskolleg.py`)

**Cache**: `.klassen_cache.json` enthält die Klassen des aktuellen Abschnitts, `.klassen_historie_cache.json` die Klassen aller Abschnitte (für die Klassenleitungen). Beide Dateien werden ignoriert (`.gitignore`).

#### Berufskolleg (BK und SB)

Für Berufskolleg und Förderschule im Bereich Berufskolleg legt `--populate-classes` über `berufskolleg.py` zuerst das Angebot der Schule an, dann die Klassen:

- **Gliederungen:** Die Bildungsgänge, die eine Schule anbieten darf, sollten aus der Schuldatei kommen. Deren Export enthält für Berufskollegs aber keine Gliederungen; der Server legt deshalb bei der Initialisierung nur A01 an. Stehen in der Schuldatei BK-Gliederungen, gelten nur diese. Sonst gilt das Standardangebot (`ANGEBOT` in `berufskolleg.py`). Fehlende Gliederungen werden angelegt (`schule/schulgliederungen/create`).
- **Fachklassen:** je Bildungsgang eine Fachklasse aus dem Fachklassen-Katalog des Servers, mit dem DQR-Niveau aus `schild3/dqr_niveaus` (`fachklassen/create`).
- **Angebot nach Schülerzahl:** Runde 1 wird immer angeboten, weitere Runden kommen dazu, solange rechnerisch etwa 22 Schüler je Klasse bleiben.

  | Schulform | Runde 1 | weitere Runden |
  |---|---|---|
  | BK | A01 Büromanagement und Industriemechanik (Teilzeit, 3 Jahre), A12 Ausbildungsvorbereitung, B06 Berufsfachschule, C03 Höhere Handelsschule (2 Jahre), D02 berufliches Gymnasium Betriebswirtschaft (3 Jahre), E01 Fachschule Maschinenbautechnik (2 Jahre) | A01 Fachinformatik, B07, C06 Fachoberschule, D02 Mathematik/Informatik; dann A01 Elektronik, A12 Metalltechnik, D01 Kaufmännische Assistenz/AHR, E01 Handelsmanagement |
  | SB | A12 Ausbildungsvorbereitung, A16 Hauswirtschaft (3 Jahre), B06 Berufsfachschule | A16 Verkauf (2 Jahre), A12 Metalltechnik |

- **Klassen:** Das Kürzel besteht aus Bildungsgang und Einschulungsjahr, z. B. `BM24A`. Eine Klasse behält ihr Kürzel und rückt jedes Schuljahr einen Jahrgang (01, 02, 03) weiter, bis der Bildungsgang endet. Vorgänger- und Folgeklassen sind verknüpft. Die Organisationsform ist Vollzeit bzw. bei dualer Ausbildung Teilzeit-Berufsschule.
- **Schüler** (`--populate-schueler`): Die Bildungsgänge der Klassen stehen in `.klassen_historie_cache.json`. Teilzeitklassen der dualen Ausbildung bekommen mehr Schüler, Fachschulklassen weniger. Aufnahme und Beginn des Bildungsgangs sind der 1. August des Einschulungsjahrs der Klasse, die Dauer des Bildungsgangs steht in Halbjahren. Das Alter zu Beginn hängt von der Gliederung ab, z. B. 16–17 Jahre im beruflichen Gymnasium, 16–21 in der dualen Ausbildung, 21–28 an der Fachschule.
- **Lernabschnitte:** Gliederung, Fachklasse und Organisationsform kommen aus der Klasse, im aktuellen Abschnitt (`--populate-schueler`) wie in den früheren (`--populate-schueler-leistungsdaten`). - **Leistungsdaten** (`--populate-schueler-leistungsdaten`): Die Stundentafel gilt je Bildungsgang, Jahrgang und Halbjahr (`stundentafel()` in `berufskolleg.py`). Die Fächer heißen wie an Berufskollegs üblich (z. B. `DK` Deutsch/Kommunikation, `BP` Büroprozesse) und tragen das Statistikkürzel (D, FB, BW …); fehlende Fächer werden angelegt.
  - Anlagen A, B, C und E: eigene Stundentafeln nach den Rahmenstundentafeln der APO-BK (`STUNDENTAFELN`, Jahresstunden / 40), z. B. 12 Wochenstunden in der dualen Ausbildung, 33–35 in Vollzeit, 30 an der Fachschule. Kursart `PUK` (Klassenverband), Stützunterricht `SWFB`.
  - Anlage D: Stundentafel des Bildungsgangs aus den Daten des Servers (`katalogdaten/BeruflichesGymnasiumPruefungsordnungAnlage.json`) mit den Stunden je Halbjahr, Kursart `LK1`/`LK2` und Abiturfach 1/2 für die Leistungskurse, sonst `GKS` (Deutsch, Mathematik, Fremdsprachen) bzw. `GKM`. Bei Wahlfächern (z. B. Biologie, Chemie oder Physik) gilt das erste. Abiturfächer 3 und 4 kommen mit dem Abitur.


3. Verwendet deutsche Kindergartennamen (z.B. "Kita Sonnenschein", "Kindergarten Regenbogen")
4. Generiert Zufallsadressen (Straßen aus Strassen.csv, Wuppertaler PLZ)
5. Erstellt realistische Telefonnummern (0202-######) und E-Mail-Adressen (kita1@kita.example.com)
6. Verhindert Duplikate durch erweiterten Namenspool (50 Namen × 3 Präfixe × 8 Suffixe = 1.200 Kombinationen)
7. Automatisches Retry bei Duplikaten (bis zu 3 Versuche mit neuen Namen)

#### Weiterbildungskolleg (WB)

`--populate-classes` legt die Klassen über `weiterbildungskolleg.py` an. Jeder Schuljahresabschnitt ist ein Semester, aufgenommen wird zu jedem Semester.

| Bildungsgang | Gliederung | Jahrgänge (je Semester) |
|---|---|---|
| Abendrealschule (`AR`) | R02 | 91, 92, R1 bis R4 |
| Abendgymnasium (`AG`) | G02 | V1, V2, S1 bis S6 |
| Kolleg (`KL`) | K02 | V1, V2, S1 bis S6 |

- **Klassen:** Das Kürzel besteht aus Bildungsgang und Aufnahme (`AG25A` = 1. Halbjahr 2025/26, `B` = 2. Halbjahr). Die Klasse rückt mit jedem Abschnitt ein Semester weiter.
- **Studierende:** Aufnahme zum 1. August oder 1. Februar, Alter zu Beginn 18 bis 30 Jahre, Vollbeleger.
- **Leistungsdaten:** Stundentafeln nach den Rahmenwerten der APO-WBK. In der Qualifikationsphase hat jede Klasse dieselben Leistungskurse (AG: Deutsch und Biologie, KL: Deutsch und Englisch). Kurse und Laufbahnplanung gibt es nicht.

### Schülerdaten generieren (synthetisch)

Erzeugt Schülerdatensätze mit schulform-/jahrgangsgerechter Altersverteilung und
verteilt sie auf die vorhandenen Klassen (Geschlechtermix ~49 % m / 49 % w / 2 % divers,
gewichtete Religionszuordnung). Die Anzahl wird standardmäßig aus `config.json`
(`anzahlschueler`) gelesen:

```bash
python mockfactory.py --populate-schueler
```

**API-Endpunkte**:
- CREATE: `POST /db/{schema}/schueler/create`
- GET: `GET /db/{schema}/schule/stammdaten` (Schulform, `idSchuljahresabschnitt`)
- GET: `GET /db/{schema}/jahrgaenge`
- GET: `GET /db/{schema}/schule/religionen`
- GET (Klassen): `GET /db/{schema}/klassen/abschnitt/{id}` mit Fallback auf
  `GET /db/{schema}/schueler/abschnitt/{id}/auswahlliste`, falls die `/klassen`-Endpunkte
  nicht verfügbar sind (HTTP 500); anschließend `.klassen_cache.json` als letzter Fallback

**Authentifizierung**: Basic Auth mit `username` und `password`  
**Cache**: Speichert erzeugte Schüler in `.schueler_cache.json` (für die nachgelagerten
`--patch-schueler-*`-Schritte). Die Cache-Datei wird ignoriert (`.gitignore`).

#### Optionale Parameter (nur mit `--populate-schueler`)

| Parameter | Beschreibung |
|-----------|--------------|
| `--count N` | Anzahl zu erzeugender Schüler; überschreibt `anzahlschueler` aus `config.json` |
| `--jahrgang K` | Nur Klassen dieses Jahrgangs bestücken, z. B. `10`, `09`, `EF` (Vergleich ohne führende Null / Groß-/Kleinschreibung). Bei aktivem Filter entfällt die zusätzliche 10-%-Neuaufnahme-Logik |
| `--status S` | Status der erzeugten Schüler, z. B. `2` (aktiv). Standard: `0` (Neuaufnahme). Wird als `statusOverride` im Cache abgelegt, sodass nachgelagerte Patch-Schritte den Status beibehalten |
| `--append` | `.schueler_cache.json` nicht löschen, neue Schüler an den bestehenden Cache anhängen |

**Beispiel** – 100 aktive Schüler gezielt in Jahrgang 10 nachgenerieren:

```bash
python mockfactory.py --populate-schueler --jahrgang 10 --status 2 --count 100
```

Die Parameter funktionieren auch beim direkten Aufruf von `python populate_schueler.py`
(z. B. `python populate_schueler.py --jahrgang EF --status 2 --count 30 --append`).
Beim `--full-setup` werden sie nicht verwendet (dort gilt `anzahlschueler` aus `config.json`).

### Laufbahnen und Noten

```bash
python mockfactory.py --populate-schueler-leistungsdaten
```

Legt für jeden Schüler Leistungsdaten nach `katalogdaten/Stundentafeln.json` an. Vorhandene Leistungsdaten bleiben unverändert, ein zweiter Lauf legt nichts doppelt an.

Die Grundschule folgt der Stundentafel der AO-GS (Fassung ab 1.8.2025): 21, 22, 26 und 26 Wochenstunden in den Klassen 1 bis 4 einschließlich Religion. Englisch beginnt in Klasse 3, Mathematik hat durchgehend 5 Stunden.

Schulformen ohne eigene Stundentafel setzen sie zusammen (`STUNDENTAFEL_AUS`): die Förderschule im Bereich Gymnasium (SG) folgt dem Gymnasium, die Klinikschule (KS) in 1 bis 4 der Grundschule und in 5 bis 10 der Hauptschule, Hibernia (HI) in 1 bis 4 der Grundschule und in 5 bis 10 der Gesamtschule (11 und 12 wie 10).

Waldorfschulen (FW, WF) melden nur den Fremdsprachenunterricht: Die Leistungsdaten enthalten nur Englisch und Französisch (FW ab Klasse 1, WF ab 5), es entstehen keine Kurse, und damit enthalten auch Stundenplan und Unterrichtsverteilung nur diese Stunden.

Fächer mit gleichem ASD-Kürzel (`statistik` in der Stundentafel, z.B. Lesen, Sprachgebrauch und Rechtschreibung zu `D`) unterrichtet in einer Klasse dieselbe Lehrkraft. Ein Fach unterrichtet, wer es als Unterrichtsfach hat (`--populate-lehrer-qualifikation`); die Klassenleitung bekommt bis zu zwei ihrer Fächer. Ohne Qualifikationen werden die Lehrkräfte zufällig zugeordnet.

Mit `zeitraum` bekommt jeder Schüler zusätzlich die früheren Lernabschnitte an der Schule:
- zurück bis zum Schuljahr der Aufnahme, höchstens bis zum Beginn der Historie
- Jahrgang und Klasse folgen der Klassenkette (07a ← 06a ← 05a); vor der EF wird je Schüler eine der 10er-Klassen gewählt
- die Fachlehrkräfte bleiben innerhalb eines Schuljahres gleich
- Wiederholer haben das Schuljahr zweimal, mit `istWiederholung` im zweiten und schwachen Noten im ersten Durchgang
- Neuaufnahmen (Status 0) haben keine früheren Lernabschnitte
- EF, Q1 und Q2 erhalten Lernabschnitte, aber keine Noten (keine Stundentafel)

Voraussetzung ist die mit `--populate-classes` erzeugte `.klassen_historie_cache.json`.

### Gymnasiale Oberstufe (Grundlagen)

```bash
python mockfactory.py --populate-oberstufe
```

Im `--full-setup` enthalten, nur für GY, GE und SG:

- Abiturjahrgänge für EF, Q1 und Q2
- Fach `S0` (Spanisch, neu einsetzend)
- Sprachfolge: Englisch ab 5, zweite Fremdsprache (Französisch, Latein oder Spanisch) ab 7, bei G8 ab 6; an Gesamtschulen nur für etwa 40 %, die übrigen beginnen in der EF mit Spanisch
- die Noten der Sek I passen zur gewählten Sprache
- die Lehrkräfte bekommen auch die Fächer der Oberstufe, etwa Philosophie, Sozialwissenschaften oder Informatik

Blockung und Kurse stehen unter „Kursblockung der Oberstufe“.

### Fachwahlen der Oberstufe

```bash
python mockfactory.py --populate-fachwahlen
```

Im `--full-setup` enthalten, nur für GY, GE und SG. Das Weiterbildungskolleg fehlt, weil es dort noch keine Laufbahnplanung gibt.

- Jeder Schüler in EF, Q1 und Q2 bekommt eine Laufbahn von EF.1 bis Q2.2 mit zwei Leistungskursen und vier Abiturfächern.
- Zweite Fremdsprache und Religion passen zu den Schülerdaten; ohne evangelische oder katholische Konfession wird Philosophie belegt.
- Am Ende wird ausgegeben, wie viele Laufbahnen die Belegprüfung des Servers ohne Fehler bestehen.
- Schüler, die schon Fachwahlen haben, bleiben unverändert.

Für vergangene Halbjahre nimmt der Server nur Fachwahlen an, wenn es dort einen Lernabschnitt gibt. Für die Q2 muss `zeitraum.jahreZurueck` deshalb mindestens 2 sein, bei Wiederholern 3. Sonst bleiben die ältesten Halbjahre leer und das Skript weist darauf hin.

### Kursblockung der Oberstufe

```bash
python mockfactory.py --populate-blockung
```

Im `--full-setup` enthalten, nur für GY, GE und SG. Voraussetzung sind die Fachwahlen.

- Für jeden Abiturjahrgang werden alle Halbjahre von EF.1 bis zum laufenden Halbjahr geblockt.
- In EF.1, Q1.1 und Q2.1 legt das Skript eine Blockung an und lässt sie vom Server rechnen (Endpunkt `rechne`). Das zweite Halbjahr wird hochgeschrieben, damit Kurse und Lehrkräfte im Schuljahr gleich bleiben.
- Es gelten die Schienen, die der Server vorgibt (EF 13, Q 11). Für jede Fachwahl gibt es einen Kurs, auch bei weniger als 10 Wahlen.
- Die Kurse bekommen Lehrkräfte mit passendem Unterrichtsfach (Sek II), die im Abschnitt an der Schule sind. Bevorzugt werden Lehrkräfte mit wenigen Stunden, und keine Lehrkraft bekommt zwei Kurse in derselben Schiene.
- Von den gerechneten Ergebnissen bleiben die 6 besten erhalten; das beste wird aktiviert. Dabei legt der Server Kurse und Leistungsdaten an.
- Einige Wahlen ohne Kurs oder Kollisionen sind möglich; sie lassen sich im Client nachbessern.
- Die Rechenzeit je Blockung ist 30 Sekunden, einstellbar mit `"oberstufe": {"blockungRechenzeit": 60}` in der `config.json`. Der Server braucht etwa doppelt so lange.
- Halbjahre, für die es schon eine Blockung gibt, bleiben unverändert.

### Noten der Oberstufe

```bash
python mockfactory.py --populate-noten-oberstufe
```

Im `--full-setup` enthalten, nur für GY, GE und SG. Voraussetzung ist die Kursblockung.

- Alle Leistungsdaten in EF, Q1 und Q2 bekommen eine Note (mit Tendenz) und Fehlstunden, auch die des laufenden Halbjahrs, wie in der Sek I.
- Die Noten eines Schülers hängen zusammen: eigenes Leistungsniveau, Stärken und Schwächen je Fach, etwas Streuung je Halbjahr. Das Jahr vor einer Wiederholung ist deutlich schwächer.
- Wer nicht wiederholt, hat höchstens ein Defizit (unter 5 Punkten) in der EF.2 und höchstens 5 in der Qualifikationsphase, davon höchstens 2 im Leistungskurs.
- Vorhandene Noten bleiben unverändert.

### Kursunterricht der Jahrgänge 1 bis 10

```bash
python mockfactory.py --populate-kursunterricht
```

Im `--full-setup` enthalten. Für jedes Halbjahr der Historie entstehen je Jahrgang klassenübergreifende Kurse mit höchstens 30 Schülern:

- Religion nach Konfession: evangelisch oder katholisch; alle anderen haben ab Klasse 5 Praktische Philosophie, an Grundschulen keinen Unterricht. Die Leistungsdaten samt Note werden neu angelegt.
- Wahlpflicht: Jeder Schüler wählt ein Fach und behält es; die Leistungsdaten samt Note werden neu angelegt.

  | Schulform | Jahrgänge | Fächer | Kursart |
  |---|---|---|---|
  | GY, SG | 9 und 10 (G8: 8 und 9) | Informatik, Sozialwissenschaften, Kunst | `WPII` |
  | GE, SK | 7 bis 10 | Arbeitslehre (Technik, Hauswirtschaft, Wirtschaft); an der GE nur ohne zweite Fremdsprache | `WPI` |
  | R | 7 bis 10 | Technik, Informatik, Sozialwissenschaften | `WP1NT`, `WP1SW` |
  | H | 7 bis 10 | Arbeitslehre | `WPU` |

- Grund- und Erweiterungskurse: Die vorhandenen Leistungsdaten werden auf den Kurs umgehängt, die Noten bleiben. Wer im Fach über alle Jahre einen Schnitt von 3,0 oder besser hat, ist im Erweiterungskurs und bleibt dort.

  | Schulform | Fächer ab Jahrgang | Kursarten |
  |---|---|---|
  | GE, SK | Mathematik und Englisch ab 7, Deutsch ab 8, Chemie ab 9 | `E`, `G` |
  | H | Mathematik und Englisch ab 7 | `E_H`, `G_H` |

- Zweite Fremdsprache (GY, GE, SG): Die vorhandenen Leistungsdaten werden auf den Kurs umgehängt, die Noten bleiben.
- Die Lehrkraft hat das Fach als Unterrichtsfach; sie bleibt für beide Halbjahre eines Schuljahres gleich. `--populate-lehrer-qualifikation` vergibt dafür auch die Religionsfächer.

### Stundenplan

```bash
python mockfactory.py --populate-stundenplan
```

Im `--full-setup` enthalten. Der SVWS-Server rechnet selbst keine Stundenpläne. Deshalb erzeugt `stundenplan.py` einen einfachen, plausiblen Plan für das aktuelle Halbjahr, ohne A/B-Wochen. Gibt es dort schon einen Stundenplan, passiert nichts.

- Zeitraster: Montag bis Freitag ab 8:00 Uhr, 45 Minuten je Stunde und 5 Minuten zum Wechseln. Große Pausen nach der 2. und 4. Stunde, die Mittagspause nach der 6.; die Sek I hat bis zu 8 Stunden, die Oberstufe bis zu 11.
- Unterricht: Grundlage ist die Unterrichtsverteilung des Servers, also Klassenunterricht und Kurse. Kurse derselben Schiene liegen parallel, jede Stufe der Oberstufe hat ihre eigenen Schienenzeiten. Parallele Grund- und Erweiterungskurse sowie Religion und Wahlpflicht eines Jahrgangs liegen ebenfalls parallel.
- Verteilung: Mehrere Durchläufe mit verschiedenen Startwerten. Jeder Durchlauf verteilt zuerst gierig und verschiebt danach einzelne Stunden, solange der Plan besser wird; der beste Durchlauf wird übernommen. Lehrkräfte, Klassen und Schüler sind nie doppelt belegt. In der Sek I zählen wenige Freistunden und gleichmäßige Tage, Fächer wie Sport, Kunst und Naturwissenschaften bekommen Doppelstunden.
- Räume: ein Klassenraum je Klasse der Sek I, Fachräume (Naturwissenschaften, Kunst, Musik, Informatik, Technik, Hauswirtschaft), drei Sporthallenteile und so viele Kursräume, wie die Oberstufe braucht.
- Pausen: Pausenzeiten, Aufsichtsbereiche (Schulhof, Pausenhalle, Flure, bei Nachmittagsunterricht die Mensa) und Aufsichten. Sie gehen an Lehrkräfte, die direkt vor oder nach der Pause unterrichten, möglichst gleich verteilt.
- Der Plan wird aktiviert. Stunden, die nicht passen, nennt die Ausgabe.

### Unterrichtsverteilung

```bash
python mockfactory.py --populate-unterrichtsverteilung
```

Im `--full-setup` enthalten, nach dem Stundenplan. In der Schule entsteht die Unterrichtsverteilung (UV) zuerst: danach wird die Oberstufe geblockt, zuletzt der Stundenplan gebaut. Die MockFactory baut die UV umgekehrt aus den vorhandenen Daten des aktuellen Halbjahrs. Voraussetzung ist ein aktiver Stundenplan; gibt es für das Halbjahr schon einen Planungsabschnitt, passiert nichts.

- Grunddaten: UV-Fächer und UV-Lehrkräfte. Pflichtstundensoll und Anrechnungsstunden kommen per Server-Import aus den Personalabschnittsdaten. Räume und Zeitraster werden aus dem Stundenplan übernommen, vorhandene Grunddaten wiederverwendet.
- Stundentafeln je Jahrgang der Sek I: Wochenstunden je Fach aus dem Unterricht des Halbjahrs, gleich für beide Halbjahre. Den Server-Import aus Leistungsdaten nutzen wir nicht, weil er ein vollständiges Schuljahr braucht.
- Planungsabschnitt: Lehrkräfte, Schüler per Server-Import (legt UV-Klassen mit Schülergruppen an), Zeitraster, Klassenleitungen.
- Lerngruppen: Klassenunterricht je Klasse und Fach mit Lehrkraft. Kurse kommen per Kursimport wie im Client, jeweils mit Schülergruppe, Lehrkräften und Schienen. Die Oberstufe hat die Schienen ihrer Blockung, je Jahrgang eigene. Kurse der Sek I, die im Stundenplan gleichzeitig liegen (Religion, Wahlpflicht, E/G), bilden ein Band.
- Unterrichte: eine Einheit je Wochenstunde mit Lage, Raum und Lehrkraft aus dem Stundenplan. Stunden, die der Stundenplan nicht unterbringen konnte, bleiben ohne Lage.

### EP-Jahre (Schuleingangsphase)

```bash
python mockfactory.py --populate-ep-jahre
```

Im `--full-setup` enthalten, nach den Leistungsdaten.

Lernabschnitte an Schulen mit Primarbereich (G, PS, V, S, KS, FW, HI, WF):

| Jahrgang | Regelfall | Wiederholer |
|----------|-----------|-------------|
| 01 | E1 | E2 |
| 02 | E2 | E3 |
| 03, 04 | letzter Wert aus 02 | letzter Wert aus 02 |

- Der Wert zählt die Schuljahre in der Eingangsphase, höchstens E3.
- Liegt kein Abschnitt in 01 oder 02 an der Schule (Zuzug, kurze Historie), gilt E2, bei etwa 5 % E3.
- Ab Jahrgang 05 steht der Wert beim Schulbesuch. Er stammt aus der Grundschule und bleibt unverändert (E2, bei etwa 5 % E3).

### Prüfungsordnung

```bash
python mockfactory.py --populate-pruefungsordnung
```

Im `--full-setup` enthalten, nach den EP-Jahren. Setzt `pruefungsordnung` in den Klassen und `pruefungsOrdnung` in allen Lernabschnitten, jeweils das Kürzel (`PO_Krz`) aus dem Schild-Katalog `GET schild3/pruefungsordnungen`. Der Server prüft Schulform, Gliederung und Jahrgang und schreibt die Ordnung der Klasse in die Lernabschnitte ihrer Schüler.

- Auswahl: Schulform, Gliederung des Lernabschnitts (`***` ohne Eintrag) und Jahrgang müssen im Katalog zugelassen sein. Bei mehreren Treffern gilt die jüngste Fassung, die im Schuljahr schon in Kraft ist (z. B. `APO-SI20` ab 2020/21 an PS, GE und SK, sonst `APO-SI05`), bei gleicher Fassung das kürzeste Kürzel.
- Förderschüler (`hatAOSF`) bekommen die AOSF-Ordnung, alle anderen nie.
- Jahrgang 10 an H, V und S: Typ `10A`/`10B` je ganzer Klasse abwechselnd, bei ungerader Zahl mehr `10A`.
- FW, WF, HI und KS haben im Katalog keine Einträge und bleiben leer.
- Neue Schüler (`--populate-schueler`, Abgänger, Leistungsdaten früherer Abschnitte) bekommen die Prüfungsordnung schon beim Anlegen des Lernabschnitts (`klassendaten.lernabschnitt_felder`, Auswahl in `pruefungsordnung.py`). Der Typ 10A/10B folgt dort dem Klassenbuchstaben (a, c: 10A; b: 10B).
- Der Server lässt ein einmal gesetztes Feld nicht wieder leeren (HTTP 400).
- Die Lernabschnitte werden über `PATCH schueler/lernabschnittsdaten` in Blöcken zu 200 gesetzt, bei einem Fehler einzeln.

### Ankreuzkompetenzen

```bash
python mockfactory.py --populate-ankreuzkompetenzen
```

Im `--full-setup` enthalten. Die Texte stehen in `katalogdaten/ankreuzkompetenzen.json`.

- Stufen: „sicher“ bis „noch nicht“ (5) und ein Feld für Bemerkungen; bereits eingetragene Stufen bleiben.
- Primarstufe (Jahrgänge 01 bis 04): 9 Kompetenzen zum Arbeits- und Sozialverhalten und für jedes Fach der Grundschule je Jahrgang 3, einschließlich evangelischer und katholischer Religionslehre.
- Übrige Jahrgänge ohne gymnasiale Oberstufe: wenige Beispiele (Arbeits- und Sozialverhalten, Deutsch, Mathematik, Englisch).
- Vorhandene Kompetenzen bleiben unverändert. Bei den Schülern wird nichts angekreuzt, das bleibt dem Benutzer überlassen.

### Logos und Wiedervorlagen

```bash
python mockfactory.py --populate-logos
python mockfactory.py --populate-wiedervorlagen
```

Beides ist im `--full-setup` enthalten.

- Logos: für jede der fünf Logoarten (SchILD-Schullogo, quadratisches Schullogo, Schulträgerlogo, DIN-5008-Briefkopf, Zeugniskopf) ein eigenes Musterlogo als SVG aus den Stammdaten; vorhandene Logos bleiben
- Wiedervorlagen: Einträge zu Schülern und Lehrkräften für den Benutzer aus der `config.json`, teils erledigt, teils fällig; sind schon welche da, kommt nichts dazu

### Abgänger, Wiederholungen und Zuzüge

Nur mit `zeitraum` und `jahreZurueck` > 0.

```bash
python mockfactory.py --populate-abgaenger   # nach --populate-schueler, vor den Patch-Schritten
```

**Abgänger:** Je früherem Schuljahr verlässt ein Abschlussjahrgang die Schule, so groß wie ein heutiger Jahrgang im Schnitt. Sie haben den Status 8 (Abschluss), Entlassdatum, Entlassjahrgang und Abschlussart (Abitur nach Q2, Mittlerer bzw. Erweiterter Erster Schulabschluss nach Klasse 10, sonst keine). Sie kommen zusätzlich zu `anzahlschueler`, werden an `.schueler_cache.json` angehängt und von den Patch-Schritten mit versorgt (ohne Betriebszuordnung). Abgänge ohne Abschluss und Abgänge nach Klasse 10 an Schulen mit Oberstufe gibt es nicht.

**Wiederholungen und Zuzüge** legt `--populate-schueler` fest: etwa 3 % der Schüler haben ein Schuljahr wiederholt, etwa 5 % sind erst später an die Schule gekommen und haben entsprechend weniger Lernabschnitte. Als vorherige Schule ist bei Zuzügen weiterhin eine Grundschule eingetragen.

### Testschulen (590000-599999)

Die Testschulen aus der Schuldatei (z. B. 593001-593018) werden mit `--testschule` angelegt:

```bash
python mockfactory.py --setup --testschule 593008
python mockfactory.py --full-setup --testschule 593008
```

`--testschule` gilt zusammen mit `--setup`, `--init-db` oder `--full-setup` und ersetzt `schulnummer`
aus der `config.json`. Ziel ist das Schema aus der `config.json`; `--setup` und `--full-setup` legen es neu an.
Eine Testschul-Nummer in `schulnummer` wirkt genauso.

Der Server kann diese Schulen nicht direkt anlegen. Die MockFactory initialisiert deshalb mit einer
echten Schule gleicher Schulform und ersetzt danach Schulnummer, Name, Adresse und Kontaktdaten direkt
in der Datenbank. Dafür braucht sie:

- Zugriff auf die MariaDB (`mariadbroot`, `mariadbdbrootpassword`; optional `mariadbhost` und
  `mariadbport`, Standard: `server` und 3306)
- PyMySQL (`pip install -r requirements.txt`)
- die [Schuldatei](#schuldatei)

Alle Testschulen auf einmal:

```bash
python mockfactory.py --alle-testschulen
```

Führt für jede Testschule ein `--full-setup` im Schema `testschule_<Nummer>` aus. **Vorhandene Schemas mit diesen Namen werden gelöscht.** Am Ende steht je Schule, ob Schritte fehlgeschlagen sind. Der SVWS-Server hält Verbindungen zu jedem benutzten Schema offen; bei vielen Schemas kann `max_connections` der MariaDB knapp werden.

### Basis-Setup (Schema + Initialisierung)

Führt nur die ersten 3 Schritte aus:

```bash
python mockfactory.py --setup
```

### Server-Status prüfen

Prüft ob der SVWS-Server erreichbar ist:

```bash
python mockfactory.py --check-server
```

oder direkt:

```bash
python check_server.py
```

**API-Endpunkt**: `GET /status/alive`  
**Authentifizierung**: Basic Auth mit `dbusername` und `dbpassword`

### Datenbank-Schema auflisten

Zeigt alle vorhandenen Schemas:

```bash
python mockfactory.py --list-schemas
```

### Datenbank-Schema löschen

Löscht das in `config.json` konfigurierte Schema:

```bash
python mockfactory.py --delete-schema
```

**API-Endpunkt**: `POST /api/schema/root/destroy/{schema}`  
**Authentifizierung**: Basic Auth mit `mariadbroot` und `mariadbdbrootpassword`

### Datenbank-Schema erstellen

Erstellt ein neues Datenbank-Schema mit allen Tabellen, Indizes und Triggern:

```bash
python mockfactory.py --create-schema
```

**API-Endpunkt**: `POST /api/schema/root/create/{schema}`  
**Authentifizierung**: Basic Auth mit `mariadbroot` und `mariadbdbrootpassword`

### Datenbank initialisieren

Initialisiert das Schema mit einer Schulnummer:

```bash
python mockfactory.py --init-db
```

oder direkt:

```bash
python init_database.py
```

**API-Endpunkt**: `POST /db/{schema}/schule/init/{schulnummer}`  
**Authentifizierung**: Basic Auth mit `username` und `password`

Die Initialisierung erstellt die Schulstruktur mit:
- Schulform und Bezeichnung
- Adressdaten
- Kontaktinformationen
- Schuljahresabschnitte
- Grundeinstellungen

### Schulen befüllen

```bash
python mockfactory.py --populate-schulen
```

Füllt den Katalog mit den aktiven Schulen aus der Schuldatei (`POST /db/{schema}/schule/schulen/create`), ohne die eigene Schule. Ohne weitere Angaben sind das die Schulen des Kreises bzw. der kreisfreien Stadt, in der die eigene Schule liegt. Andere Auswahl in der `config.json`:

```json
"schulenKatalog": {
  "regionalschluessel": ["05124", "05120"],
  "schulformen": ["G", "GE", "GY"]
}
```

- **regionalschluessel**: Anfang des amtlichen Regionalschlüssels (05124 = Wuppertal, 05 = ganz NRW mit über 5000 Schulen)
- **schulformen**: optional, Kürzel. `--patch-schueler-schulbesuch` braucht Grundschulen (`G`) im Katalog

## Schuldatei

Testschulen, Schulen-Katalog und Schulprofil kommen aus der Schuldatei NRW. Sie wird in dieser Reihenfolge gelesen:

1. der Abruf der letzten 24 Stunden (`.schuldatei_konten_cache.json`)
2. ein neuer Abruf (ca. 30 MB)
3. ein älterer Zwischenstand
4. der Stand aus dem Repository in `katalogdaten/schuldatei/`, falls die Schuldatei nicht erreichbar ist

Den Stand im Repository erneuert `python schuldatei.py --stand-speichern` (Datum steht in `stand.txt`).

**Schulprofil:** Aus dem Eintrag der eigenen Schulnummer werden übernommen:
- **Ganztag:** Klassen und Lernabschnitte bekommen den Ganztag statt Halbtag (offen an G und PS, sonst gebunden)
- **Gliederung:** schulweit geltende Gliederungen (z. B. GY9, GY8, GMS) an Klassen und Lernabschnitten
- **Förderschwerpunkte:** An Förderschulen bekommt jeder Schüler einen der Förderschwerpunkte der Schule, an anderen Schulen etwa 5 % (Gemeinsames Lernen)

Steht in der Schuldatei nichts dazu, bleibt es bei Halbtag ohne Förderschwerpunkt. Die Testschulen sind dort noch dünn gepflegt.

### Katalogdaten befüllen

#### Fahrschülerarten

Erstellt 15 Standard-Fahrschülerarteneinträge (Busunternehmen 1-15):

```bash
python mockfactory.py --populate-fahrschuelerarten
```

**API-Endpunkt**: `POST /db/{schema}/schueler/fahrschuelerarten/create`  
**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quelle**: Statische Daten (15 Einträge)

#### Einwilligungsarten

Befüllt den Einwilligungskatalog aus der JSON-Datei `katalogdaten/einwilligungen.json`:

```bash
python mockfactory.py --populate-einwilligungsarten
```

**API-Endpunkt**: `POST /db/{schema}/schule/einwilligungsarten/new`  
**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quelle**: katalogdaten/einwilligungen.json

Einträge:
- Einwilligung Homepage
- Einwilligung Social Media
- Einwilligung Presse
- Einwilligung Werbung
- Einwilligung Externe Partner
- Einwilligung Forschung
- Einwilligung Newsletter

#### Förderschwerpunkte

Befüllt den Förderschwerpunkt-Katalog basierend auf der Schulform der Schule:

```bash
python mockfactory.py --populate-foerderschwerpunkte
```

**API-Endpunkt**: `POST /db/{schema}/foerderschwerpunkte/create`  
**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quelle**: statistikdaten/Foerderschwerpunkt.json (schulformabhängig)

Das Programm:
1. Ruft die Schulstammdaten ab, um die Schulform zu ermitteln
2. Lädt die Förderschwerpunkt-Katalogdaten
3. Filtert Einträge für die Schulform
4. Erstellt nur gültige Einträge für diese Schulform
5. Berücksichtigt zeitliche Gültigkeiten basierend auf dem aktuellen Jahr

Beispiel für Gesamtschule (GE): 10 Förderschwerpunkte
- kein Förderschwerpunkt (**)
- Sehen (BL)
- Emotionale und soziale Entwicklung (EZ)
- Geistige Entwicklung (GB)
- Hören und Kommunikation (GH)
- Körperliche und motorische Entwicklung (KB)
- Sprache (LB, SG)
- und weitere
#### Floskelgruppen

Befüllt den Floskelgruppen-Katalog aus der JSON-Datei `katalogdaten/Floskelgruppenart.json`:

```bash
python mockfactory.py --populate-floskelgruppen
```

**API-Endpunkt**: `POST /db/{schema}/schule/floskelgruppen/create`  
**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quelle**: katalogdaten/Floskelgruppenart.json

Das Programm:
1. Lädt die Floskelgruppen-Katalogdaten
2. Extrahiert den neuesten History-Eintrag für jede Floskelgruppe
3. Generiert automatisch Farben für die Benutzeroberfläche
4. Trunckt Bezeichnungen auf maximal 50 Zeichen (API-Beschränkung)
5. Erstellt alle 11 Einträge mit ihren Konfigurationen

Floskelgruppen (11 Einträge):
- ALLG: Allgemeine Floskeln
- ASV: Floskeln für Arbeits- und Sozialverhalten
- AUE: Floskeln für außerunterrichtliche Aktivitäten
- FACH: Fachbezogene Floskeln
- FSP: Bemerkungen zum Förderschwerpunkt
- FOERD: Floskeln für Fördermaßnahmen
- VERM: Floskeln für Vermerke
- VERS: Bemerkung zur Versetzung
- ZB: Floskeln für Zeugnisbemerkungen
- LELS: Floskeln für Lernentwicklung und Leistungsstand
- ÜG45: Floskeln für Übergangsempfehlungen

#### Floskeln

Befüllt den Floskeln-Katalog (Zeugnisbemerkungen und Bewertungstext-Snippets) aus der CSV-Datei `katalogdaten/Floskeln.csv`:

```bash
python mockfactory.py --populate-floskeln
```

**API-Endpunkt**: `POST /db/{schema}/schule/floskeln/create`  
**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quelle**: katalogdaten/Floskeln.csv

Das Programm:
1. Lädt die Floskeln-Katalogdaten aus CSV
2. Ordnet die Einträge zu ihren Floskelgruppen
3. Parst Jahrgänge aus komma-separierten Werten (leer wenn nicht spezifiziert)
4. Erstellt alle Einträge mit Nummer, Text, Fach, Niveau und Jahrgänge-Zuordnung

Floskeln (47 Einträge):
- 24 Bemerkungen zum Förderschwerpunkt (#2359-#2382)
- 23 Floskeln für Arbeits- und Sozialverhalten (#ASV001-#ASV023)

Die Floskeln enthalten Vorlagen mit Variablen wie:
- `$Vorname$`: wird durch den Vornamen des Schülers ersetzt
- `&Er%Sie&`: wird durch Pronomen ersetzt
- `**text**`: markiert editierbare Felder im Zeugnis

#### Haltestellen

Befüllt den Haltestellen-Katalog (Bus- und Bahnhaltestellen) aus der Textdatei `katalogdaten/haltestellen.txt`:

```bash
python mockfactory.py --populate-haltestellen
```

**API-Endpunkt**: `POST /db/{schema}/haltestellen/create`  
**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quelle**: katalogdaten/haltestellen.txt

Das Programm:
1. Lädt die Haltestellen-Katalogdaten aus Textdatei (eine pro Zeile)
2. Generiert für jede Haltestelle eine zufällige Entfernung (1-10 km zur Schule)
3. Erstellt automatische Sortierungsnummern (1-10)
4. Markiert alle Einträge als sichtbar in der Benutzeroberfläche

Haltestellen (10 Einträge):
1. Meckelstraße
2. Fingscheid
3. Hauptbahnhof
4. Opernstraße
5. Schwebebahnhof Alter Markt
6. S-Bahn Unterbarmen
7. Barmer Bahnhof
8. Nordbahntrasse
9. Haltestelle Skulpturenpark
10. Schwebebahnstation Zoo

Die Entfernung ist eine Zufallszahl zwischen 1 und 10 und wird zur Laufzeit generiert, so dass bei mehrfachem Ausführen unterschiedliche Daten entstehen.

#### Lernplattformen

Befüllt den Lernplattformen-Katalog aus der Textdatei `katalogdaten/lernplattformen.txt`:

```bash
python mockfactory.py --populate-lernplattformen
```

**API-Endpunkt**: `POST /db/{schema}/schule/lernplattformen/create`  
**Authentifizierung**: Basic Auth mit `username` und `password`  
**Quelle**: katalogdaten/lernplattformen.txt

Das Programm:
1. Lädt die Lernplattformen aus der Textdatei (eine Plattform pro Zeile)
2. Erstellt einen Eintrag mit der Bezeichnung

## Datendateien

Das Programm nutzt folgende Dateien zur Generierung realistischer Testdaten und Kataloge:

### Namensdaten
- `katalogdaten/vornamen_m.json`: Männliche Vornamen
- `katalogdaten/vornamen_w.json`: Weibliche Vornamen
- `katalogdaten/nachnamen.json`: Nachnamen
- `katalogdaten/Strassen.csv`: Straßennamen für Adressdaten

### Katalogdaten
- `katalogdaten/einwilligungen.json`: Einwilligungsarten-Katalog (7 Einträge)
- `katalogdaten/schuldatei/`: Stand der Schuldatei als Rückfall
- `katalogdaten/Floskelgruppenart.json`: Floskelgruppen-Katalog (11 Einträge)
- `katalogdaten/Floskeln.csv`: Floskeln-Katalog (47 Einträge)
- `katalogdaten/haltestellen.txt`: Haltestellen-Katalog (10 Einträge)
- `katalogdaten/lernplattformen.txt`: Lernplattformen-Katalog (Einträge pro Zeile)
- `katalogdaten/klassenstruktur.json`: Klassenstruktur-Template (Jahrgänge pro Schulform)
- `statistikdaten/Foerderschwerpunkt.json`: Förderschwerpunkt-Katalog (schulformabhängig)
- `statistikdaten/Schulform.json`: Schulform-Katalog mit IDs für Schulform-Mapping

## Entwicklungsstatus

### Implementiert ✓
- Server-Erreichbarkeit prüfen
- Datenbank-Schema erstellen, löschen, auflisten
- Datenbank-Schema initialisieren
- Katalog-Befüllung:
  - Schulen (aus der Schuldatei)
  - Fahrschülerarten (15 Einträge)
  - Einwilligungsarten (7 Einträge aus JSON-Datei)
  - Förderschwerpunkte (10+ Einträge, schulformabhängig)
  - Floskelgruppen (11 Einträge aus JSON-Datei)
  - Floskeln (47 Einträge aus CSV-Datei)
  - Haltestellen (10 Einträge aus Text-Datei mit Zufallsdistanzen)
  - Lernplattformen (Einträge aus Text-Datei)
  - Betriebe (konfigurierbare Anzahl synthetische Einträge mit je 2 Ansprechpartnern)
  - Kindergarten (20 synthetische Einträge, nur für Schulformen G, PS, S, V, WF)
  - Lehrkräfte (Zahl aus config.json, standardmäßig 100 mit Geschlechtsmix, Titel, Amtsbezeichnung)
  - Klassen (dynamisch basierend auf anzahlschueler/25, schulformspezifische Jahrgänge, automatische Klassenleiterzuweisung)
- Schülerdaten generieren (schulform-/jahrgangsgerechte Altersverteilung; optional gezielt per `--count`/`--jahrgang`/`--status`/`--append`)
- Grundlegende Konfigurationsverwaltung
- Fehlerbehandlung und Logging
- Schüler-Schulbesuch patchen (Zieljahrgänge 05-10, EF, Q1, Q2)
- Schüler-Sprachbelegungen (E/S für Zieljahrgänge 05-10, EF, Q1, Q2)
- Schüler-Telefonnummern (2 Einträge pro Schüler)
- Schüler-Misc-Daten (3 Vermerke + Einwilligungen + Lernplattformen)
- Schüler-Erzieherdaten (2 Personen pro Schüler)
- Schüler-Betrieb-Zuordnung (1 zufälliger Betrieb pro Schüler)
- Complete Setup Workflow mit allen Katalogen (25 Schritte)
- Basis-Setup Workflow (Schema + Initialisierung)

### In Planung 🚧
- Weitere Kataloge (Adressarten, Berufsfelder, etc.)
- Klassen und Kurse erweitern (Schülerzuweisungen)
- Stundenplan-Generierung
- BK/SB Fachklassen-Unterstützung (erfordert Fachklassen-Konfiguration)

## Technische Details

- **Framework**: Python 3
- **HTTP-Client**: requests
- **API-Format**: REST (JSON)
- **Authentifizierung**: HTTP Basic Auth
- **SSL**: Unterstützt selbstsignierte Zertifikate

## Fehlerbehandlung

Die Anwendung behandelt folgende Fehlerszenarien:
- Verbindungsfehler zum Server
- Timeouts
- Authentifizierungsfehler (401)
- Fehlende oder ungültige Konfiguration
- SSL-Zertifikatsprobleme

## Lizenz

Siehe LICENSE-Datei für Details.

