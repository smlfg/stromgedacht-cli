"""Kommandozeileneinstieg für stromgedacht."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .client import ApiClient, load_config
from .commands import (
    CommandResult,
    run_laden,
    run_prognose,
    run_status,
    run_watch,
    run_zeitfenster,
)
from .errors import AppError, abort_error, error_payload, usage_error


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise usage_error(message, "Prüfe die Argumente mit --help.")


def _add_json_option(parser: argparse.ArgumentParser, suppressed: bool = False) -> None:
    kwargs = {
        "action": "store_true",
        "help": "JSON-Objekt ausgeben (auch im Terminal)",
    }
    if suppressed:
        kwargs["default"] = argparse.SUPPRESS
    parser.add_argument("--json", **kwargs)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="stromgedacht",
        description=(
            "Live-Netzstatus, Zeitfenster und 15-Minuten-Prognose von "
            "StromGedacht (TransnetBW, Baden-Württemberg) im Terminal. "
            "Read-only, ohne Login."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    _add_json_option(parser)
    sub = parser.add_subparsers(dest="command")

    status = sub.add_parser(
        "status",
        help="Aktuellen oder zukünftigen Netzstatus anzeigen",
        description="Zeigt Ampelstatus, Handlungsempfehlung und nächsten Statuswechsel.",
    )
    status.add_argument("ort_oder_plz", metavar="ORT_ODER_PLZ")
    status.add_argument("--in-stunden", dest="in_stunden", default="0", metavar="N")
    _add_json_option(status, suppressed=True)

    zeitfenster = sub.add_parser(
        "zeitfenster",
        help="Geplante Netzstatus-Zeitfenster anzeigen",
        description="Listet geplante Zeitfenster (Supergrün, Grün, Orange, Rot).",
    )
    zeitfenster.add_argument("ort_oder_plz", metavar="ORT_ODER_PLZ")
    zeitfenster.add_argument("--stunden", default="48", metavar="N")
    zeitfenster.add_argument("--vergangenheit", default="0", metavar="N")
    zeitfenster.add_argument("--von", default=None, metavar="JJJJ-MM-TT")
    zeitfenster.add_argument("--bis", default=None, metavar="JJJJ-MM-TT")
    zeitfenster.add_argument("--status", default=None)
    zeitfenster.add_argument("--limit", default="20", metavar="N")
    _add_json_option(zeitfenster, suppressed=True)

    laden = sub.add_parser(
        "laden",
        help="Beste Zeitfenster zum Laden/Verbrauchen finden",
        description=(
            "Findet die besten Supergrün-Zeitfenster für E-Auto, Waschmaschine "
            "oder Wärmepumpe, optional auch Grün."
        ),
    )
    laden.add_argument("ort_oder_plz", metavar="ORT_ODER_PLZ")
    laden.add_argument("--stunden", default="48", metavar="N")
    laden.add_argument("--von", default=None, metavar="JJJJ-MM-TT")
    laden.add_argument("--bis", default=None, metavar="JJJJ-MM-TT")
    laden.add_argument("--min-dauer-min", dest="min_dauer_min", default="0", metavar="M")
    laden.add_argument("--auch-gruen", dest="auch_gruen", action="store_true")
    laden.add_argument("--limit", default="10", metavar="N")
    _add_json_option(laden, suppressed=True)

    prognose = sub.add_parser(
        "prognose",
        help="15-Minuten-Prognose anzeigen",
        description=(
            "Zeigt Netzlast, Erneuerbare, Residuallast und Supergrün-Schwelle "
            "in MW samt Zusammenfassung."
        ),
    )
    prognose.add_argument("ort_oder_plz", metavar="ORT_ODER_PLZ")
    prognose.add_argument("--datum", default=None, metavar="JJJJ-MM-TT")
    prognose.add_argument("--von", default=None, metavar="ISO")
    prognose.add_argument("--bis", default=None, metavar="ISO")
    prognose.add_argument("--intervall", default="15m", metavar="15m|1h")
    prognose.add_argument("--limit", default=None, metavar="N")
    _add_json_option(prognose, suppressed=True)

    watch = sub.add_parser(
        "watch",
        help="Statuswechsel und neue Zeitfenster überwachen",
        description=(
            "Speichert eine stabile Signatur und meldet Statuswechsel sowie "
            "neue Supergrün-, Orange- oder Rot-Fenster."
        ),
    )
    watch.add_argument("ort_oder_plz", metavar="ORT_ODER_PLZ")
    watch.add_argument("--stunden", default="48", metavar="N")
    watch.add_argument("--ziel", default=None, metavar="supergruen|orange|rot")
    watch.add_argument("--state", default=None, metavar="PFAD")
    watch.add_argument("--reset", action="store_true")
    _add_json_option(watch, suppressed=True)

    return parser


def _emit(result: CommandResult, json_mode: bool) -> None:
    if json_mode:
        sys.stdout.write(json.dumps(result.data, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write("\n".join(result.lines) + "\n")
    sys.stdout.flush()


def _fail(err: AppError, json_mode: bool) -> int:
    if json_mode:
        sys.stderr.write(json.dumps(error_payload(err), ensure_ascii=False) + "\n")
    else:
        sys.stderr.write(f"Fehler: {err.message}\n")
        if err.next_step:
            sys.stderr.write(f"Nächster Schritt: {err.next_step}\n")
    sys.stderr.flush()
    return err.exit_code


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    json_requested = "--json" in args_list
    parser = build_parser()

    def json_mode_for(args_obj=None) -> bool:
        requested = json_requested or bool(getattr(args_obj, "json", False))
        return requested or not sys.stdout.isatty()

    try:
        try:
            args = parser.parse_args(args_list)
        except SystemExit as exc:
            code = exc.code
            if code is None:
                return 0
            if isinstance(code, int):
                return code
            return 1
        except AppError as err:
            return _fail(err, json_mode_for())

        if not getattr(args, "command", None):
            return _fail(
                usage_error(
                    "Kein Unterkommando angegeben.",
                    "Verwende eines der Unterkommandos: status, zeitfenster, "
                    "laden, prognose, watch (siehe --help).",
                ),
                json_mode_for(args),
            )

        json_mode = json_mode_for(args)
        try:
            config = load_config()
            with ApiClient(config) as client:
                if args.command == "status":
                    result = run_status(args, config, client)
                elif args.command == "zeitfenster":
                    result = run_zeitfenster(args, config, client)
                elif args.command == "laden":
                    result = run_laden(args, config, client)
                elif args.command == "prognose":
                    result = run_prognose(args, config, client)
                elif args.command == "watch":
                    result = run_watch(args, config, client)
                else:
                    raise usage_error(
                        f"Unbekanntes Unterkommando: {args.command!r}.",
                        "Verwende status, zeitfenster, laden, prognose oder watch.",
                    )
            _emit(result, json_mode)
            return 0
        except AppError as err:
            return _fail(err, json_mode)
        except KeyboardInterrupt:
            return _fail(abort_error("Abbruch durch Strg+C."), json_mode)
        except EOFError:
            return _fail(abort_error("Eingabe abgebrochen (EOF)."), json_mode)
        except BrokenPipeError:
            return 0
    except KeyboardInterrupt:
        return _fail(abort_error("Abbruch durch Strg+C."), json_mode_for())
    except EOFError:
        return _fail(abort_error("Eingabe abgebrochen (EOF)."), json_mode_for())
    except BrokenPipeError:
        return 0
