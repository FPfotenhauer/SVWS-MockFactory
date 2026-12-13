# Offene Punkte: Schuldatei und neue SVWS-Endpunkte

Stand: 13.12.2026. Was umgesetzt ist, steht in der [README.md](README.md).

## Nächste Schritte

1. **Fachwahlen** für EF, Q1 und Q2 (GY, GE) nach den Belegungsregeln; Kontrolle mit der Belegprüfung des Servers.
2. **Blockung und Kurse** der Oberstufe: Blockung anlegen, vom Server rechnen lassen, Ergebnis aktivieren. Dadurch entstehen Kurse und Leistungsdaten, auch die bisher fehlenden Noten in EF, Q1 und Q2.
3. **Unterricht** der übrigen Jahrgänge: Klassenunterricht, Wahlpflichtkurse, Lehrerzuordnung.
4. **Stundenplan**, wenn alle Kurse stehen.
5. **Klausurplanung und Abitur.**

Schritt 1, 2 und 5 betreffen nur GY, GE und WBK.

## Blöcke

| Block | Stand | Endpunkte (unter `/db/{schema}`) |
|---|---|---|
| B. Lehrkräfte | fertig: Qualifikation, Abschnittsdaten mit Stammschule, Leitung und Funktionen. Der Unterricht gehört zu Block C. | `lehrer/unterrichtsdaten/{abschnitt}/unterricht/create` |
| C. Unterricht | offen: Kurse, Unterrichtsverteilung, Zeitraster, Stundenplan | `kurse/create`, `kurse/kursLehrer/create/multiple`, `unterrichtsverteilung/...` (u. a. `lerngruppen/create/from/klassen`, `stundentafeln/import`), `stundenplan/...` |
| D. Oberstufe | Grundlagen fertig: Abiturjahrgänge, Sprachfolge, `S0`, Lehrkräfte. Offen: Fachwahlen, Blockung, Klausurplanung, Abitur | `gost/schueler/{id}/fachwahl/{idFach}`, `gost/abiturjahrgang/{abiturjahr}/belegpruefung/...`, `gost/blockungen/{id}/rechne/{zeit}`, `gost/blockungen/zwischenergebnisse/{id}/activate`, `gost/klausuren/...` |
| E. Schulformen | offen: BK-Klassen (heute übersprungen), Gliederungen, Ankreuzkompetenzen | `fachklassen/create`, `schule/schulgliederungen/create`, `schule/ankreuzkompetenzen/...` |
| F. Extras | Logos und Wiedervorlagen fertig. Schulwechsel und Zusatzerhebungen werden erstmal nicht benötigt. | `schulwechsel/...`, `statistik/zusatzerhebungen/...` |

Nicht aufrufen: `email/send`, `statistik/abgabe` und die Laufbahnplanungs-E-Mail, weil sie nach außen senden.

Sinnvoll vorab: die HTTP-Aufrufe (Auth, Basis-URL, Retry) in einen gemeinsamen Client ziehen. Heute baut jedes Skript sie selbst.

## Noch nicht getestet

- Lehrkräfte, Logos und Wiedervorlagen nur mit Grundschule 593001 und Gymnasium 593012.
- Die Grundlagen der Oberstufe nur mit dem Gymnasium, nicht mit einer Gesamtschule.
- Ob die SVG-Logos auch im Ausdruck erscheinen.
- Der Lauf über alle Testschulen wurde nach 593009 abgebrochen (bis dahin ohne HTTP-Fehler, mit dem Stand vor Block B); 593010–593018 stehen aus.

## Zu prüfende Annahmen

- Zweite Fremdsprache: 40 % Französisch, je 30 % Latein und Spanisch.
- An Gesamtschulen lernen etwa 40 % eine zweite Fremdsprache in der Sek I, die übrigen beginnen in der EF mit Spanisch.

## Lücken in den Daten

- Abgänge ohne Abschluss fehlen, auch Abgänge nach Klasse 10 an Schulen mit Oberstufe.
- Bei Zuzügen ist als vorherige Schule eine Grundschule eingetragen.
- Neuaufnahmen in der EF (Status 0) haben ein Aufnahmedatum von vor Jahren, aber keine früheren Lernabschnitte.
- EF, Q1 und Q2 haben noch keine Noten (siehe Nächste Schritte, 2).
- Teilstandorte und Merkmale außer Ganztag werden aus der Schuldatei nicht übernommen.
- Die Testschulen sind in der Schuldatei dünn gepflegt (Gliederungen nur bei 593004, 593011, 593012, 593015). Für Ganztag, Teilstandorte oder Bildungsgänge (BK) müssten die Einträge dort ergänzt werden.

## SVWS-Server

- `init/{nr}` liefert für 593001–593018 einen 404: Der Server akzeptiert nur Art 1 (Testschulen haben Art 15), und die ausgelieferte Schuldatei enthält sie nicht. `testschule.py` initialisiert deshalb mit einer Vorlage-Schule und schreibt um. Lässt der Server Art 15 zu und wird die ausgelieferte Schuldatei aktualisiert (`./gradlew :svws-schulen:updateSchuldatei`), entfällt der Umweg.
- `GET /schuldatei/schule/{nr}`, `/schultraeger` und `/schulaufsicht` liefern für 59er-Nummern 500, vermutlich weil nur 100000–199999 vorgesehen ist.
- `POST /schule/logoverwaltung/logos` ist in `APISchule` doppelt belegt (ZIP-Download und Anlegen); der Server antwortet immer mit dem ZIP-Download, Anlegen schlägt mit 400 fehl. `populate_logos.py` schreibt deshalb direkt in die Tabelle `Logo`.
- `POST /schule/schulen/create` lehnt Testschulnummern (59xxxx) ab, weil Nummern dort mit 1 oder 9 beginnen müssen. Für die eigene Schule als Stammschule schreibt `populate_lehrer_abschnittsdaten.py` den Eintrag deshalb direkt in die Tabelle `K_Schule`.

## Offene Fragen

1. Wie gibt man beim Endpunkt `konten` Schulnummern an? `/konten/593001` liefert 401, die probierten Query-Parameter werden ignoriert.
2. Gefunden wurden 18 statt 16 Testschulen: sollen alle unterstützt werden?
