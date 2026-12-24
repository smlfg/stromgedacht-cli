"""Akzeptanztests: clientseitige Filter vor --limit über mindestens zwei Seiten."""

from __future__ import annotations

import json

from _support import (
    StubServer,
    fixture_acc,
    fixture_ux,
    json_response,
    parse_single_json,
    run_cli,
    workdir,
)


def _states_responder(method, path, params, record):
    if path != "/v1/states":
        return json_response({"message": "unerwarteter Pfad"}, status=404)
    start = params.get("from", "")
    if start.startswith("2026-12-23"):
        page = fixture_acc("states_page1_74072.json")
    elif start.startswith("2026-12-24"):
        page = fixture_acc("states_page2_74072.json")
    else:
        return json_response({"states": []})
    return json_response(page)


def _requested_days(server):
    days = set()
    for req in server.requests:
        if req["path"] == "/v1/states":
            start = req["params"].get("from", "")
            if len(start) >= 10:
                days.add(start[:10])
    return days


def test_zeitfenster_status_filter_vor_limit_ueber_zwei_seiten():
    with StubServer(_states_responder) as server, workdir("filter") as work:
        result = run_cli(
            [
                "zeitfenster",
                "74072",
                "--von",
                "2026-12-23",
                "--bis",
                "2026-12-24",
                "--status",
                "supergruen",
                "--limit",
                "3",
                "--json",
            ],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["anzahl"] == 3
        assert len(data["fenster"]) == 3
        for window in data["fenster"]:
            assert window["state"] == -1
            assert "supergrün" in window["status"].lower()
        assert _requested_days(server) == {"2026-12-23", "2026-12-24"}


def test_zeitfenster_ohne_filter_limit_ueber_zwei_seiten_eindeutig():
    with StubServer(_states_responder) as server, workdir("filter") as work:
        result = run_cli(
            [
                "zeitfenster",
                "74072",
                "--von",
                "2026-12-23",
                "--bis",
                "2026-12-24",
                "--limit",
                "5",
                "--json",
            ],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["anzahl"] == 5
        keys = {
            (window["von"], window["bis"], window["state"])
            for window in data["fenster"]
        }
        assert len(keys) == 5
        assert _requested_days(server) == {"2026-12-23", "2026-12-24"}


def test_laden_mindestdauer_filter_vor_limit_ueber_zwei_seiten():
    with StubServer(_states_responder) as server, workdir("filter") as work:
        result = run_cli(
            [
                "laden",
                "74072",
                "--von",
                "2026-12-23",
                "--bis",
                "2026-12-24",
                "--min-dauer-min",
                "60",
                "--limit",
                "2",
                "--json",
            ],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["anzahl"] == 2
        assert len(data["fenster"]) == 2
        for window in data["fenster"]:
            assert window["state"] == -1
            assert window["dauer_min"] >= 60
        assert _requested_days(server) == {"2026-12-23", "2026-12-24"}


def test_laden_auch_gruen_filter_vor_limit_ueber_zwei_seiten():
    with StubServer(_states_responder) as server, workdir("filter") as work:
        result = run_cli(
            [
                "laden",
                "74072",
                "--von",
                "2026-12-23",
                "--bis",
                "2026-12-24",
                "--auch-gruen",
                "--limit",
                "4",
                "--json",
            ],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["anzahl"] == 4
        states = [window["state"] for window in data["fenster"]]
        assert states == [1, -1, -1, 1]
        assert _requested_days(server) == {"2026-12-23", "2026-12-24"}


def test_prognose_datum_filter_vor_limit():
    base = fixture_ux("forecast_70173.json")

    def shifted(day_delta: int):
        points = []
        for key in ("load", "renewableEnergy", "residualLoad", "superGreenThreshold"):
            series = []
            for point in base[key]:
                hour_shift = 24 * day_delta
                stamp = point["dateTime"].replace("Z", "+00:00")
                from datetime import datetime, timedelta, timezone

                dt = datetime.fromisoformat(stamp) + timedelta(hours=hour_shift)
                series.append(
                    {
                        "dateTime": dt.astimezone(timezone.utc).strftime(
                            "%Y-%m-%dT%H:%M:%SZ"
                        ),
                        "value": point["value"] + (1000.0 if day_delta else 0.0),
                    }
                )
            points.append(series)
        return dict(zip(("load", "renewableEnergy", "residualLoad", "superGreenThreshold"), points))

    import copy

    payload = copy.deepcopy(base)
    for key in payload:
        prev = shifted(-1)
        nxt = shifted(1)
        payload[key] = prev[key] + base[key] + nxt[key]

    def respond(method, path, params, record):
        if path == "/v1/forecast":
            return json_response(payload)
        return json_response({"message": "unerwarteter Pfad"}, status=404)

    with StubServer(respond) as server, workdir("filter") as work:
        result = run_cli(
            ["prognose", "74072", "--datum", "2026-12-23", "--limit", "3", "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["anzahl"] == 3
        assert len(data["punkte"]) == 3
        for point in data["punkte"]:
            assert point["zeit"].startswith("2026-12-23T")
        assert data["zusammenfassung"]["anzahl_viertelstunden"] == 96
