# Offene Punkte: Schuldatei und neue SVWS-Endpunkte

Stand: 14.12.2026. Was umgesetzt ist, steht in der [README.md](README.md).

## Nächste Schritte

1. **Klausurplanung und Abitur** (GY, GE). Zulassung und Abitur setzen eine abgeschlossene Q2.2 voraus, die es bei den erzeugten Jahrgängen noch nicht gibt.
2. **Berufskolleg** (Block E): Gliederungen, Fachklassen, Klassen, Schüler und Lernabschnitte (mit Gliederung, Fachklasse und Organisationsform, auch die früheren) sind angelegt (`berufskolleg.py`), ebenso die Leistungsdaten (Anlage D nach den Stundentafeln des Servers, sonst eigene nach den Rahmenstundentafeln der APO-BK). Die Planung der Oberstufe entfällt am BK; das Abitur in Anlage D kommt später.
3. **Zeugnisdruck** (Block F, alle Schulformen): Ankreuzkompetenzen je Schüler ankreuzen (angelegt sind sie), Floskelgruppen und Floskeln erweitern und in den Lernabschnitten verwenden.
4. **Blockung verbessern:** Leistungskurse auf feste Schienen legen, damit die Q2 im Stundenplan nicht die ganze Woche füllt.
5. **Block C erweitern** (bei Bedarf): Stundenplan und UV für frühere Halbjahre, A/B-Wochen, eine echte Planung für das Folgeschuljahr.

Am WBK gibt es noch keine Laufbahnplanung, sie kommt erst in den nächsten Jahren.

## Offene Blöcke

| Block | Offen | Endpunkte (unter `/db/{schema}`) |
|---|---|---|
| C. Unterricht | Umgesetzt für das aktuelle Halbjahr ohne A/B-Wochen (`stundenplan.py`, `unterrichtsverteilung.py`); offen sind frühere Halbjahre und das Folgeschuljahr | `stundenplan/...`, `unterrichtsverteilung/...`, `lehrer/unterrichtsdaten/{abschnitt}/unterricht/create` |
| D. Oberstufe | Klausurplanung, Abitur | `gost/klausuren/...`, `gost/abiturjahrgang/{abiturjahr}/...` |
| E. Schulformen | BK/SB: Abitur Anlage D (Abiturfächer 3/4, Prüfungen) | `fachklassen/create`, `schule/schulgliederungen/create` |
| F. Zeugnisdruck | Alle Schulformen: Ankreuzkompetenzen sind angelegt, offen ist das Ankreuzen je Schüler. Floskelgruppen und Floskeln: der Grundbestand (11 Gruppen, 47 Floskeln) ist angelegt; offen sind Floskeln je Schulform, Fach und Jahrgang und ihre Verwendung in den Bemerkungen der Lernabschnitte (Arbeits- und Sozialverhalten, Zeugnisbemerkungen, Lernentwicklung). | `schule/ankreuzkompetenzen/...`, `enm/ankreuzkompetenz`, `schule/floskelgruppen/...`, `schule/floskeln/...` |

Die übrigen Blöcke und Block C für das aktuelle Halbjahr sind abgeschlossen. Schulwechsel und Zusatzerhebungen werden erstmal nicht benötigt.

Nicht aufrufen: `email/send`, `statistik/abgabe` und die Laufbahnplanungs-E-Mail, weil sie nach außen senden.

Sinnvoll vorab: die HTTP-Aufrufe (Auth, Basis-URL, Retry) in einen gemeinsamen Client ziehen. Heute baut jedes Skript sie selbst.

## Zuletzt getestet

Gesamtschule 593008, `--full-setup` mit 300 Schülern und 40 Lehrkräften am 13.12.2026: in 8 Minuten durchgelaufen. Einzige HTTP-Fehler sind die bekannten (Logos per Datenbank, inzwischen behoben; `schulen/create`). Belegprüfung 115 von 115 Laufbahnen ohne Fehler, 9 Blockungen ohne Kollisionen, 3471 Oberstufennoten. Der Erweiterungskurs-Anteil liegt bei 46 % (Grenze 3,0), ohne Niveauwechsel. Keiner der 727 Kurse ist fachfremd besetzt oder in der Oberstufe ohne Sek-II-Befähigung. Stundenplan: 622 von 631 Stunden verplant, keine Doppelbelegung, keine Freistunden in der Sek I. UV: 195 Lerngruppen, 634 Unterrichte, davon 622 mit Lage, Raum und Lehrkraft, ebenfalls ohne Doppelbelegung.

Grundschule 593001, `--full-setup` mit der neuen Stundentafel nach AO-GS: erfolgreich (vom Benutzer gestartet).

Lauf über alle 18 Testschulen (`--alle-testschulen`, 300 Schüler, 40 Lehrkräfte, 3 Jahre) am 13.12.2026, je Schule 2,5–3,5 Minuten, GE/GY etwa 8,5:
- Ohne Fehler: 593001 G, 593002 H, 593005 R, 593006 PS, 593007 SK, 593008 GE, 593009 FW, 593012 GY. Dazu die bekannten HTTP-Fehler (Logos, inzwischen behoben; `schulen/create`).
- Kursarten nicht zulässig: WPI für die zweite Fremdsprache an S, SR, V und WF, PUT am BK und SB. Behoben in `kursunterricht.py`: WP1FS an R/H/S/SR, WPF an V, sonst Prüfung gegen den Katalog `ZulaessigeKursart`; BK/SB ohne Kursunterricht. Gegenprobe 593004 S und 593014 BK ohne Fehler.
- BK 593014 und SB 593018 laufen im Komplettaufbau durch, mit Stundenplan und UV (258 bzw. 269 Unterrichte).
WB 593013 läuft seit dem 14.12.2026 im Komplettaufbau durch: 154 Klassen in 7 Semestern, Abendrealschule, Abendgymnasium und Kolleg, Stundenplan 236 von 236 Stunden. Damit sind alle 18 Testschulen einmal durchgelaufen, aber nicht alle mit dem letzten Stand.

SG 593017 und KS 593015 laufen seit dem 14.12.2026 im Komplettaufbau durch. SG: wie ein Gymnasium mit Oberstufe, Belegprüfung 115 von 115 Laufbahnen ohne Fehler, 9 Blockungen ohne Kollisionen, 3483 Oberstufennoten, Stundenplan 517 von 520 Stunden. KS: Jahrgänge 01–10, Gliederung AB, Stundenplan 263 von 263 Stunden.

HI 593010 läuft seit dem 14.12.2026 im Komplettaufbau durch: Jahrgänge 01–12, Gliederung H01 in 07–10 und H02 in 11–12, Stundenplan 330 von 330 Stunden. Die fehlenden 100 Schüler lagen daran, dass das Semester „S5“ den Jahrgang „05“ überschrieb (`S6` entsprechend `06`).

## Noch nicht getestet

- Wahlpflichtkurse nur an Gymnasium und Gesamtschule geprüft; Realschule, Sekundar- und Hauptschule stehen aus.
- Grund- und Erweiterungskurse nur an der Gesamtschule geprüft (593008); Sekundar- und Hauptschule stehen aus.
- Stundenplan und Unterrichtsverteilung laufen an allen Schulformen durch; inhaltlich nur an GY, GE und G geprüft.
- Ob die SVG-Logos auch im Ausdruck erscheinen.
- Die geänderten Kursarten nur an 593004 S nachgeprüft; SR, V und WF stehen aus.

## Zu prüfende Annahmen

- Weiterbildungskolleg (WB): alle drei Bildungsgänge, Aufnahme zu jedem Semester, nur Vollbeleger, feste Leistungskurse je Bildungsgang, Stundentafeln in `weiterbildungskolleg.py`. Den Klassenunterricht trägt der Server mit der Kursart `PUK` ein, die der Katalog für WB nicht nennt. Abgänger früherer Jahre werden nicht erzeugt.
- Hibernia (HI): Jahrgänge 01 bis 12 ohne die Semester S1–S6 des Kollegs (keine Laufbahnplanung). Stundentafel der Grundschule, ab 5 der Gesamtschule, 11 und 12 wie 10; keine berufsbildenden Fächer. Lehrämter Grundschule und Gymnasium/Gesamtschule.
- Waldorfschulen (FW 01–10, WF 05–10): Sie melden nur den Fremdsprachenunterricht, angelegt sind Englisch und Französisch ab dem ersten Jahrgang (1–4 je 2, ab 5 je 3 Wochenstunden). FW 11–13 fehlen vorerst. Hibernia (HI) behält die volle Stundentafel.
- Förderschule im Bereich Gymnasium (SG): Aufbau wie ein Gymnasium (05 bis Q2), Lehrkräfte etwa zu zwei Dritteln mit Lehramt Gymnasium/Gesamtschule, sonst Sonderpädagogik.
- Klinikschule (KS): Jahrgänge 01 bis 10, Gliederung allgemeinbildend, Stundentafel der Grundschule bzw. Hauptschule.
- Berufskolleg: Standardangebot an Bildungsgängen und Fachklassen (`ANGEBOT` in `berufskolleg.py`), solange die Schuldatei keine BK-Gliederungen enthält; etwa 22 Schüler je Klasse (Teilzeitklassen der dualen Ausbildung mehr, Fachschule weniger). Alter zu Beginn des Bildungsgangs je Gliederung (`ALTER_BEI_BEGINN`), Dauer des Bildungsgangs in Halbjahren. SB-Schüler bekommen nur dann einen Förderschwerpunkt, wenn die Schuldatei einen nennt (bei 593018 nicht).

- Zweite Fremdsprache: 40 % Französisch, je 30 % Latein und Spanisch.
- An Gesamtschulen lernen etwa 40 % eine zweite Fremdsprache in der Sek I, die übrigen beginnen in der EF mit Spanisch.
- Religion: Wer weder evangelisch noch katholisch ist, hat ab Klasse 5 Praktische Philosophie.
- Wahlpflichtfächer je Schulform und ihre Häufigkeit (`WAHLPFLICHT` in `kursunterricht.py`).
- Grund- und Erweiterungskurse: Erweiterungskurs bei einem Fachschnitt von 3,0 oder besser, ohne Wechsel über die Jahre.
- Grundschule: Stundentafel nach AO-GS (Fassung ab 1.8.2025) mit 21, 22, 26 und 26 Wochenstunden einschließlich Religion. Abweichend hat Mathematik durchgehend 5 Stunden, in der Schuleingangsphase also 10 statt 11.
- Stundenplan: Montag bis Freitag ab 8 Uhr, 45-Minuten-Stunden, Sek I bis zur 8., Oberstufe bis zur 11. Stunde, Primarstufe bis zur 6.
- UV: Die Schienen der Oberstufe sind je Jahrgang getrennt (der Client legt gleich nummerierte Schienen verschiedener Jahrgänge zusammen). Kurse der Sek I, die gleichzeitig liegen, bilden ein Band.
- Fachwahlen: sechs feste LK- und Abiturfach-Profile (`PROFILE` in `fachwahlen.py`), mindestens 34 Wochenstunden in der Qualifikationsphase.

## Lücken in den Daten

- Abgänge ohne Abschluss fehlen, auch Abgänge nach Klasse 10 an Schulen mit Oberstufe.
- Bei Zuzügen ist als vorherige Schule eine Grundschule eingetragen. Zuzüge in die Q1 oder Q2 gibt es nicht, weil sie das Blocken der EF verhindern.
- Neuaufnahmen in der EF (Status 0) haben ein Aufnahmedatum von vor Jahren, aber keine früheren Lernabschnitte.
- In der Oberstufe fehlen Quartalsnoten, Noten der zentralen Klausuren der EF und Abiturdaten früherer Jahrgänge.
- In den Blockungen bleiben je Halbjahr einige Wahlen ohne Kurs (bisher 1 bis 7). Lehrkräfte kleiner Fächer haben teils zwei oder drei Kurse in derselben Schiene.
- Stundenplan: In der Q2 passen nicht alle Kurse in die Woche (GY 14, GE 9 Stunden offen), weil die Leistungskurse mit 5 Wochenstunden über viele Schienen verteilt sind. Abhilfe wäre eine Blockungsregel, die Leistungskurse auf feste Schienen legt. Mit nur 15 Lehrkräften bleiben in der Sek I einzelne Freistunden, mit 40 keine.
- In der UV bleiben diese Stunden ohne Lage. Fachräume und Kursräume werden nach Bedarf erzeugt, nicht aus der Schuldatei.
- UV-Stundentafeln enthalten für beide Halbjahre die Wochenstunden des aktuellen Halbjahrs. Pausenaufsichten gibt es in der UV nicht, sie stehen nur im Stundenplan.
- Die Deputate der Lehrkräfte werden bei der Kursverteilung nicht geprüft.
- An der Realschule fehlt Französisch als Wahlpflichtfach.
- Die Schuldatei enthält für Berufskollegs keine Gliederungen; ihr Katalog kennt die Codes der Anlagen A bis E nicht (nur C07). Der Server initialisiert jedes BK deshalb nur mit A01.
- Teilstandorte und Merkmale außer Ganztag werden aus der Schuldatei nicht übernommen.
- Die Testschulen sind in der Schuldatei dünn gepflegt (Gliederungen nur bei 593004, 593011, 593012, 593015). Für Ganztag, Teilstandorte oder Bildungsgänge (BK) müssten die Einträge dort ergänzt werden.

## SVWS-Server

- Kursblockung: Der Webclient rechnet im Browser, `blockung.py` nutzt den Server-Endpunkt `rechne`, der etwa doppelt so lange braucht wie angegeben. `blockungen/new` legt erst ab 10 Wahlen einen Kurs an. Die Regel „Lehrkräfte beachten“ vor dem Rechnen verschlechtert die Ergebnisse deutlich (Q1.1 mit 20 Schülern: 4 statt 1 Wahl ohne Kurs), deshalb werden Lehrkräfte erst danach zugeordnet. Schienen lassen sich nur vor dem ersten Rechnen ergänzen.
- `zwischenergebnisse/{id}/activate` legt für jeden Schüler des Jahrgangs einen Lernabschnitt an und bricht ab (404), wenn es keinen früheren gibt.
- `init/{nr}` liefert für 593001–593018 einen 404: Der Server akzeptiert nur Art 1 (Testschulen haben Art 15), und die ausgelieferte Schuldatei enthält sie nicht. `testschule.py` initialisiert deshalb mit einer Vorlage-Schule und schreibt um. Lässt der Server Art 15 zu und wird die ausgelieferte Schuldatei aktualisiert (`./gradlew :svws-schulen:updateSchuldatei`), entfällt der Umweg.
- `GET /schuldatei/schule/{nr}`, `/schultraeger` und `/schulaufsicht` liefern für 59er-Nummern 500, vermutlich weil nur 100000–199999 vorgesehen ist.
- `POST /schule/logoverwaltung/logos` ist in `APISchule` doppelt belegt (ZIP-Download und Anlegen); der Server unterscheidet am `Accept`-Header, nur mit `application/json` wird angelegt.
- `POST /schule/schulen/create` lehnt Testschulnummern (59xxxx) ab, weil Nummern dort mit 1 oder 9 beginnen müssen. Für die eigene Schule als Stammschule schreibt `populate_lehrer_abschnittsdaten.py` den Eintrag deshalb direkt in die Tabelle `K_Schule`.
- `unterrichtsverteilung/stundentafeln/import` braucht ein Schuljahr mit beiden Halbjahren; im laufenden ersten Halbjahr geht er nicht. `unterrichtsverteilung.py` legt die Stundentafeln deshalb selbst an.
- `unterrichtsverteilung/planungsabschnitt/{id}/kurse/import` antwortet mit 400 („Not able to deserialize“), wenn `gueltigeTempIds` mitgeschickt wird. Das Feld steht im OpenAPI-Schema, ist aber nur eine Prüfmethode.
- `klassen/abschnitt/{id}` liefert 500; Klassenleitungen werden deshalb einzeln über `klassen/{id}` gelesen.
- `klassen/create` setzt bei BK- und SB-Klassen immer eine Klassenart (Regelklasse), auch mit `idKlassenart: null`, obwohl der Katalog für BK und SB keine vorsieht. `fachklassen/create` ermittelt das DQR-Niveau nicht selbst; `berufskolleg.py` setzt es aus `schild3/dqr_niveaus`.
- Jedes benutzte Schema hält Datenbankverbindungen offen. Bei vielen Schemata ist das Limit von 151 (`max_connections`) erreicht, und Anlegen oder Zugriffe schlagen fehl.

## Offene Fragen

1. Wie gibt man beim Endpunkt `konten` Schulnummern an? `/konten/593001` liefert 401, die probierten Query-Parameter werden ignoriert.
2. Gefunden wurden 18 statt 16 Testschulen: sollen alle unterstützt werden?
