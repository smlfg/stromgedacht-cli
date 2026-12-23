# UX-Spec: stromgedacht

`stromgedacht` ist ein read-only CLI fuer den Live-Netzstatus, die Zeitfenster (Supergruen/Gruen/Orange/Rot) und die 15-Minuten-Prognose von StromGedacht (TransnetBW, Baden-Wuerttemberg). Menschen tippen Orte oder Postleitzahlen als positionale Angabe, keine IDs. Es gibt keinen Login und keine schreibenden Aktionen.

Die Basis-URL ist ueber `STROMGEDACHT_BASE_URL` (Standard `https://api.stromgedacht.de`) und die Ortsnamen-Aufloesung ueber `STROMGEDACHT_PLZ_BASE_URL` (Standard `https://openplzapi.org`) ueberschreibbar. Ist nur `STROMGEDACHT_BASE_URL` gesetzt (z. B. auf einen Fake-Server), nutzt das Tool diese Basis-URL auch fuer `/de/Localities`, solange `STROMGEDACHT_PLZ_BASE_URL` nicht gesetzt ist. Fuer deterministische Datumstests setzt die Umgebung `STROMGEDACHT_HEUTE` auf `2026-12-23`; Sitzungen nutzen die menschliche Form ohne festes Datum.

## Meta

```ux-meta
{"tool": "stromgedacht",
 "install": "pipx install git+https://github.com/smlfg/stromgedacht-cli",
 "base_url_env": "STROMGEDACHT_BASE_URL",
 "env": {"STROMGEDACHT_HEUTE": "2026-12-23"}}
```

## Sitzungen

### Installation und Netzstatus in Heilbronn

Der Ort wird als Name positional uebergeben und ueber OpenPLZ zuerst zur niedrigsten baden-wuerttembergischen PLZ aufgeloest (Heilbronn -> 74072). Danach fragt das Tool `/v1/now` und die relativen Phasen ab, zeigt die Ampelfarbe mit Handlungsempfehlung und den naechsten Wechsel.

```ux-session
$ pipx install git+https://github.com/smlfg/stromgedacht-cli
< stromgedacht
$ stromgedacht status Heilbronn
< Ort: Heilbronn (PLZ 74072)
< Netzstatus: Grün (Normalbetrieb)
< Empfehlung: Normaler Stromverbrauch ist möglich.
< Nächster Wechsel: 23.12.2026 22:45 auf Supergrün (bis 24.12.2026 00:00)
! exit 0
```

### Supergruene Zeitfenster zum E-Auto-Laden in Stuttgart

Stuttgart wird per Name aufgeloest (PLZ 70173). `laden` sucht die besten Fenster fuer energieintensive Verbraucher, standardmaessig Supergruen, und filtert nach Mindestdauer. Das Live-Fixture enthaelt am Abend ein Supergruen-Fenster von 75 Minuten.

```ux-session
$ stromgedacht laden Stuttgart --stunden 48 --min-dauer-min 45
< Ort: Stuttgart (PLZ 70173)
< Beste Zeitfenster für Supergrün (mindestens 45 min):
< 1) 23.12.2026 22:45–24.12.2026 00:00 (75 min) Supergrün
! exit 0
```

### Geplante Supergruen-Fenster in Heilbronn filtern

`zeitfenster` zeigt die geplanten Netzstatus-Fenster und filtert mit `--status` vor der Ausgabe. Zeiten erscheinen in Europe/Berlin mit Start, Ende und Dauer.

```ux-session
$ stromgedacht zeitfenster Heilbronn --stunden 48 --status supergruen
< Ort: Heilbronn (PLZ 74072)
< 1) 23.12.2026 22:45–24.12.2026 00:00 (75 min) Supergrün
! exit 0
```

### 15-Minuten-Prognose fuer Stuttgart

`prognose` zeigt heute (Standard: aktueller Tag in Europe/Berlin) die Zusammenfassung ueber Netzlast, Erneuerbare in MW und Anteil, Residuallast und Supergruen-Schwelle sowie die Zeitreihe. `--limit 3` begrenzt die angezeigten Zeilen nach der Aggregation.

```ux-session
$ stromgedacht prognose Stuttgart --limit 3
< Ort: Stuttgart (PLZ 70173)
< Zeitraum: 23.12.2026 00:00–23:45 (96 Viertelstunden)
< Netzlast: 5580–7881 MW (Ø 6877 MW)
< Erneuerbare: Ø 1673 MW (24 %)
< Residuallast: Ø 5204 MW
< Supergrün-Schwelle: Ø 3068 MW
< 23.12.2026 00:00 | Netzlast 5959 MW | Erneuerbare 869 MW (15 %) | Residuallast 5090 MW | Supergrün 1321 MW
! exit 0
```

## Lesende Routen

Alle Requests der Sitzungen gegen den Fake-Server. Die Antworten sind echte Live-Antworten vom 23.12.2026, unveraendert bzw. auf die noetigen Felder gekuerzt, ohne Personendaten.

```ux-routes
[{"method":"GET","path":"/de/Localities","query_contains":"name=Heilbronn","response":"tests/fixtures/ux/openplz_heilbronn.json","status":200,"content_type":"application/json; charset=utf-8"},
 {"method":"GET","path":"/de/Localities","query_contains":"name=Stuttgart","response":"tests/fixtures/ux/openplz_stuttgart.json","status":200,"content_type":"application/json; charset=utf-8"},
 {"method":"GET","path":"/v1/now","query_contains":"zip=74072","response":"tests/fixtures/ux/now_74072.json","status":200,"content_type":"application/json; charset=utf-8"},
 {"method":"GET","path":"/v1/statesRelative","query_contains":"zip=74072","response":"tests/fixtures/ux/states_relative_74072.json","status":200,"content_type":"application/json; charset=utf-8"},
 {"method":"GET","path":"/v1/statesRelative","query_contains":"zip=70173","response":"tests/fixtures/ux/states_relative_70173.json","status":200,"content_type":"application/json; charset=utf-8"},
 {"method":"GET","path":"/v1/forecast","query_contains":"zip=70173","response":"tests/fixtures/ux/forecast_70173.json","status":200,"content_type":"application/json; charset=utf-8"}]
```

## Formularschritte der schreibenden Aktion

Dieses Tool ist read-only: es gibt keine schreibende Aktion, keine `[j/N]`-Bestaetigung und daher keine `ux-formsteps`. `watch` schreibt nur optional eine lokale State-Datei (0600), keine API-Schreibaufrufe.
