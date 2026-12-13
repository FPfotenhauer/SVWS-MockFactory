# Offene Punkte: Schuldatei und neue SVWS-Endpunkte

Stand: 13.12.2026. Was umgesetzt ist, steht in der [README.md](README.md).

## Schuldatei

- Teilstandorte und Merkmale außer Ganztag werden noch nicht übernommen.
- Die Testschulen sind in der Schuldatei dünn gepflegt (Gliederungen nur bei 593004, 593011, 593012, 593015). Für Ganztag, Teilstandorte oder Bildungsgänge (BK) müssten die Einträge dort ergänzt werden.

## Bessere Demo-Daten mit neuen Endpunkten

Reihenfolge für die Oberstufe: Fachwahlen, Blockung und Kurse (D), dann der übrige Unterricht und der Stundenplan (C).

| Block | Inhalt | Endpunkte (unter `/db/{schema}`) |
|---|---|---|
| B. Lehrkräfte | umgesetzt (Qualifikation, Abschnittsdaten, Leitung und Funktionen), geprüft mit der Grundschule 593001, noch nicht mit anderen Schulformen; der Unterricht kommt mit Block C | `lehrer/unterrichtsdaten/{abschnitt}/unterricht/create` |
| C. Unterricht | Kurse, Unterrichtsverteilung, Zeitraster, Stundenplan | `kurse/create`, `kurse/kursLehrer/create/multiple`, `unterrichtsverteilung/...` (u. a. `lerngruppen/create/from/klassen`, `stundentafeln/import`), `stundenplan/...` |
| D. Oberstufe | Grundlagen umgesetzt (Abiturjahrgänge, Sprachfolge, `S0`, Lehrkräfte; geprüft mit GY 593012). Offen: Fachwahlen, Blockung und Kurse (vor Block C), danach Klausurplanung und Abitur; dabei auch die fehlenden Noten in EF, Q1 und Q2 | `gost/schueler/.../fachwahl`, `gost/blockungen/{id}/rechne/{zeit}`, `gost/blockungen/zwischenergebnisse/{id}/activate`, `gost/klausuren/...` |
| E. Schulformen | BK-Klassen (heute übersprungen), Gliederungen, Ankreuzkompetenzen | `fachklassen/create`, `schule/schulgliederungen/create`, `schule/ankreuzkompetenzen/...` |
| F. Extras | Logos und Wiedervorlagen sind umgesetzt; Schulwechsel und Zusatzerhebungen werden erstmal nicht benötigt | `schulwechsel/...`, `statistik/zusatzerhebungen/...` |

Nicht aufrufen: `email/send`, `statistik/abgabe` und die Laufbahnplanungs-E-Mail, weil sie nach außen senden.

Sinnvoll vorab: die HTTP-Aufrufe (Auth, Basis-URL, Retry) in einen gemeinsamen Client ziehen. Heute baut jedes Skript sie selbst.

## Lücken in der Historie

- Abgänge ohne Abschluss fehlen, auch Abgänge nach Klasse 10 an Schulen mit Oberstufe.
- Bei Zuzügen ist als vorherige Schule eine Grundschule eingetragen.
- Neuaufnahmen in der EF (Status 0) haben ein Aufnahmedatum von vor Jahren, aber keine früheren Lernabschnitte.
- Der Lauf über alle Testschulen wurde nach 593009 abgebrochen (bis dahin ohne HTTP-Fehler); 593010–593018 stehen aus.

## Testschulen ohne Umweg (SVWS-Server)

`init/{nr}` liefert für 593001–593018 einen 404: Der Server akzeptiert nur Art 1 (Testschulen haben Art 15), und die ausgelieferte Schuldatei enthält sie nicht. `testschule.py` initialisiert deshalb mit einer Vorlage-Schule und schreibt um. Lässt der Server Art 15 zu und wird die ausgelieferte Schuldatei aktualisiert (`./gradlew :svws-schulen:updateSchuldatei`), entfällt der Umweg.

Außerdem liefern `GET /schuldatei/schule/{nr}`, `/schultraeger` und `/schulaufsicht` für 59er-Nummern 500, vermutlich weil nur 100000–199999 vorgesehen ist.

## Fehler im SVWS-Server

`POST /schule/logoverwaltung/logos` ist in `APISchule` doppelt belegt (ZIP-Download und Anlegen); der Server antwortet immer mit dem ZIP-Download, Anlegen schlägt mit 400 fehl. `populate_logos.py` schreibt deshalb direkt in die Tabelle `Logo`.

## Offene Fragen

1. Wie gibt man beim Endpunkt `konten` Schulnummern an? `/konten/593001` liefert 401, die probierten Query-Parameter werden ignoriert.
2. Gefunden wurden 18 statt 16 Testschulen: sollen alle unterstützt werden?
