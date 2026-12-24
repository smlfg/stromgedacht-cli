"""Akzeptanztests: Ortsnamen, Umlaut-Tippvarianten und PLZ-Auswahl in BW."""

from __future__ import annotations

import pytest
from _support import (
    StubServer,
    fixture_acc,
    fixture_ux,
    json_response,
    parse_single_json,
    run_cli,
    workdir,
)


def _api_responder(method, path, params, record):
    if path == "/v1/now":
        return json_response({"state": 1})
    if path == "/v1/statesRelative":
        return json_response(fixture_ux("states_relative_74072.json"))
    return json_response({"message": "unerwartet"}, status=404)


def _name_server(match_name, localities):
    def respond(method, path, params, record):
        if path == "/de/Localities":
            if params.get("name", "") == match_name:
                return json_response(localities)
            return json_response([])
        return _api_responder(method, path, params, record)

    return StubServer(respond)


@pytest.mark.parametrize(
    "name,expected_name,expected_plz,fixture_name",
    [
        ("Heilbronn", "Heilbronn", "74072", "openplz_heilbronn.json"),
        ("Stuttgart", "Stuttgart", "70173", "openplz_stuttgart.json"),
    ],
)
def test_name_waehlt_niedrigste_bw_plz(
    name, expected_name, expected_plz, fixture_name
):
    localities = fixture_ux(fixture_name)
    with _name_server(expected_name, localities) as server, workdir("name") as work:
        result = run_cli(
            ["status", name, "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["plz"] == expected_plz
        assert data["ort"] == expected_name
        locality_requests = [
            req for req in server.requests if req["path"] == "/de/Localities"
        ]
        assert locality_requests
        api_requests = [
            req for req in server.requests if req["path"].startswith("/v1/")
        ]
        assert api_requests
        assert all(req["params"].get("zip") == expected_plz for req in api_requests)


@pytest.mark.parametrize(
    "eingabe,expected_name,expected_plz,fixture_name",
    [
        ("Tuebingen", "Tübingen", "72070", "openplz_tuebingen.json"),
        ("Boeblingen", "Böblingen", "71032", "openplz_boeblingen.json"),
        (
            "Schwaebisch Gmuend",
            "Schwäbisch Gmünd",
            "73072",
            "openplz_schwaebisch.json",
        ),
    ],
)
def test_umlaut_tippvariante_findet_denselben_ort(
    eingabe, expected_name, expected_plz, fixture_name
):
    localities = fixture_acc(fixture_name)
    with _name_server(expected_name, localities) as server, workdir("umlaut") as work:
        result = run_cli(
            ["status", eingabe, "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["plz"] == expected_plz
        assert data["ort"] == expected_name
        requested = [
            req["params"].get("name", "")
            for req in server.requests
            if req["path"] == "/de/Localities"
        ]
        assert expected_name in requested, requested


def test_nicht_bw_treffer_werden_ignoriert():
    localities = fixture_acc("openplz_berlin.json")[:1] + fixture_ux(
        "openplz_heilbronn.json"
    )
    with _name_server("Heilbronn", localities) as server, workdir("mixed") as work:
        result = run_cli(
            ["status", "Heilbronn", "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["plz"] == "74072"


def test_berlin_ausserhalb_bw_exit1_mit_naechstem_schritt():
    localities = fixture_acc("openplz_berlin.json")
    with _name_server("Berlin", localities) as server, workdir("berlin") as work:
        result = run_cli(
            ["status", "Berlin", "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 1
        assert result.stdout.strip() == ""
        error = parse_single_json(result.stderr)
        assert error["exit_code"] == 1
        assert "baden-württemberg" in error["fehler"].lower()
        assert error["naechster_schritt"].strip()
        assert not [r for r in server.requests if r["path"].startswith("/v1/")]


def test_unbekannter_ort_exit1():
    def respond(method, path, params, record):
        if path == "/de/Localities":
            return json_response([])
        raise AssertionError("API darf bei unbekanntem Ort nicht gefragt werden")

    with StubServer(respond) as server, workdir("unknown") as work:
        result = run_cli(
            ["status", "GibtEsNichtXYZ", "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 1
        assert result.stdout.strip() == ""
        error = parse_single_json(result.stderr)
        assert error["exit_code"] == 1
        assert "nicht gefunden" in error["fehler"].lower()
        assert error["naechster_schritt"].strip()


def test_fuenfstellige_plz_ohne_openplz():
    def respond(method, path, params, record):
        if path == "/de/Localities":
            raise AssertionError("OpenPLZ darf bei PLZ nicht aufgerufen werden")
        return _api_responder(method, path, params, record)

    with StubServer(respond) as server, workdir("plz") as work:
        result = run_cli(
            ["status", "74072", "--json"],
            server.base_url,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        data = parse_single_json(result.stdout)
        assert data["plz"] == "74072"
        assert not [r for r in server.requests if r["path"] == "/de/Localities"]


def test_menschlicher_header_im_terminal():
    with _name_server("Heilbronn", fixture_ux("openplz_heilbronn.json")) as server, workdir(
        "header"
    ) as work:
        result = run_cli(
            ["status", "Heilbronn"],
            server.base_url,
            tty=True,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 0, result.stderr
        assert "Ort: Heilbronn (PLZ 74072)" in result.stdout
