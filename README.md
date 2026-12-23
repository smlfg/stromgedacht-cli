# stromgedacht-cli

Live-Netzstatus, Supergruen-Zeitfenster und 15-Minuten-Prognose von StromGedacht (TransnetBW, Baden-Wuerttemberg) fuer das Terminal. Read-only, ohne Login, mit Ortsnamen statt IDs.

## Schnellstart

```bash
pipx install git+https://github.com/smlfg/stromgedacht-cli
stromgedacht status Heilbronn
stromgedacht laden Stuttgart --stunden 48 --min-dauer-min 45
stromgedacht zeitfenster Heilbronn --stunden 48 --status supergruen
stromgedacht prognose Stuttgart --limit 3
```

Weitere Befehle: `watch`, `--json` fuer maschinenlesbare Ausgaben, `--help` je Befehl.

## Entwicklung

Die UX-Spec liegt in `docs/UX.md` (aus der Vorlage in `scratch/ref/UX-template.md`). Das UX-Gate wird mit folgenden Befehlen geprueft:

```bash
python3 tests/harness/ux_check.py . --spec-only
python3 tests/harness/ux_check.py .
python3 tests/harness/ux_session.py .
```

Regeln und Workflow: `scratch/ref/AGENTS.md`, `scratch/ref/WORKFLOW.md`.
