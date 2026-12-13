# Offene Punkte: Schuldatei und neue SVWS-Endpunkte

Stand: 13.12.2026. Was umgesetzt ist, steht in der [README.md](README.md).

## Nächste Schritte

1. **Block C** ist für das aktuelle Halbjahr umgesetzt: Stundenplan (`stundenplan.py`) und Unterrichtsverteilung (`unterrichtsverteilung.py`). Offen sind frühere Halbjahre, A/B-Wochen und eine echte Planung für das Folgeschuljahr.
2. **Klausurplanung und Abitur** (GY, GE). Zulassung und Abitur setzen eine abgeschlossene Q2.2 voraus, die es bei den erzeugten Jahrgängen noch nicht gibt.
3. **Weitere Schulformen** (Block E): BK, Gliederungen, Ankreuzkompetenzen.

Am WBK gibt es noch keine Laufbahnplanung, sie kommt erst in den nächsten Jahren.

## Offene Blöcke

| Block | Offen | Endpunkte (unter `/db/{schema}`) |
|---|---|---|
| C. Unterricht | Stundenplan und UV nur für das aktuelle Halbjahr, ohne A/B-Wochen | `unterrichtsverteilung/...` (u. a. `lerngruppen/create/from/klassen`, `stundentafeln/import`), `stundenplan/...`, `lehrer/unterrichtsdaten/{abschnitt}/unterricht/create` |
| D. Oberstufe | Klausurplanung, Abitur | `gost/klausuren/...`, `gost/abiturjahrgang/{abiturjahr}/...` |
| E. Schulformen | BK-Klassen (heute übersprungen), Gliederungen, Ankreuzkompetenzen | `fachklassen/create`, `schule/schulgliederungen/create`, `schule/ankreuzkompetenzen/...` |

Die übrigen Blöcke sind abgeschlossen. Schulwechsel und Zusatzerhebungen werden erstmal nicht benötigt.

Nicht aufrufen: `email/send`, `statistik/abgabe` und die Laufbahnplanungs-E-Mail, weil sie nach außen senden.

Sinnvoll vorab: die HTTP-Aufrufe (Auth, Basis-URL, Retry) in einen gemeinsamen Client ziehen. Heute baut jedes Skript sie selbst.

## Noch nicht getestet

- Wahlpflichtkurse nur an Gymnasium und Gesamtschule geprüft; Realschule, Sekundar- und Hauptschule stehen aus.
- Grund- und Erweiterungskurse nur an der Gesamtschule geprüft (593008); Sekundar- und Hauptschule stehen aus.
- Stundenplan nur am Gymnasium 593012 geprüft (485 von 499 Stunden verplant, ohne Doppelbelegungen). Übrige Schulformen, besonders Grundschule und Gesamtschule, stehen aus.
- Unterrichtsverteilung nur am Gymnasium 593012 geprüft: 162 Lerngruppen, 502 Unterrichte, davon 485 mit Lage, ohne Doppelbelegung von Lehrkraft, Raum oder Schüler.
- Lehrkräfte, Logos und Wiedervorlagen nur mit Grundschule 593001 und Gymnasium 593012.
- Grenze 3,0 für Erweiterungskurse und die Sek-II-Befähigung je Oberstufenfach an der Gesamtschule (vorher 61 fachfremde Oberstufenkurse).
- Ob die SVG-Logos auch im Ausdruck erscheinen.
- Der Lauf über alle Testschulen wurde nach 593009 abgebrochen (bis dahin ohne HTTP-Fehler, mit dem Stand vor Block B); 593010–593018 stehen aus.

## Zu prüfende Annahmen

- Zweite Fremdsprache: 40 % Französisch, je 30 % Latein und Spanisch.
- An Gesamtschulen lernen etwa 40 % eine zweite Fremdsprache in der Sek I, die übrigen beginnen in der EF mit Spanisch.
- Religion: Wer weder evangelisch noch katholisch ist, hat ab Klasse 5 Praktische Philosophie.
- Wahlpflichtfächer je Schulform und ihre Häufigkeit (`WAHLPFLICHT` in `kursunterricht.py`).
- Grund- und Erweiterungskurse: Erweiterungskurs bei einem Fachschnitt von 3,0 oder besser, ohne Wechsel über die Jahre.
- Fachwahlen: sechs feste LK- und Abiturfach-Profile (`PROFILE` in `fachwahlen.py`), mindestens 34 Wochenstunden in der Qualifikationsphase.

## Lücken in den Daten

- Abgänge ohne Abschluss fehlen, auch Abgänge nach Klasse 10 an Schulen mit Oberstufe.
- Bei Zuzügen ist als vorherige Schule eine Grundschule eingetragen. Zuzüge in die Q1 oder Q2 gibt es nicht, weil sie das Blocken der EF verhindern.
- Neuaufnahmen in der EF (Status 0) haben ein Aufnahmedatum von vor Jahren, aber keine früheren Lernabschnitte.
- In der Oberstufe fehlen Quartalsnoten, Noten der zentralen Klausuren der EF und Abiturdaten früherer Jahrgänge.
- In den Blockungen bleiben je Halbjahr einige Wahlen ohne Kurs (bisher 1 bis 6). Lehrkräfte kleiner Fächer haben teils zwei oder drei Kurse in derselben Schiene.
- Stundenplan: In der Q2 passen nicht alle Kurse in die Woche (am GY 14 Stunden offen), weil die Leistungskurse mit 5 Wochenstunden über viele Schienen verteilt sind. Abhilfe wäre eine Blockungsregel, die Leistungskurse auf feste Schienen legt. Mit nur 15 Lehrkräften bleiben auch in der Sek I einzelne Freistunden.
- UV-Stundentafeln enthalten für beide Halbjahre die Wochenstunden des aktuellen Halbjahrs. Pausenaufsichten gibt es in der UV nicht, sie stehen nur im Stundenplan.
- Die Deputate der Lehrkräfte werden bei der Kursverteilung nicht geprüft.
- An der Realschule fehlt Französisch als Wahlpflichtfach.
- Teilstandorte und Merkmale außer Ganztag werden aus der Schuldatei nicht übernommen.
- Die Testschulen sind in der Schuldatei dünn gepflegt (Gliederungen nur bei 593004, 593011, 593012, 593015). Für Ganztag, Teilstandorte oder Bildungsgänge (BK) müssten die Einträge dort ergänzt werden.

## SVWS-Server

- Kursblockung: Der Webclient rechnet im Browser, `blockung.py` nutzt den Server-Endpunkt `rechne`, der etwa doppelt so lange braucht wie angegeben. `blockungen/new` legt erst ab 10 Wahlen einen Kurs an. Die Regel „Lehrkräfte beachten“ vor dem Rechnen verschlechtert die Ergebnisse deutlich (Q1.1 mit 20 Schülern: 4 statt 1 Wahl ohne Kurs), deshalb werden Lehrkräfte erst danach zugeordnet. Schienen lassen sich nur vor dem ersten Rechnen ergänzen.
- `zwischenergebnisse/{id}/activate` legt für jeden Schüler des Jahrgangs einen Lernabschnitt an und bricht ab (404), wenn es keinen früheren gibt.
- `init/{nr}` liefert für 593001–593018 einen 404: Der Server akzeptiert nur Art 1 (Testschulen haben Art 15), und die ausgelieferte Schuldatei enthält sie nicht. `testschule.py` initialisiert deshalb mit einer Vorlage-Schule und schreibt um. Lässt der Server Art 15 zu und wird die ausgelieferte Schuldatei aktualisiert (`./gradlew :svws-schulen:updateSchuldatei`), entfällt der Umweg.
- `GET /schuldatei/schule/{nr}`, `/schultraeger` und `/schulaufsicht` liefern für 59er-Nummern 500, vermutlich weil nur 100000–199999 vorgesehen ist.
- `POST /schule/logoverwaltung/logos` ist in `APISchule` doppelt belegt (ZIP-Download und Anlegen); der Server antwortet immer mit dem ZIP-Download, Anlegen schlägt mit 400 fehl. `populate_logos.py` schreibt deshalb direkt in die Tabelle `Logo`.
- `POST /schule/schulen/create` lehnt Testschulnummern (59xxxx) ab, weil Nummern dort mit 1 oder 9 beginnen müssen. Für die eigene Schule als Stammschule schreibt `populate_lehrer_abschnittsdaten.py` den Eintrag deshalb direkt in die Tabelle `K_Schule`.
- Jedes benutzte Schema hält Datenbankverbindungen offen. Bei vielen Schemata ist das Limit von 151 (`max_connections`) erreicht, und Anlegen oder Zugriffe schlagen fehl.

## Offene Fragen

1. Wie gibt man beim Endpunkt `konten` Schulnummern an? `/konten/593001` liefert 401, die probierten Query-Parameter werden ignoriert.
2. Gefunden wurden 18 statt 16 Testschulen: sollen alle unterstützt werden?
