# Pflicht-QA stromgedacht-cli (Workflow Schritt 6)

- Datum: 24.12.2026
- Version: `stromgedacht 0.1.0`, Commit `4045d14` (QA-Stand vor diesem Doku-Commit)
- Installation: frische `pipx`-Installation aus `git+https://github.com/smlfg/stromgedacht-cli`, Protokoll `scratch/qa/pipx-install.log`; Aufruf über `PATH=$PWD/scratch/pipx/bin:$PATH`, nicht aus `scratch/venv`.
- Live-Prüfung: ausschließlich lesende GET-Requests an `https://api.stromgedacht.de` und `https://openplzapi.org`, User-Agent `stromgedacht-cli/0.1 (+https://github.com/smlfg/stromgedacht-cli)`. Kein Login, keine schreibenden Aufrufe, kein Push.
- Fake-Prüfung: `tests/harness/fake_server.py` mit den `ux-routes` aus `docs/UX.md`, `STROMGEDACHT_BASE_URL=<fake>` und `STROMGEDACHT_HEUTE=2026-12-23`.

## Prüftabelle

| # | Prüfung | Befehl | Erwartet | Ergebnis | Beleg (gekürzt) |
|---|---|---|---|---|---|
| 1 | Frische pipx-Installation | `cat scratch/qa/pipx-install.log`; `PATH=$PWD/scratch/pipx/bin:$PATH which stromgedacht` | Paket 0.1.0 installiert, Binary im PATH | OK | `installed package stromgedacht-cli 0.1.0`; `scratch/pipx/bin/stromgedacht` |
| 2 | `--version` und `--help` | `script -qc "stromgedacht --version"`; `script -qc "stromgedacht --help"` | Exit 0, Version, fünf Unterkommandos sichtbar | OK | `stromgedacht 0.1.0`; Usage listet `status,zeitfenster,laden,prognose,watch` (scratch/qa/version.log, help.log) |
| 3 | Hilfe aller Unterkommandos | je `script -qc "stromgedacht <sub> --help"` | Exit 0 für alle fünf | OK | `COMMAND_EXIT_CODE="0"` in scratch/qa/help_*.log |
| 4 | README-Schnellstart Status live im TTY | `script -qc "stromgedacht status Heilbronn"` | Ort/PLZ 74072, Ampelstatus, Empfehlung, nächster Wechsel | OK | `Ort: Heilbronn (PLZ 74072)`; `Netzstatus: Supergrün (Stromüberschuss)`; Exit 0 (scratch/qa/status_heilbronn.log) |
| 5 | README-Schnellstart laden live im TTY | `script -qc "stromgedacht laden Stuttgart --stunden 48 --min-dauer-min 45"` | Supergrün-Fenster mit mindestens 45 min | OK | `1) 24.12.2026 05:07–24.12.2026 21:30 (982 min) Supergrün`; Exit 0 (scratch/qa/laden_stuttgart.log) |
| 6 | README-Schnellstart zeitfenster live im TTY | `script -qc "stromgedacht zeitfenster Heilbronn --stunden 48 --status supergruen"` | nur Supergrün-Fenster | OK | 2 Fenster, beide `Supergrün`; Exit 0 (scratch/qa/zeitfenster_heilbronn.log) |
| 7 | README-Schnellstart prognose live im TTY | `script -qc "stromgedacht prognose Stuttgart --limit 3"` | Zusammenfassung und 3 Zeitreihenzeilen | OK | `Zeitraum: 24.12.2026 00:00–23:45 (96 Viertelstunden)`, 3 Zeilen; Exit 0 (scratch/qa/prognose_stuttgart.log) |
| 8 | README-Schnellstart komplett gegen Fake-Server mit ux-routes | `python3 scratch/qa/run_fake_quickstart.py` | alle vier Befehle Exit 0 mit erwarteten Ausgaben, Requests nur am Fake-Server | OK | 4/4 Exit 0, 9 GET-Requests am Fake-Server, keine Fremdhosts (scratch/qa/fake_quickstart.txt) |
| 9 | `status --in-stunden` und direkte PLZ | `stromgedacht status Heilbronn --in-stunden 12`; `stromgedacht status 74072 --in-stunden 12 --json` | Status für +12h, `in_stunden: 12`, `ort: PLZ 74072` | OK | JSON `{"ort": "PLZ 74072", ..., "in_stunden": 12}`; Exit 0 (scratch/qa/status_in12_json.log) |
| 10 | Filter `--status` über alle Treffer | 4x `zeitfenster Heilbronn --stunden 48 --status <wert> --limit 50 --json` | jeder Treffer hat den gefilterten Status | OK | supergruen 2/2, gruen 2/2, orange 0, rot 0, je `bad 0` (scratch/qa/semantic_check.txt) |
| 11 | Filter `laden` über alle Treffer | `laden Stuttgart --stunden 48 --min-dauer-min 45 --limit 50 --json`; `laden Stuttgart --stunden 48 --auch-gruen --min-dauer-min 30 --limit 50 --json` | Supergrün bzw. Supergrün/Grün, Dauer mindestens Mindestdauer | OK | Supergrün 1 Treffer 0 Verstöße; mit Grün 3 Treffer 0 Verstöße (scratch/qa/laden_sg.json, laden_ag.json) |
| 12 | Filter vor `--limit` | `zeitfenster Stuttgart --von 2026-12-23 --bis 2026-12-24 --status supergruen --limit 1 --json` | genau 1 Supergrün-Treffer, nicht das frühere Grün | OK | `anzahl: 1`, `von: 2026-12-23T22:45:00+01:00`, Status `Supergrün` (scratch/qa/filter_vor_limit.json) |
| 13 | Prognose 1h-Aggregation und Limit | `stromgedacht prognose Stuttgart --datum 2026-12-23 --intervall 1h --limit 6` | 24 Stundenwerte, 6 angezeigte Zeilen, Zusammenfassung über 96 Viertelstunden | OK | `Zeitraum: 23.12.2026 00:00–23:00 (24 Stundenwerte)`, 6 Zeilen, Ø 6877 MW (scratch/qa/prog_1h.log) |
| 14 | Prognose-Rechenwerte | `stromgedacht prognose Stuttgart --json` plus Nachrechnen | Min/Max/Ø Netzlast, Erneuerbaren-Anteil, Residuallast und Supergrün-Schwelle stimmen mit den 96 Punkten überein | OK | `4809–6198 Ø 5569.6`, Anteil `45.9 vs 45.9`, 96 Punkte (scratch/qa/semantic_check.txt) |
| 15 | Prognose `--von/--bis` | `stromgedacht prognose 70173 --von 2026-12-23T06:00:00+01:00 --bis 2026-12-23T12:00:00+01:00` | nur Punkte im Zeitraum, 25 Viertelstunden | OK | `Zeitraum: 23.12.2026 06:00–12:00 (25 Viertelstunden)`; Exit 0 (scratch/qa/prog_vonbis.log) |
| 16 | Watch State-Datei und stabile Signatur | `watch Heilbronn --state scratch/qa/watch_state.json --reset`, danach identischer Aufruf ohne `--reset` | Datei 0600, erster Lauf gespeichert, zweiter Lauf keine Änderung | OK | `600 scratch/qa/watch_state.json`; `Überwachung gespeichert.`; danach `Keine Änderungen.`; Exit 0 (scratch/qa/watch_reset.log, watch_second.log) |
| 17 | Watch `--ziel`, `--reset` und JSON | `watch Heilbronn --ziel supergruen --stunden 48 ...`; `watch ... --reset --json`; `watch ... --json` | Exit 0, keine falsche Änderung, genau ein JSON-Objekt | OK | `geaendert: false, anzahl: 0, ereignisse: []` (scratch/qa/watch_json_reset.log, watch_json_second.log) |
| 18 | Watch-Standardpfade | `XDG_CONFIG_HOME=... watch Heilbronn --reset`; `STROMGEDACHT_STATE_DIR=... watch Heilbronn --reset` | `${XDG_CONFIG_HOME}/stromgedacht-cli/watch.json` bzw. `<STATE_DIR>/watch.json`, Rechte 0600 | OK | `600 scratch/qa/xdg_home/stromgedacht-cli/watch.json`; `600 scratch/qa/state_dir/watch.json` |
| 19 | Namen live mit ortsfremden Beispielen | `status Tübingen`; `status Mannheim`; `status Freiburg`; `status Goeppingen`; `status 'Schwaebisch Gmuend'` | korrekte Auflösung zu Name und BW-PLZ | OK | Tübingen 72070, Mannheim 68159, Freiburg im Breisgau 79098, Göppingen 73033, Schwäbisch Gmünd 73072 |
| 20 | Umlaut-Tippvarianten live | `status Tuebingen`; `status Boeblingen`; `status 'Schwaebisch Hall'` | aufgelöst zu Tübingen, Böblingen, Schwäbisch Hall | OK | `Tübingen (PLZ 72070)`, `Böblingen (PLZ 71032)`, `Schwäbisch Hall (PLZ 74523)` (scratch/qa/tipp_*.log) |
| 21 | Niedrigste BW-PLZ bei mehreren Treffern | `status Heilbronn`; `status Stuttgart` | 74072 bzw. 70173 | OK | Header `Heilbronn (PLZ 74072)`, `Stuttgart (PLZ 70173)` |
| 22 | Ort außerhalb BW und Berliner PLZ | `status Berlin`; `status 10115` | Exit 1, deutsche Meldung zu Baden-Württemberg/TransnetBW mit nächstem Schritt, kein Traceback | OK | `StromGedacht gilt nur für Baden-Württemberg (TransnetBW)`; `COMMAND_EXIT_CODE="1"` (scratch/qa/status_berlin.log, plz_berlin.log) |
| 23 | Unbekannter Ort und ungültige PLZ | `status Nirgendwohausen`; `status 1234` | Exit 1 mit nächstem Schritt | OK | `Ort nicht gefunden...`; `COMMAND_EXIT_CODE="1"` (scratch/qa/ort_unbekannt.log, plz_4digits.log) |
| 24 | Prognose Folgetag vor 18 Uhr | `prognose Stuttgart --datum 2026-12-25` | Exit 1, Hinweis auf 18:00 Uhr deutscher Zeit und nächsten Schritt | OK | `Die Prognose für den Folgetag ist erst ab etwa 18:00 Uhr deutscher Zeit verfügbar.`; Exit 1 (scratch/qa/prog_folgetag.log) |
| 25 | Prognose mehr als 1 Tag voraus | `prognose Stuttgart --datum 2026-12-26` | Exit 1, Hinweis auf maximal 1 Tag | OK | `Die Prognose ist nur bis maximal 1 Tag in die Zukunft verfügbar.`; Exit 1 (scratch/qa/prog_zu_weit.log) |
| 26 | Zeitfenster mehr als 2 Tage voraus | `zeitfenster Stuttgart --von 2026-12-27 --bis 2026-12-28` | Exit 1 mit verständlicher Meldung des 2-Tage-Limits | OK (nach Fix 8f8f52f) | `Fehler: Zeitfenster sind nur bis maximal 2 Tage in der Zukunft verfügbar.` + `Nächster Schritt: Setze --bis auf höchstens 2 Tage in der Zukunft oder nutze --stunden.`; `COMMAND_EXIT_CODE="1"` (scratch/qa/zeit_zukunft.log, api_states_2day_400.json) |
| 27 | Laden ohne Treffer | `laden Heilbronn --stunden 48 --min-dauer-min 10000`; zusätzlich mit `--auch-gruen` und mit `--json` | Exit 0, klare Meldung mit Tipp, JSON `anzahl: 0` und `hinweis` | OK | `Keine Supergrün-Zeitfenster im gewählten Zeitraum.`; JSON `"anzahl": 0, "hinweis": ...` (scratch/qa/laden_leer*.log) |
| 28 | Zeitfenster mit leerem Filterergebnis | `zeitfenster Heilbronn --stunden 48 --status rot` | Exit 0, Meldung mit Filterhinweis | OK | `Keine Zeitfenster im gewählten Zeitraum. (Filter: rot)` (scratch/qa/zeit_leer.log) |
| 29 | Ungültige Filter- und Argumentwerte | `--status gelb`; `--intervall 5m`; `--ziel gelb`; `--datum 24.12.2026`; `--limit 0`; `--in-stunden -1`; `--datum` mit `--von` | Exit 2 mit erlaubten Werten/Format und nächstem Schritt, kein Traceback | OK | `Erlaubte Werte: supergruen, gruen, orange, rot.`; `COMMAND_EXIT_CODE="2"` (scratch/qa/filter_ungueltig.log, bad_*.log, prog_kombi.log) |
| 30 | Usage-Fehler mit `--json` | `stromgedacht status --json` ohne Ort; `stromgedacht quatsch --json` | Exit 2, genau ein JSON-Objekt auf stderr, stdout leer | OK | stdout 0 Byte; stderr `typ: "usage", exit_code: 2` (scratch/qa/missing_out.txt, missing_err.txt, badcmd_json.log) |
| 31 | Netzfehler durch falsche Basis-URL | `STROMGEDACHT_BASE_URL=http://127.0.0.1:9/ status Heilbronn`; derselbe Aufruf mit `--json` | Exit 3, verständliche Meldung mit nächstem Schritt, kein Traceback; JSON auf stderr | OK | `Netzwerkfehler beim Abruf der Quelle (Ortssuche): ConnectError.`; JSON `exit_code: 3` (scratch/qa/netzfehler*.log) |
| 32 | Ungültige Env-Werte | `STROMGEDACHT_BASE_URL=notaurl status Heilbronn`; `STROMGEDACHT_PLZ_BASE_URL=notaurl status Heilbronn`; `STROMGEDACHT_HEUTE=foo prognose Stuttgart` | Exit 2 mit nächstem Schritt, kein Traceback | OK | `Ungültige URL in STROMGEDACHT_BASE_URL: 'notaurl'.`; `Ungültiges STROMGEDACHT_HEUTE: 'foo'.`; Exit 2 (scratch/qa/bad_baseurl.log, bad_plzurl.log, bad_heute.log) |
| 33 | `--json` vor und nach jedem Unterbefehl im TTY | `stromgedacht --json <sub> ...` und `stromgedacht <sub> ... --json` für status, zeitfenster, laden, prognose, watch | je genau ein valides JSON-Objekt | OK | scratch/qa/json_vor.log, json_nach.log, prog_json.log, watch_json_*.log; `pytest` test_json_position bestanden |
| 34 | Non-TTY/JSON-Fehlerkanal | `stromgedacht status Heilbronn` mit Ausgabe an `cat`; `stromgedacht status Berlin --json >out 2>err` | Pipe liefert valides JSON; Fehler-JSON nur auf stderr, stdout leer | OK | Pipe JSON gültig; `json_err_out.txt` 0 Byte, stderr `typ: "nicht_gefunden", exit_code: 1` |
| 35 | Strg+C während laufendem Request | `python3 scratch/qa/test_sigint.py` | Exit 130, Abbruchmeldung, kein Traceback | OK | `rc 130`, stderr JSON `typ: "abbruch", exit_code: 130` (scratch/qa/sigint.txt) |
| 36 | State-Schreibfehler | `watch Heilbronn --state scratch/qa --reset`; `STROMGEDACHT_STATE_DIR=<datei> watch Heilbronn --reset` | Exit 2 mit Pfad-/Rechtehinweis, kein Traceback | OK | `State-Datei konnte nicht geschrieben werden...`; Exit 2 (scratch/qa/state_dir_as_file.log, state_env_as_file.log) |
| 37 | Read-only und kein POST | Quellcode und Protokoll des Fake-Servers | ausschließlich GET, niemals `POST /v1/powerConsumption/current` | OK | `follow_redirects=False`, nur `client.get`; 9 Fake-Requests alle GET; Live-Aufrufe nur GET |
| 38 | Testsuite | `scratch/venv/bin/pytest -q` | grün | OK (nach Fix 046fa35) | `119 passed` (scratch/qa/pytest.txt) |

## Zählung

- Zählung: 38/38 OK, 0 offene FAILs.

## Offene FAILs

- Keine. (zuvor 1 FAILs, behoben in 8f8f52f; Nachprüfung live: `Fehler: Zeitfenster sind nur bis maximal 2 Tage in der Zukunft verfügbar.`, Exit 1, Beleg `scratch/qa/zeit_zukunft.log`)

## Hinweise

- Mehrwort-Ortsnamen wie `Schwäbisch Hall` müssen in der Shell wie üblich in Anführungszeichen stehen (`stromgedacht status 'Schwaebisch Hall'`); so aufgelöst und geprüft.
- Zeiten wurden in Europe/Berlin als `TT.MM.JJJJ HH:MM` ausgegeben; Dauer in Minuten. Alle Live-Abfragen waren lesend.
