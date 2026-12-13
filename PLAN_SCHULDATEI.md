# Offene Punkte: Schuldatei und neue SVWS-Endpunkte

Stand: 13.12.2026. Was umgesetzt ist, steht in der [README.md](README.md).

## Schuldatei

- Teilstandorte und Merkmale außer Ganztag werden noch nicht übernommen.
- Die Testschulen sind in der Schuldatei dünn gepflegt (Gliederungen nur bei 593004, 593011, 593012, 593015). Für Ganztag, Teilstandorte oder Bildungsgänge (BK) müssten die Einträge dort ergänzt werden.

## Bessere Demo-Daten mit neuen Endpunkten

In dieser Reihenfolge, jeder Block einzeln nutzbar:

| Block | Inhalt | Endpunkte (unter `/db/{schema}`) |
|---|---|---|
| B. Lehrkräfte | Lehramt, Fächer, Funktionen, Schulleitung, Stunden, Unterricht | `lehrer/personaldaten/...`, `lehrer/funktionen`, `lehrer/schulleitung`, `lehrer/personalabschnittsdaten`, `lehrer/unterrichtsdaten/{abschnitt}/unterricht/create` |
| C. Unterricht | Kurse, Unterrichtsverteilung, Zeitraster, Stundenplan | `kurse/create`, `kurse/kursLehrer/create/multiple`, `unterrichtsverteilung/...` (u. a. `lerngruppen/create/from/klassen`, `stundentafeln/import`), `stundenplan/...` |
| D. Oberstufe | Fachwahlen, Klausurplanung, Abitur (GY, GE, WBK); auch die fehlenden Noten in EF, Q1 und Q2 (keine Stundentafel) | `gost/schueler/...`, `gost/klausuren/...`, `abitur` |
| E. Schulformen | BK-Klassen (heute übersprungen), Gliederungen, Ankreuzkompetenzen | `fachklassen/create`, `schule/schulgliederungen/create`, `schule/ankreuzkompetenzen/...` |
| F. Extras | Logo, Schulwechsel, Wiedervorlagen, Zusatzerhebungen | `schule/logoverwaltung/logos`, `schulwechsel/...`, `wiedervorlage/neu`, `statistik/zusatzerhebungen/...` |

Nicht aufrufen: `email/send`, `statistik/abgabe` und die Laufbahnplanungs-E-Mail, weil sie nach außen senden.

Sinnvoll vorab: die HTTP-Aufrufe (Auth, Basis-URL, Retry) in einen gemeinsamen Client ziehen. Heute baut jedes Skript sie selbst.

## Lücken in der Historie

- Abgänge ohne Abschluss fehlen, auch Abgänge nach Klasse 10 an Schulen mit Oberstufe.
- Bei Zuzügen ist als vorherige Schule eine Grundschule eingetragen.
- Neuaufnahmen in der EF (Status 0) haben ein Aufnahmedatum von vor Jahren, aber keine früheren Lernabschnitte.
- Voll durchgelaufen ist `--full-setup` nur für Gesamtschule und Grundschule.

## Testschulen ohne Umweg (SVWS-Server)

`init/{nr}` liefert für 593001–593018 einen 404: Der Server akzeptiert nur Art 1 (Testschulen haben Art 15), und die ausgelieferte Schuldatei enthält sie nicht. `testschule.py` initialisiert deshalb mit einer Vorlage-Schule und schreibt um. Lässt der Server Art 15 zu und wird die ausgelieferte Schuldatei aktualisiert (`./gradlew :svws-schulen:updateSchuldatei`), entfällt der Umweg.

Außerdem liefern `GET /schuldatei/schule/{nr}`, `/schultraeger` und `/schulaufsicht` für 59er-Nummern 500, vermutlich weil nur 100000–199999 vorgesehen ist.

## Offene Fragen

1. Wie gibt man beim Endpunkt `konten` Schulnummern an? `/konten/593001` liefert 401, die probierten Query-Parameter werden ignoriert.
2. Gefunden wurden 18 statt 16 Testschulen: sollen alle unterstützt werden?
