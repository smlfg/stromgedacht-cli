# stromgedacht-cli

Live-Netzstatus, Supergrün-Zeitfenster und 15-Minuten-Prognose von StromGedacht
(TransnetBW, Baden-Württemberg) für das Terminal. Read-only, ohne Login, mit
Ortsnamen statt IDs.

## Schnellstart

```bash
pipx install git+https://github.com/smlfg/stromgedacht-cli
stromgedacht status Heilbronn
stromgedacht laden Stuttgart --stunden 48 --min-dauer-min 45
stromgedacht zeitfenster Heilbronn --stunden 48 --status supergruen
stromgedacht prognose Stuttgart --limit 3
```

## Befehle

### Aktueller Netzstatus

```bash
stromgedacht status Heilbronn
stromgedacht status 74072 --in-stunden 12
```

Zeigt Ampelstatus (Supergrün, Grün, Orange, Rot), Handlungsempfehlung und den
nächsten Statuswechsel. `--in-stunden N` fragt den Status N Stunden in der Zukunft ab.

### Ladezeitfenster

```bash
stromgedacht laden Stuttgart --stunden 48 --min-dauer-min 45
stromgedacht laden Stuttgart --auch-gruen --limit 5
stromgedacht laden 70173 --von 2026-12-23 --bis 2026-12-24 --min-dauer-min 60
```

Sucht die besten Supergrün-Fenster für E-Auto, Waschmaschine oder Wärmepumpe,
optional auch Grün (`--auch-gruen`) und mit Mindestdauer (`--min-dauer-min`).

### Geplante Zeitfenster

```bash
stromgedacht zeitfenster Heilbronn --stunden 48 --status supergruen
stromgedacht zeitfenster Stuttgart --von 2026-12-23 --bis 2026-12-24 --limit 10
```

Listet geplante Netzstatus-Zeitfenster mit Start, Ende, Dauer und Status.
`--status supergruen|gruen|orange|rot` filtert vor `--limit`.

### 15-Minuten-Prognose

```bash
stromgedacht prognose Stuttgart --limit 3
stromgedacht prognose Stuttgart --datum 2026-12-23 --intervall 1h --limit 6
stromgedacht prognose 70173 --von 2026-12-23T06:00:00+01:00 --bis 2026-12-23T12:00:00+01:00
```

Zeigt Zusammenfassung (Min/Max/Ø Netzlast, Erneuerbare in MW und Anteil,
Residuallast, Supergrün-Schwelle) sowie die Zeitreihe in MW. Die Prognose für den
Folgetag ist erst ab ca. 18:00 Uhr deutscher Zeit verfügbar.

### Statuswechsel überwachen

```bash
stromgedacht watch Heilbronn
stromgedacht watch Heilbronn --ziel supergruen --stunden 48
stromgedacht watch Heilbronn --state ./watch.json --reset
```

Speichert eine Signatur unter
`${XDG_CONFIG_HOME:-~/.config}/stromgedacht-cli/watch.json` (Rechte 0600, per
`--state` oder `STROMGEDACHT_STATE_DIR` überschreibbar) und meldet Statuswechsel
sowie neue Supergrün-/Warnfenster. Zwei identische Aufrufe direkt hintereinander
melden keine falsche Änderung.

### JSON für Agenten und Pipes

`--json` funktioniert vor und nach dem Unterbefehl und auch im Terminal:

```bash
stromgedacht --json status Heilbronn
stromgedacht status Heilbronn --json
stromgedacht zeitfenster Heilbronn --status supergruen --json
```

Ohne `--json` wird automatisch JSON ausgegeben, wenn stdout kein Terminal ist.
Im JSON-Modus steht auf stdout genau ein JSON-Objekt; Fehler gehen als JSON-Objekt
auf stderr, stdout bleibt leer.

## Ortsnamen und PLZ

- Ortsnamen werden über OpenPLZ zuerst zur niedrigsten baden-württembergischen PLZ
  aufgelöst (Heilbronn → 74072, Stuttgart → 70173). Mehrere PLZ werden im Header
  genannt.
- Umlaut-Tippvarianten wie `Tuebingen`, `Boeblingen` oder `Schwaebisch` funktionieren.
- Fünfstellige PLZ werden direkt genutzt.
- StromGedacht gilt nur für Baden-Württemberg (TransnetBW). Orte außerhalb, z. B.
  Berlin, führen zu einem verständlichen Fehler mit Exit 1.

## Konfiguration

| Variable | Standard | Bedeutung |
|---|---|---|
| `STROMGEDACHT_BASE_URL` | `https://api.stromgedacht.de` | Basis-URL der StromGedacht-API |
| `STROMGEDACHT_PLZ_BASE_URL` | `https://openplzapi.org` (bei gesetzter `STROMGEDACHT_BASE_URL` ohne eigene PLZ-URL dieselbe URL) | Basis-URL der OpenPLZ-API |
| `STROMGEDACHT_HEUTE` | aktuelles Datum (Europe/Berlin) | Test-Override `JJJJ-MM-TT` für „heute“ |
| `STROMGEDACHT_STATE_DIR` | `${XDG_CONFIG_HOME:-~/.config}/stromgedacht-cli` | Verzeichnis für `watch.json` |
| `XDG_CONFIG_HOME` | `~/.config` | Basis für den Config-Pfad |

Ausführliche Details zu Argumenten, JSON-Objekten und Fehlermeldungen stehen in
[`INTERFACE.md`](INTERFACE.md), Anforderungen und Grenzen in
[`ANFORDERUNGEN.md`](ANFORDERUNGEN.md).

## Exit-Codes

| Code | Bedeutung |
|---|---|
| `0` | Erfolg (auch echte leere Trefferliste mit `"anzahl": 0`) |
| `1` | Fachlicher Fehler / nicht gefunden (unbekannter Ort, PLZ außerhalb BW, API-400, 404/410/Redirect/HTML statt JSON) |
| `2` | Usage- oder Konfigurationsfehler (ungültige Argumente, Filterwerte, Datumsangaben) |
| `3` | Netz-/Quellfehler (Verbindung, Timeout, HTTP 5xx, kaputte Antwort, Quellhinweis statt Daten) |
| `4` | Zugriff verweigert / Login nötig (reserviert; der Dienst hat keinen Login) |
| `130` | Abbruch mit Strg+C/EOF (keine Tracebacks) |

## Hinweis

Dies ist ein inoffizielles Community-Tool und steht in keiner Verbindung zu
TransnetBW, StromGedacht oder OpenPLZ. Es ist read-only, braucht keinen Login und
sendet keine schreibenden Aufrufe; `POST /v1/powerConsumption/current` wird nie
aufgerufen. Live getestet wurde nur lesend per GET am 23.12.2026. Daten und
Verfügbarkeit der öffentlichen APIs können sich ändern.

## Entwicklung

Die UX-Spec liegt in `docs/UX.md` (aus der Vorlage in `scratch/ref/UX-template.md`).
Das UX-Gate wird mit folgenden Befehlen geprüft:

```bash
python3 tests/harness/ux_check.py . --spec-only
python3 tests/harness/ux_check.py .
python3 tests/harness/ux_session.py .
```

Regeln und Workflow: `scratch/ref/AGENTS.md`, `scratch/ref/WORKFLOW.md`.

## Verifikation

Offline-Gate (pytest acceptance/harness, pii_guard), JSON-Verdict auf stdout:

```bash
python3 scripts/verify_gate.py
```

Git-Hook aktivieren: `git config core.hooksPath .githooks`

## Lizenz

MIT – siehe [`LICENSE`](LICENSE), Copyright smlfg.
