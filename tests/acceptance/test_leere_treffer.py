"""Akzeptanztests: echte leere Treffer, Quellhinweise und ungültige Filterwerte."""

from __future__ import annotations

import json

import pytest
from _support import (
    StubServer,
    json_response,
    parse_single_json,
    run_cli,
    workdir,
)

HINT = "Zu viele Treffer – bitte Zeitraum einschränken."


def _empty_responder(method, path, params, record):
    if path == "/v1/now":
        return json_response({"state": 1})
    if path in ("/v1/statesRelative", "/v1/states"):
        return json_response({"states": []})
    if path == "/v1/forecast":
        return json_response(
            {
                "load": [],
                "renewableEnergy": [],
                "residualLoad": [],
                "superGreenThreshold": [],
            }
        )
    return json_response({"message": "unerwartet"}, status=404)


def _hint_responder(method, path, params, record):
    if path == "/v1/now":
        return json_response({"state": 1})
    if path in ("/v1/statesRelative", "/v1/states"):
        return json_response({"message": HINT})
    if path == "/v1/forecast":
        return json_response({"hinweis": HINT})
    return json_response({"message": "unerwartet"}, status=404)


def _command_args(command, work):
    if command == "status":
        return ["status", "74072"]
    if command == "zeitfenster":
        return ["zeitfenster", "74072"]
    if command == "laden":
        return ["laden", "74072"]
    if command == "prognose":
        return ["prognose", "74072"]
    if command == "watch":
        return ["watch", "74072", "--state", str(work / "watch.json")]
    raise AssertionError(command)


LIST_COMMANDS = ["zeitfenster", "laden", "prognose", "watch"]


@pytest.mark.parametrize("command", LIST_COMMANDS)
def test_echte_leere_antwort_ist_anzahl_null(command):
    with StubServer(_empty_responder) as server, workdir("leer") as work:
        result = run_cli(
            [*_command_args(command, work), "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, (
            f"{command}: Exit {result.returncode}\n{result.stderr}"
        )
        data = parse_single_json(result.stdout)
        assert data["anzahl"] == 0
        if command == "watch":
            assert data["geaendert"] is False


@pytest.mark.parametrize("command", LIST_COMMANDS)
def test_quellhinweis_im_200_body_ist_fehler(command):
    with StubServer(_hint_responder) as server, workdir("hinweis") as work:
        result = run_cli(
            [*_command_args(command, work), "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        combined = result.stdout + "\n" + result.stderr
        assert result.returncode != 0, combined
        assert result.stdout.strip() == "", result.stdout
        error = parse_single_json(result.stderr)
        assert error["exit_code"] == result.returncode
        assert "zu viele treffer" in error["fehler"].lower()
        assert error["naechster_schritt"].strip()
        assert '"anzahl": 0' not in combined
        assert "keine neuen" not in combined.lower()
        assert "Traceback" not in combined


def test_watch_quellhinweis_text_keine_neuen_meldung():
    with StubServer(_hint_responder) as server, workdir("hinweis-text") as work:
        result = run_cli(
            [
                "watch",
                "74072",
                "--state",
                str(work / "watch.json"),
            ],
            server.base_url,
            tty=True,
            home=work / "home",
            xdg_config=work / "config",
        )
        combined = (result.stdout + "\n" + result.stderr).lower()
        assert result.returncode != 0
        assert "keine neuen" not in combined
        assert "nächster schritt" in combined
        assert "traceback" not in combined


@pytest.mark.parametrize("position", ["vor", "nach"])
def test_ungueltiger_status_filter_ist_exit2(position):
    def respond(method, path, params, record):
        raise AssertionError("Es darf kein Request gesendet werden")

    with StubServer(respond) as server, workdir("enum") as work:
        base = ["zeitfenster", "74072", "--status", "gelb"]
        args = ["--json", *base] if position == "vor" else [*base, "--json"]
        result = run_cli(
            args,
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 2
        assert result.stdout.strip() == ""
        error = parse_single_json(result.stderr)
        assert error["exit_code"] == 2
        message = error["fehler"].lower()
        for allowed in ("supergruen", "gruen", "orange", "rot"):
            assert allowed in message
        assert "anzahl" not in message
        assert not server.requests


def test_ungueltiges_datum_ist_exit2():
    def respond(method, path, params, record):
        raise AssertionError("Es darf kein Request gesendet werden")

    with StubServer(respond) as server, workdir("datum") as work:
        result = run_cli(
            ["zeitfenster", "74072", "--von", "23.12.2026", "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 2
        assert result.stdout.strip() == ""
        error = parse_single_json(result.stderr)
        assert error["exit_code"] == 2
        assert "jjjj-mm-tt" in error["fehler"].lower()
        assert not server.requests


def test_ungueltiges_intervall_ist_exit2():
    def respond(method, path, params, record):
        raise AssertionError("Es darf kein Request gesendet werden")

    with StubServer(respond) as server, workdir("intervall") as work:
        result = run_cli(
            ["prognose", "74072", "--intervall", "5m", "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 2
        assert result.stdout.strip() == ""
        error = parse_single_json(result.stderr)
        assert error["exit_code"] == 2
        assert "15m" in error["fehler"] and "1h" in error["fehler"]
        assert not server.requests
