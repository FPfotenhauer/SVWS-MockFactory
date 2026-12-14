# Offene Punkte: Schuldatei und neue SVWS-Endpunkte

Stand: 14.12.2026. Was umgesetzt ist, steht in der [README.md](README.md).

## Nächste Schritte

1. **Alle Testschulen neu durchlaufen** (`--alle-testschulen`), weil sich seit dem letzten Gesamtlauf viel geändert hat.
2. **Klausurplanung und Abitur** (GY, GE, SG). Zulassung und Abitur setzen eine abgeschlossene Q2.2 voraus, die es bei den erzeugten Jahrgängen noch nicht gibt. Am Berufskolleg fehlt das Abitur in Anlage D.

Am WBK gibt es noch keine Laufbahnplanung, sie kommt erst in den nächsten Jahren.

## Offene Blöcke

| Block | Offen | Endpunkte (unter `/db/{schema}`) |
|---|---|---|
| D. Oberstufe | Klausurplanung, Abitur (GY, GE, SG) | `gost/klausuren/...`, `gost/abiturjahrgang/{abiturjahr}/...` |
| E. Schulformen | Alle 18 Testschulen werden aufgebaut. Offen: BK/SB Abitur Anlage D (Abiturfächer 3/4, Prüfungen), FW Jahrgänge 11–13, HI Kolleg (S1–S6) | |

Die übrigen Blöcke sind abgeschlossen, auch Block C (Unterricht) für das aktuelle Halbjahr und Block F (Zeugnisdruck). Frühere Halbjahre, A/B-Wochen und das Folgeschuljahr werden dort nicht benötigt, ebenso wenig Schulwechsel und Zusatzerhebungen.

Nicht aufrufen: `email/send`, `statistik/abgabe` und die Laufbahnplanungs-E-Mail, weil sie nach außen senden.

Sinnvoll vorab: die HTTP-Aufrufe (Auth, Basis-URL, Retry) in einen gemeinsamen Client ziehen. Heute baut jedes Skript sie selbst.

## Zuletzt getestet

`--full-setup` mit 300 Schülern, 40 Lehrkräften und 3 Jahren Historie. Jede der 18 Testschulen ist mindestens einmal komplett durchgelaufen, aber nicht alle mit dem heutigen Stand.

| Testschule | Schulform | Zuletzt | Ergebnis |
|---|---|---|---|
| 593001 | G | 14.12. | ohne Fehler, 141 Ankreuzkompetenzen |
| 593002 | H | 13.12. | ohne Fehler |
| 593003 | V | 13.12. | Kursart der zweiten Fremdsprache unzulässig, behoben, nicht nachgeprüft |
| 593004 | S | 13.12. | ohne Fehler |
| 593005 | R | 13.12. | ohne Fehler |
| 593006 | PS | 13.12. | ohne Fehler |
| 593007 | SK | 13.12. | ohne Fehler |
| 593008 | GE | 13.12. | ohne Fehler; Belegprüfung 115/115, Stundenplan 622/631 |
| 593009 | FW | 14.12. | ohne Fehler, nur Fremdsprachen |
| 593010 | HI | 14.12. | ohne Fehler; Jahrgänge 01–12, Stundenplan 330/330 |
| 593011 | WF | 14.12. | ohne Fehler, nur Fremdsprachen |
| 593012 | GY | 13.12. | ohne Fehler |
| 593013 | WB | 14.12. | ohne Fehler; 154 Klassen in 7 Semestern, Stundenplan 236/236 |
| 593014 | BK | 14.12. | ohne Fehler; Stundenplan 246/258 |
| 593015 | KS | 14.12. | ohne Fehler; Stundenplan 263/263 |
| 593016 | SR | 13.12. | Kursart der zweiten Fremdsprache unzulässig, behoben, nicht nachgeprüft |
| 593017 | SG | 14.12. | ohne Fehler; Belegprüfung 115/115, 9 Blockungen, Stundenplan 517/520 |
| 593018 | SB | 13.12. | ohne Fehler |

Überall erscheint noch der bekannte HTTP-Fehler bei `schulen/create`.

## Noch nicht getestet

- Wahlpflichtkurse nur an Gymnasium und Gesamtschule inhaltlich geprüft; Realschule, Sekundar- und Hauptschule stehen aus.
- Grund- und Erweiterungskurse nur an der Gesamtschule geprüft (593008); Sekundar- und Hauptschule stehen aus.
- Stundenplan und Unterrichtsverteilung laufen an allen Schulformen durch; inhaltlich nur an GY, GE und G geprüft.
- Ankreuzkompetenzen nur an G und BK geprüft; die Schulen mit Primarbereich und Sekundarstufe (PS, KS, V, FW, HI) stehen aus.
- BK: 12 von 258 Stunden ohne Lage, nicht mit einem früheren Stand verglichen.
- Ob die SVG-Logos auch im Ausdruck erscheinen.

## Zu prüfende Annahmen

- Weiterbildungskolleg (WB): alle drei Bildungsgänge, Aufnahme zu jedem Semester, nur Vollbeleger, feste Leistungskurse je Bildungsgang, Stundentafeln in `weiterbildungskolleg.py`. Den Klassenunterricht trägt der Server mit der Kursart `PUK` ein, die der Katalog für WB nicht nennt. Die Stundentafeln folgen nur den Rahmenwerten der APO-WBK.
- Hibernia (HI): Jahrgänge 01 bis 12 ohne die Semester S1–S6 des Kollegs (keine Laufbahnplanung). Stundentafel der Grundschule, ab 5 der Gesamtschule, 11 und 12 wie 10; keine berufsbildenden Fächer. Lehrämter Grundschule und Gymnasium/Gesamtschule.
- Waldorfschulen (FW 01–10, WF 05–10): Sie melden nur den Fremdsprachenunterricht, angelegt sind Englisch und Französisch ab dem ersten Jahrgang (1–4 je 2, ab 5 je 3 Wochenstunden). FW 11–13 fehlen vorerst.
- Förderschule im Bereich Gymnasium (SG): Aufbau wie ein Gymnasium (05 bis Q2), Lehrkräfte etwa zu zwei Dritteln mit Lehramt Gymnasium/Gesamtschule, sonst Sonderpädagogik.
- Klinikschule (KS): Jahrgänge 01 bis 10, Gliederung allgemeinbildend, Stundentafel der Grundschule bzw. Hauptschule; noch nicht mit der AO-SF-Klinikschule (`apo-texte/`) abgeglichen.
- Ankreuzkompetenzen: selbst formulierte Texte, nicht aus den Lehrplänen; Stufen „sicher“ bis „noch nicht“, falls keine eingetragen sind (`katalogdaten/ankreuzkompetenzen.json`).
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

- Abgänge ohne Abschluss fehlen, auch Abgänge nach Klasse 10 an Schulen mit Oberstufe. Am WBK gibt es keine Absolventen früherer Jahre.
- Bei Zuzügen ist als vorherige Schule eine Grundschule eingetragen. Zuzüge in die Q1 oder Q2 gibt es nicht, weil sie das Blocken der EF verhindern.
- Neuaufnahmen in der EF (Status 0) haben ein Aufnahmedatum von vor Jahren, aber keine früheren Lernabschnitte.
- In der Oberstufe fehlen Quartalsnoten, Noten der zentralen Klausuren der EF und Abiturdaten früherer Jahrgänge.
- In den Blockungen bleiben je Halbjahr einige Wahlen ohne Kurs (bisher 1 bis 7). Lehrkräfte kleiner Fächer haben teils zwei oder drei Kurse in derselben Schiene.
- Stundenplan: In der Q2 passen nicht alle Kurse in die Woche (GY 14, GE 9 Stunden offen), weil die Leistungskurse mit 5 Wochenstunden über viele Schienen verteilt sind. Das bleibt so, eine Verbesserung der Blockung wird nicht benötigt. Mit nur 15 Lehrkräften bleiben in der Sek I einzelne Freistunden, mit 40 keine.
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
2. Muss die Hiberniaschule wie die Waldorfschulen nur die Fremdsprachen melden? Bisher bekommt sie die volle Stundentafel.
