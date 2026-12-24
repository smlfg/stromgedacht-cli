"""Akzeptanztests: „nicht gefunden“ in allen Formen (404, 410, 302, text/html)."""

from __future__ import annotations

import pytest
from _support import StubServer, json_response, run_cli, workdir

# Hauptabruf je Befehl (das Tool hat keinen separaten Detailabruf mit Kennung).
COMMANDS = [
    ("status", ["status", "74072"]),
    ("zeitfenster", ["zeitfenster", "74072"]),
    ("laden", ["laden", "74072"]),
    ("prognose", ["prognose", "74072"]),
    ("watch", ["watch", "74072"]),
]

# Die vier Formen, die der Dienst für eine unbekannte Kennung liefern kann.
MODES = ["404", "410", "302", "text/html"]


def _responder(mode: str):
    def respond(method, path, params, record):
        if mode == "404":
            return json_response({"message": "unbekannte Kennung"}, status=404)
        if mode == "410":
            return json_response({"message": "dauerhaft entfernt"}, status=410)
        if mode == "302":
            if path == "/":
                return (
                    200,
                    {"Content-Type": "text/html; charset=utf-8"},
                    b"<html><body><h1>StromGedacht Startseite</h1></body></html>",
                )
            return 302, {"Location": "/"}, b""
        if mode == "text/html":
            return (
                200,
                {"Content-Type": "text/html; charset=utf-8"},
                b"<html><body><h1>StromGedacht Startseite</h1>"
                b"<p>Bitte PLZ eingeben.</p></body></html>",
            )
        raise AssertionError(f"unbekannter Modus: {mode}")

    return respond


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    "command,args", COMMANDS, ids=[name for name, _ in COMMANDS]
)
def test_nicht_gefunden_formen(command, args, mode):
    with StubServer(_responder(mode)) as server, workdir("fehler") as work:
        full_args = list(args)
        if command == "watch":
            full_args += ["--state", str(work / "watch.json")]
        result = run_cli(
            full_args,
            server.base_url,
            tty=True,
            home=work / "home",
            xdg_config=work / "config",
        )
        combined = (result.stdout + "\n" + result.stderr).lower()
        assert "Traceback" not in result.stdout + result.stderr
        assert result.returncode == 1, (
            f"{command}/{mode}: Exit {result.returncode} statt 1\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
        assert "nicht gefunden" in combined, combined
        assert "nächster schritt" in combined, combined
        assert server.requests, "kein Request am Fake-Server"
