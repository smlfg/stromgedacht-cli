# Anforderungen: stromgedacht-cli

## Zweck

`stromgedacht` bringt den Live-Stromnetzstatus, die geplanten Netzstatus-Zeitfenster
(Supergrün, Grün, Orange, Rot) und die 15-Minuten-Prognose von StromGedacht
(TransnetBW, Baden-Württemberg) ins Terminal. Das Tool ist read-only, braucht keinen
Login und nimmt Ortsnamen oder Postleitzahlen als positionale Angabe statt IDs.
Es richtet sich an Haushalte, E-Auto-Fahrer, Wärmepumpen-Betreiber und Agenten.

## Nutzer-Aufgaben

1. **Aktueller Netzstatus an einem Ort**: „wie ist die Netzauslastung in Heilbronn
   jetzt?“ → `stromgedacht status Heilbronn` zeigt Ampelstatus, Handlungsempfehlung
   und den nächsten Statuswechsel.
2. **Beste Ladezeitfenster finden**: „wann ist heute oder morgen Supergrün zum
   E-Auto-Laden in Stuttgart?“ → `stromgedacht laden Stuttgart --stunden 48
   --min-dauer-min 45` listet die besten Supergrün-Fenster, optional auch Grün.
3. **Geplante Zeitfenster filtern**: „welche Supergrün-Fenster gibt es in Heilbronn?“
   → `stromgedacht zeitfenster Heilbronn --stunden 48 --status supergruen`.
4. **15-Minuten-Prognose ansehen**: „wie entwickeln sich Erneuerbare und Residuallast
   heute im 15-Minuten-Takt?“ → `stromgedacht prognose Stuttgart --limit 3` mit
   Zusammenfassung und Zeitreihe (15m roh oder 1h aggregiert).
5. **Änderungen überwachen**: „gib Bescheid, wenn der Netzstatus wechselt oder
   Supergrün beginnt“ → `stromgedacht watch Heilbronn --ziel supergruen` speichert
   eine Signatur ohne volatile Zeitstempel und meldet nur echte Änderungen.
6. **Maschinenlesbare Nutzung**: alle Befehle liefern mit `--json` (vor oder nach dem
   Unterbefehl) oder bei nicht-terminaler Ausgabe genau ein JSON-Objekt; Fehler gehen
   im JSON-Modus als JSON-Objekt auf stderr, stdout bleibt leer.

## Nachfrage

Quelle: Demand-Gate vom 23.12.2026, `/home/box/cli-daily/demand-1223/demand.md`.

- Starke GitHub-Nachfrage: 17 Repositories, u. a. `jpwenzel/homeassistant-stromgedacht`
  (★10, 12/2026), `V4n1X/ha_stromgedacht` (★7, 11/2026), `mfmayer/StromGedacht` (★6),
  `jxsl13/stromgedacht` (12/2026) und `muety/stromgedacht-exporter`.
- Lücke: 0 CLI auf GitHub/PyPI/npm (`stromgedacht-cli` und `stromgedacht` 404),
  0 MCP-Server, 0 Einträge bei `maschinenlesbar-org`.

## Datenquelle

- StromGedacht-API (TransnetBW), Basis-URL `https://api.stromgedacht.de`, per
  `STROMGEDACHT_BASE_URL` überschreibbar:
  - `GET /v1/now?zip=<plz>[&hoursInFuture=<int>]` → aktueller/zukünftiger Status
    (`state`: `-1` Supergrün, `1` Grün, `3` Orange, `4` Rot, `-99` Unbekannt).
  - `GET /v1/statesRelative?zip=<plz>&hoursInPast=<int>&hoursInFuture=<int>` →
    relative Zeitfenster.
  - `GET /v1/states?zip=<plz>&from=<iso>&to=<iso>` → Zeitfenster nach Datum
    (`to` höchstens 2 Tage in der Zukunft).
  - `GET /v1/forecast?zip=<plz>&from=<iso>&to=<iso>` → 15-Minuten-Prognose in MW mit
    den Reihen `load`, `renewableEnergy`, `residualLoad`, `superGreenThreshold`;
    Folgetag erst ab ca. 18:00 Uhr deutscher Zeit, höchstens 1 Tag voraus.
- OpenPLZ API, Basis-URL `https://openplzapi.org`, per
  `STROMGEDACHT_PLZ_BASE_URL` überschreibbar:
  - `GET /de/Localities?name=<ort>` → Ortsnamen zu Postleitzahlen; für
    Baden-Württemberg zählt `federalState.key == "08"`.
- Alle Aufrufe sind lesende GET-Requests mit eigenem User-Agent
  `stromgedacht-cli/0.1 (+https://github.com/smlfg/stromgedacht-cli)`.
- `POST /v1/powerConsumption/current` wird niemals aufgerufen; es gibt keine
  schreibenden API-Aufrufe und keinen Login.
- Umlaut-Transliteration (`Tuebingen` → `Tübingen`, `Boeblingen` → `Böblingen`,
  `Schwaebisch` → `Schwäbisch`, `ss`/`ß`) wird unterstützt. Mehrere BW-PLZ eines
  Ortes werden deterministisch auf die niedrigste BW-PLZ aufgelöst und im Header
  genannt (z. B. `Heilbronn (PLZ 74072)`). Fünfstellige PLZ werden direkt genutzt.

## Funktionale Anforderungen

- Unterkommandos: `status`, `zeitfenster`, `laden`, `prognose`, `watch`.
- `--json` ist global und an jeder Position (vor/nach dem Unterbefehl) gültig, auch
  im TTY. `--version` und `--help` enden mit Exit 0.
- `zeitfenster` filtert `--status` immer vor `--limit`; `laden` filtert Status und
  Mindestdauer vor `--limit`; `--von`/`--bis` werden clientseitig in Tagesblöcken
  (Seiten) geladen, bis `--limit` passende Treffer erreicht sind oder die Quelle endet.
- `watch` speichert eine State-Datei (Standard `~/.config/stromgedacht-cli/watch.json`,
  Rechte 0600, per `--state` oder `STROMGEDACHT_STATE_DIR` überschreibbar). Die
  Änderungssignatur enthält keine volatilen Server-Zeitstempel: der relative Beginn
  der ersten Phase und das relative Ende der letzten Phase gehen nicht ein; Phasen
  werden auf stabile Zustände und 15-Minuten-Grenzen normalisiert. Zwei identische
  Aufrufe direkt hintereinander melden keine Änderung.
- Leere Trefferlisten sind nur bei ausdrücklicher leerer Quellantwort (`states: []`
  bzw. leere Forecast-Reihen) Exit 0 mit `"anzahl": 0`. Ein Quellhinweis im
  200-Body (z. B. `message`/`hinweis`/`error`/`detail`/`title` ohne erwartete Daten)
  ist ein Fehler-Exit ungleich 0 mit nächstem Schritt und nie `"anzahl": 0` – auch
  `watch` meldet dann nicht „keine neuen“.
- „Nicht gefunden“ umfasst 404, 410, Redirect (30x) auf Such-/Startseite und 200 mit
  falschem Inhaltstyp (z. B. `text/html` statt JSON): jeweils Exit 1 mit deutschem
  Hinweis „nicht gefunden“ + nächstem Schritt, kein Exit 0, kein Traceback.
- Fehler nennen den nächsten Schritt, es gibt keine Tracebacks (auch nicht bei
  Strg+C/EOF). Ungültige Filterwerte/Formate sind Exit 2 mit erlaubten Werten.
- Zeiten werden in `Europe/Berlin` (MEZ/MESZ) als `TT.MM.JJJJ HH:MM` ausgegeben;
  Datumsbefehle nutzen die menschliche Form (`heute`/`morgen`/`woche`) ohne festes
  Datum, für Tests setzt `STROMGEDACHT_HEUTE=JJJJ-MM-TT` das heutige Datum.

## Grenzen

- Inoffizielles Community-Tool, nicht von TransnetBW, StromGedacht oder OpenPLZ
  betrieben oder unterstützt.
- Read-only: keine schreibenden Aktionen, keine Anmeldung, keine echten Konten.
  Live wurde am 23.12.2026 ausschließlich lesend mit GET gegen öffentliche Seiten
  getestet; Verhalten und Verfügbarkeit der APIs können sich ändern.
- StromGedacht liefert nur Daten für Baden-Württemberg (TransnetBW). Orte außerhalb
  (z. B. Berlin) oder unbekannte PLZ führen zu einem verständlichen Fehler mit Exit 1.
- Die Prognose für den Folgetag ist erst ab ca. 18:00 Uhr deutscher Zeit verfügbar;
  Zeitfenster nach Datum reichen höchstens 2 Tage, Prognosen höchstens 1 Tag in die
  Zukunft.
- Keine Secrets, keine echten Personendaten, keine Fixtures mit realen Konten.

## Akzeptanzkriterien

- `python3 tests/harness/ux_check.py . --spec-only` endet mit Exit 0 (UX01, UX06,
  UX07 PASS).
- `tests/acceptance/test_ux_sessions.py` deckt jede UX-Sitzung aus `docs/UX.md` gegen
  den Fake-Server mit den `ux-routes` ab.
- `tests/acceptance/test_fehlerpfade.py` prüft für jeden Befehl die vier
  „nicht gefunden“-Formen 404, 410, 302-Redirect und 200 `text/html`.
- `tests/acceptance/test_filter_limit.py` prüft clientseitige Filter über mindestens
  zwei Seiten vor `--limit` inklusive eindeutiger Treffer ohne Filter.
- `tests/acceptance/test_json_position.py` prüft `--json` vor und nach jedem
  Unterbefehl, auch im TTY, mit genau einem parsebaren JSON-Objekt.
- `tests/acceptance/test_leere_treffer.py` prüft echte leere Antworten (Exit 0,
  `"anzahl": 0`), Quellhinweise im 200-Body (Fehler-Exit mit nächstem Schritt) und
  ungültige Filterwerte (Exit 2 mit erlaubten Werten).
- `tests/acceptance/test_namen.py` prüft Ortsnamen, Umlaut-Tippvarianten, Mehrdeutigkeit
  zuungunsten der niedrigsten BW-PLZ, Berlin außerhalb BW und unbekannte Orte.
- README beginnt innerhalb der ersten 40 Zeilen mit `## Schnellstart` und den
  wörtlichen Befehlen aus den `ux-session`-Blöcken.
- Lizenz MIT (Copyright smlfg).
