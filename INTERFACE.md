# Interface: stromgedacht

Befehl: `stromgedacht` (Python-Paket `stromgedacht`, Einstieg `python -m stromgedacht`,
Python >= 3.10, Abhängigkeiten: `argparse` aus der Standardbibliothek und `httpx`
(alternativ `requests`), keine BeautifulSoup nötig). Read-only, kein Login.

## Allgemeines

- Positionale Argumente sind Ortsnamen oder fünfstellige Postleitzahlen
  (`^\d{5}$`), niemals IDs.
- Ausgabe: menschenlesbarer Text auf stdout, wenn `--json` nicht gesetzt ist und
  stdout ein TTY ist. Mit `--json` (an jeder Position, vor oder nach dem
  Unterbefehl) **oder** wenn stdout kein TTY ist: genau ein JSON-Objekt auf stdout.
- Fehler im JSON-Modus: genau ein JSON-Objekt auf **stderr**, stdout bleibt leer.
  Textmodus: deutsche Fehlermeldung mit nächstem Schritt auf stderr.
- `--json` wird im Hauptparser und in jedem Unterparser definiert; im Unterparser mit
  `default=argparse.SUPPRESS`, damit der globale Wert nicht überschrieben wird.
- Zeiten werden in `Europe/Berlin` formatiert als `TT.MM.JJJJ HH:MM` (24h).
  Dauer in ganzen Minuten. Zahlen in MW ohne Tausendertrennung, gerundet auf ganze MW.
- Jeder HTTP-Request nutzt den User-Agent
  `stromgedacht-cli/0.1 (+https://github.com/smlfg/stromgedacht-cli)`.
- Es werden ausschließlich GET-Requests gesendet. Redirects werden nicht verfolgt.
  `POST /v1/powerConsumption/current` wird niemals aufgerufen.

## Unterkommandos

### `stromgedacht status <ort_oder_plz> [--in-stunden N] [--json]`

- Ruft `/v1/now?zip=<plz>` (mit `&hoursInFuture=N`, wenn `--in-stunden N` > 0) und
  `/v1/statesRelative?zip=<plz>&hoursInPast=0&hoursInFuture=<max(N,1)>` für den
  nächsten Wechsel ab.
- `--in-stunden N`: ganze Zahl >= 0, Standard 0.
- Textausgabe (Beispiel):
  ```
  Ort: Heilbronn (PLZ 74072)
  Netzstatus: Grün (Normalbetrieb)
  Empfehlung: Normaler Stromverbrauch ist möglich.
  Nächster Wechsel: 23.12.2026 22:45 auf Supergrün (bis 24.12.2026 00:00)
  ```
  Bei direkter PLZ-Eingabe lautet die erste Zeile `Ort: PLZ 74072`. Ohne nächsten
  Wechsel im Zeitraum: `Nächster Wechsel: keiner im Zeitraum`.
- Statusnamen und Empfehlungen:
  - `-1` Supergrün: „Stromverbrauch jetzt vorziehen (z. B. E-Auto laden, Waschmaschine starten).“
  - `1` Grün (Normalbetrieb): „Normaler Stromverbrauch ist möglich.“
  - `3` Orange: „Stromverbrauch reduzieren, um Kosten und CO₂ zu sparen.“
  - `4` Rot: „Stromverbrauch dringend reduzieren, um Strommangel vorzubeugen.“
  - `-99` Unbekannt: „Keine Empfehlung verfügbar; bitte später erneut abfragen.“
- JSON:
  ```json
  {"ort": "Heilbronn", "plz": "74072",
   "status": {"code": 1, "name": "Grün", "beschreibung": "Normalbetrieb"},
   "empfehlung": "Normaler Stromverbrauch ist möglich.",
   "naechster_wechsel": {"zeit": "2026-12-23T22:45:00+01:00",
     "status": {"code": -1, "name": "Supergrün"}, "bis": "2026-12-24T00:00:00+01:00"},
   "in_stunden": 0}
  ```
  `naechster_wechsel` ist `null`, wenn kein Wechsel bekannt ist.

### `stromgedacht zeitfenster <ort_oder_plz> [--stunden N] [--vergangenheit N] [--von YYYY-MM-DD] [--bis YYYY-MM-DD] [--status supergruen|gruen|orange|rot] [--limit N] [--json]`

- Ohne `--von`/`--bis`: `GET /v1/statesRelative?zip=<plz>&hoursInPast=<V>&hoursInFuture=<S>`
  mit `--stunden N` (Standard 48) und `--vergangenheit N` (Standard 0).
- Mit `--von` und/oder `--bis`: `GET /v1/states?zip=<plz>&from=<iso>&to=<iso>`.
  Fehlendes `--von` ist heute (Europe/Berlin), fehlendes `--bis` ist `--von`
  (jeweils lokale Zeit 00:00 bzw. 23:59:59). Der Bereich wird clientseitig in
  Tagesblöcke (00:00–23:59:59 Europe/Berlin, eine „Seite“ pro Kalendertag) zerlegt
  und nacheinander abgefragt. Die pro Tag gelieferten Phasen werden nicht über
  Tagesgrenzen verschmolzen; jede Phase ist ein eigenes Fenster. Treffer werden erst
  gefiltert, dann begrenzt; weitere Tagesblöcke werden nur nachgeladen, solange
  `--limit` noch nicht erreicht ist.
- `--status` akzeptiert `supergruen` (`-1`), `gruen` (`1`), `orange` (`3`), `rot` (`4`),
  Groß-/Kleinschreibung egal. Filter wird immer vor `--limit` angewendet.
- `--limit N`: ganze Zahl >= 1, Standard 20 (alle Treffer bis 20).
- Textausgabe:
  ```
  Ort: Heilbronn (PLZ 74072)
  1) 23.12.2026 22:45–24.12.2026 00:00 (75 min) Supergrün
  ```
  Ohne Treffer: Exit 0, Text `Keine Zeitfenster im gewählten Zeitraum.` (plus Filterhinweis).
- JSON:
  ```json
  {"ort": "Heilbronn", "plz": "74072",
   "zeitraum": {"von": "...", "bis": "..."},
   "filter": {"status": "supergruen"},
   "anzahl": 1,
   "fenster": [{"von": "...", "bis": "...", "dauer_min": 75,
                "state": -1, "status": "Supergrün"}]}
  ```
  `anzahl` = Anzahl der nach Filter und Limit gelieferten Fenster (`0` bei echter
  leerer Quellantwort `{"states": []}`), `filter.status` ist `null` ohne Filter.

### `stromgedacht laden <ort_oder_plz> [--stunden N] [--von YYYY-MM-DD] [--bis YYYY-MM-DD] [--min-dauer-min M] [--auch-gruen] [--limit N] [--json]`

- Alltagsnutzen für E-Auto, Waschmaschine, Wärmepumpe. Standard: nächste 48 Stunden
  über `/v1/statesRelative?zip=<plz>&hoursInPast=0&hoursInFuture=<N>` (`--stunden N`,
  Standard 48). Mit `--von`/`--bis` wie `zeitfenster` über `/v1/states` in
  Tagesblöcken (Seiten), um auch längere Zeiträume clientseitig zu filtern.
- Berücksichtigt primär `Supergrün` (`-1`), mit `--auch-gruen` zusätzlich `Grün` (`1`).
- `--min-dauer-min M`: ganze Zahl >= 0, Standard 0; Fenster mit kürzerer Dauer werden
  vor `--limit` verworfen.
- `--limit N`: ganze Zahl >= 1, Standard 10.
- Textausgabe:
  ```
  Ort: Stuttgart (PLZ 70173)
  Beste Zeitfenster für Supergrün (mindestens 45 min):
  1) 23.12.2026 22:45–24.12.2026 00:00 (75 min) Supergrün
  ```
  Mit `--auch-gruen`: `Beste Zeitfenster für Supergrün/Grün (mindestens M min):`.
  Ohne Treffer: Exit 0, Text `Keine Supergrün-Zeitfenster im gewählten Zeitraum.` und
  `Tipp: --auch-gruen aktivieren oder --stunden erhöhen.` (bzw. bei `--auch-gruen`
  `Tipp: --stunden erhöhen oder --min-dauer-min verringern.`), kein Absturz.
- JSON: wie `zeitfenster` mit zusätzlich `"mindestdauer_min": M`, `"auch_gruen": false`
  und `"hinweis": "..."` bei leerem Ergebnis.

### `stromgedacht prognose <ort_oder_plz> [--datum YYYY-MM-DD] [--von ISO] [--bis ISO] [--intervall 15m|1h] [--limit N] [--json]`

- Standard: heutiger Tag in Europe/Berlin, `GET /v1/forecast?zip=<plz>&from=<00:00>&to=<23:59>`.
  `--datum YYYY-MM-DD` wählt einen Tag (00:00–23:59 Europe/Berlin).
  `--von`/`--bis` (ISO 8601; ohne Zeitzone gilt Europe/Berlin) überschreiben den
  Zeitraum; `--datum` und `--von`/`--bis` dürfen nicht kombiniert werden (Exit 2).
- `--intervall 15m|1h`, Standard `15m`; `1h` aggregiert je vier Viertelstunden zu
  einem Stundenwert (Mittelwert, Zeitstempel der vollen Stunde). `--limit N` begrenzt
  die angezeigten Zeitreihen-Zeilen nach der Aggregation, Standard alle Punkte.
- Punkte außerhalb des angeforderten Zeitraums werden clientseitig verworfen.
- Textausgabe (Beispiel):
  ```
  Ort: Stuttgart (PLZ 70173)
  Zeitraum: 23.12.2026 00:00–23:45 (96 Viertelstunden)
  Netzlast: 5580–7881 MW (Ø 6877 MW)
  Erneuerbare: Ø 1673 MW (24 %)
  Residuallast: Ø 5204 MW
  Supergrün-Schwelle: Ø 3068 MW
  23.12.2026 00:00 | Netzlast 5959 MW | Erneuerbare 869 MW (15 %) | Residuallast 5090 MW | Supergrün 1321 MW
  ```
  Zusammenfassung immer über alle Punkte des Zeitraums (nicht nur die per `--limit`
  angezeigten Zeilen). Bei `--intervall 1h`: `(24 Stundenwerte)` statt
  `(96 Viertelstunden)`.
- JSON:
  ```json
  {"ort": "Stuttgart", "plz": "70173",
   "zeitraum": {"von": "...", "bis": "..."},
   "intervall": "15m",
   "zusammenfassung": {
     "netzlast": {"min_mw": 5580.0, "max_mw": 7881.0, "avg_mw": 6877.3},
     "erneuerbare": {"avg_mw": 1673.1, "anteil_prozent": 24.3},
     "residuallast": {"avg_mw": 5204.2},
     "supergruen_schwelle": {"avg_mw": 3068.4},
     "anzahl_viertelstunden": 96},
   "anzahl": 3,
   "punkte": [{"zeit": "2026-12-23T00:00:00+01:00", "netzlast_mw": 5959.0,
     "erneuerbare_mw": 868.694, "anteil_prozent": 14.6,
     "residuallast_mw": 5090.306, "supergruen_schwelle_mw": 1320.608}]}
  ```
- HTTP 400 mit „available from about 18:00 German time“: Exit 1, Meldung
  `Die Prognose für den Folgetag ist erst ab etwa 18:00 Uhr deutscher Zeit verfügbar.
  Nächster Schritt: Ab 18:00 Uhr erneut abfragen oder das heutige Datum verwenden.`
- HTTP 400 mit „Only up to 1 Day in the future“: Exit 1, Hinweis auf maximal 1 Tag
  Vorausschau und `--datum <heute>` als nächsten Schritt.

### `stromgedacht watch <ort_oder_plz> [--stunden N] [--ziel supergruen|orange|rot] [--state PFAD] [--reset] [--json]`

- Ruft `/v1/now?zip=<plz>` und `/v1/statesRelative?zip=<plz>&hoursInPast=0&hoursInFuture=<N>`
  ab (`--stunden N`, Standard 48).
- State-Datei: Standard `${XDG_CONFIG_HOME:-~/.config}/stromgedacht-cli/watch.json`,
  per `STROMGEDACHT_STATE_DIR` Verzeichnis überschreibbar, per `--state PFAD` exakte
  Datei überschreibbar. Verzeichnis wird angelegt, Datei mit Rechten `0600` geschrieben.
- `--reset` verwirft die bestehende Signatur und speichert neu (keine Änderungsmeldung).
- `--ziel supergruen|orange|rot` (Groß-/Kleinschreibung egal): meldet nur Statuswechsel
  in den Zielstatus oder neue Fenster mit Zielstatus; andere Änderungen aktualisieren
  die Signatur lautlos. Ohne `--ziel`: jeder Statuswechsel sowie neue Supergrün-,
  Orange- oder Rot-Fenster.
- Stabilisierung der Signatur (keine volatilen Zeitstempel): `from` der ersten Phase
  und `to` der letzten Phase (relative Serverzeit) gehen nicht ein. Die Signatur ist
  kanonisches JSON aus `plz`, `aktueller_status` (aus `/v1/now`) und `phasen`, wobei
  jede Phase außer der letzten als `{"state": <code>, "bis": <to auf 15-Minuten-Grenze
  abgerundet, ISO>}` und die letzte Phase als `{"state": <code>, "bis": null}` steht.
  Zwei Live-Aufrufe kurz hintereinander mit identischer Phasenfolge ergeben dieselbe
  Signatur und `geaendert: false`, `anzahl: 0`.
- Erster Lauf oder `--reset`: speichert Basis, `geaendert: false`, `anzahl: 0`,
  `ereignisse: []`; Text: `Überwachung gespeichert.` (plus Statuszeile).
- Folgelauf: vergleicht Signatur; Ereignisse:
  - `statuswechsel`: `aktueller_status` geändert,
  - `neues_fenster`: neue Phase mit Zustand `-1`, `3` oder `4` (oder Zielzustand),
  - `ziel_aktiv`: Zielstatus ist aktiv (nur mit `--ziel`, wenn neu aktiv).
- Text ohne Änderung: `Keine Änderungen.` Mit Änderung: `Änderung erkannt:` und je
  Ereignis eine Zeile mit lesbarer Beschreibung.
- JSON:
  ```json
  {"ort": "Heilbronn", "plz": "74072", "ziel": null,
   "status": {"code": 1, "name": "Grün", "beschreibung": "Normalbetrieb"},
   "geaendert": false, "anzahl": 0, "ereignisse": []}
  ```
  `anzahl` = Anzahl der gemeldeten Ereignisse. Eine echte leere Quellantwort
  (`states: []`) ergibt Exit 0 mit `geaendert: false`, `anzahl: 0`.

## Ortsauflösung

- Fünfstellige Ziffernfolge (`^\d{5}$`) wird ohne OpenPLZ-Aufruf direkt als PLZ genutzt.
- Sonst `GET <plz_base_url>/de/Localities?name=<ort>`, wobei zuerst der eingegebene
  Name und dann Umlaut-Tippvarianten probiert werden (`ae`→`ä`, `oe`→`ö`, `ue`→`ü`,
  `ss`→`ß`, Groß-/Kleinschreibung am Wortanfang erhalten); die erste Variante mit
  Treffern gewinnt. Es zählen nur Treffer mit `federalState.key == "08"`.
- Bei mehreren BW-Treffern wird die niedrigste `postalCode` numerisch gewählt
  (z. B. Heilbronn → `74072`, Stuttgart → `70173`, Tübingen → `72070`,
  Böblingen → `71032`). Anzeige: `<name> (PLZ <plz>)`.
- Leeres Array oder keine Treffer: Exit 1 mit `Ort nicht gefunden` und nächstem
  Schritt (Schreibweise prüfen oder 5-stellige PLZ in Baden-Württemberg angeben).
- Nur Nicht-BW-Treffer (z. B. Berlin): Exit 1 mit klarer Meldung, dass StromGedacht
  nur für Baden-Württemberg (TransnetBW) gilt, plus nächstem Schritt.

## Fehlerbehandlung und Exit-Codes

| Code | Bedeutung | Beispiele |
|---|---|---|
| 0 | Erfolg | auch echte leere Trefferliste (`anzahl: 0`) und keine Watch-Änderung |
| 1 | Fachlicher Fehler / nicht gefunden | unbekannter Ort, PLZ außerhalb BW, API-HTTP-400, 404, 410, 30x-Redirect, 200 mit falschem Inhaltstyp (`text/html`), „Ort nicht gefunden“ |
| 2 | Usage- oder Konfigurationsfehler | unbekanntes Unterkommando, fehlende Position, ungültiges `--status`/`--ziel`/`--datum`/ISO-Datum, ungültiges `STROMGEDACHT_HEUTE` |
| 3 | Netz-/Quellfehler | Verbindungsfehler, Timeout, DNS, HTTP 5xx, unparsebares JSON, unerwartetes Schema, Quellhinweis im 200-Body statt Ergebnissen |
| 4 | Zugriff verweigert / Login nötig | HTTP 401/403 (Dienst bietet keinen Login; Code reserviert) |
| 130 | Abbruch | Strg+C/EOF, keine Tracebacks |

- Jede HTTP-Antwort wird zuerst nach Status und `Content-Type` geprüft, dann geparst.
- 404, 410, 3xx-Redirect und 200 mit nicht-JSON-Inhaltstyp (`text/html`) führen zu
  Exit 1; Meldung enthält `nicht gefunden` und einen nächsten Schritt
  (z. B. `Prüfe die PLZ oder den Ort und versuche es erneut (z. B. stromgedacht status
  Heilbronn).`).
- 200 mit JSON, das statt der erwarteten Daten (`state`, `states`, Forecast-Reihen)
  nur einen Hinweis trägt (`message`, `hinweis`, `error`, `detail`, `title`, `errors`),
  ist Exit 3 mit `Quelle meldet: <Hinweis>` und nächstem Schritt; niemals `anzahl: 0`.
- Ungültiger Filterwert: Exit 2, Meldung nennt die erlaubten Werte
  (`Erlaubte Werte: supergruen, gruen, orange, rot.`); bei `--ziel` entsprechend
  `supergruen, orange, rot`, bei `--intervall` `15m, 1h`, bei `--datum`/`--von`/`--bis`
  das Format `JJJJ-MM-TT` bzw. ISO 8601.
- Textmodus-Fehler: auf stderr `Fehler: <Meldung>` und `Nächster Schritt: <Schritt>`
  (keine Tracebacks).
- JSON-Fehlerobjekt (stderr im JSON-Modus):
  ```json
  {"fehler": "…nicht gefunden… Nächster Schritt: …",
   "naechster_schritt": "…", "typ": "nicht_gefunden", "exit_code": 1}
  ```
  `typ` ist eines von `nicht_gefunden`, `usage`, `quelle`, `netzwerk`, `auth`,
  `abbruch`. Bei `--json` steht auf stdout nichts.

## Umgebungsvariablen und Konfiguration

| Variable | Standard | Bedeutung |
|---|---|---|
| `STROMGEDACHT_BASE_URL` | `https://api.stromgedacht.de` | Basis-URL der StromGedacht-API (für Fake-Server/Test) |
| `STROMGEDACHT_PLZ_BASE_URL` | `https://openplzapi.org`; wenn nur `STROMGEDACHT_BASE_URL` gesetzt ist, dieselbe URL | Basis-URL der OpenPLZ-API |
| `STROMGEDACHT_HEUTE` | aktuelles Datum in Europe/Berlin | Nur für Tests: `JJJJ-MM-TT` als „heute“ |
| `STROMGEDACHT_STATE_DIR` | `${XDG_CONFIG_HOME:-~/.config}/stromgedacht-cli` | Verzeichnis für `watch.json` |
| `XDG_CONFIG_HOME` | `~/.config` | Basis für den Config-Pfad |

- Config-Datei: `${STROMGEDACHT_STATE_DIR:-${XDG_CONFIG_HOME:-~/.config}/stromgedacht-cli}/watch.json`,
  Rechte `0600`; `--state PFAD` überschreibt den vollständigen Pfad.
- Env-Werte werden validiert: unparsebare Zahlen, ungültige URLs oder ungültiges
  `STROMGEDACHT_HEUTE` führen zu Exit 2 mit klarer Meldung, nie zu Tracebacks.
- Keine Secrets, keine Zugangsdaten, kein Login.
