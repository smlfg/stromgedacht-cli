"""Unit-Tests für Parser, Statusabbildung, Zeiten und die Watch-Signatur."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest

from stromgedacht.client import ApiClient, Config, load_config
from stromgedacht.errors import AppError
from stromgedacht.names import candidate_names, resolve_location
from stromgedacht.statuses import empfehlung, status_name, status_object
from stromgedacht.timeutil import (
    day_bounds,
    duration_minutes,
    floor_15,
    format_dt,
    parse_iso_datetime,
)

TZ = ZoneInfo("Europe/Berlin")
REPO = __import__("pathlib").Path(__file__).resolve().parents[2]


def test_statusabbildung():
    assert status_name(-1) == "Supergrün"
    assert status_name(1) == "Grün"
    assert status_name(3) == "Orange"
    assert status_name(4) == "Rot"
    assert status_name(-99) == "Unbekannt"
    assert status_object(1) == {
        "code": 1,
        "name": "Grün",
        "beschreibung": "Normalbetrieb",
    }
    assert "E-Auto laden" in empfehlung(-1)
    assert "Normaler Stromverbrauch" in empfehlung(1)
    assert "CO₂" in empfehlung(3)
    assert "dringend" in empfehlung(4)


def test_umlaut_tippvarianten():
    assert candidate_names("Tuebingen")[:2] == ["Tuebingen", "Tübingen"]
    assert "Böblingen" in candidate_names("Boeblingen")
    assert "Schwäbisch Gmünd" in candidate_names("Schwaebisch Gmuend")
    assert candidate_names("Berlin") == ["Berlin"]
    assert "Straße" in candidate_names("Strasse")


def test_zeiten_und_formatierung():
    stamp = parse_iso_datetime("2026-12-23T09:40:59.2826061+01:00")
    assert stamp.utcoffset() == timedelta(hours=1)
    assert floor_15(stamp).isoformat() == "2026-12-23T09:30:00+01:00"
    assert format_dt(stamp) == "23.12.2026 09:40"
    start, end = day_bounds(date(2026, 12, 23))
    assert start.isoformat() == "2026-12-23T00:00:00+01:00"
    assert end.isoformat() == "2026-12-23T23:59:59+01:00"
    assert duration_minutes(
        datetime(2026, 12, 23, 22, 45, tzinfo=TZ),
        datetime(2026, 12, 24, 0, 0, tzinfo=TZ),
    ) == 75


def test_konfiguration_validierung(monkeypatch):
    for key in ("STROMGEDACHT_BASE_URL", "STROMGEDACHT_PLZ_BASE_URL", "STROMGEDACHT_HEUTE"):
        monkeypatch.delenv(key, raising=False)
    cfg = load_config()
    assert cfg.base_url == "https://api.stromgedacht.de"
    assert cfg.plz_base_url == "https://openplzapi.org"

    monkeypatch.setenv("STROMGEDACHT_BASE_URL", "http://127.0.0.1:9999")
    cfg = load_config()
    assert cfg.plz_base_url == "http://127.0.0.1:9999"

    monkeypatch.setenv("STROMGEDACHT_HEUTE", "2026-12-23")
    assert load_config().heute == date(2026, 12, 23)

    monkeypatch.setenv("STROMGEDACHT_HEUTE", "23.12.2026")
    with pytest.raises(AppError) as exc:
        load_config()
    assert exc.value.exit_code == 2
    assert "JJJJ-MM-TT" in exc.value.message

    monkeypatch.delenv("STROMGEDACHT_HEUTE", raising=False)
    monkeypatch.setenv("STROMGEDACHT_BASE_URL", "keine-url")
    with pytest.raises(AppError) as exc:
        load_config()
    assert exc.value.exit_code == 2


def _config() -> Config:
    return Config(
        base_url="http://fake.test",
        plz_base_url="http://fake.test",
        heute=date(2026, 12, 23),
    )


def test_client_get_header_und_parse():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/v1/now":
            return httpx.Response(200, json={"state": 1})
        if request.url.path == "/v1/statesRelative":
            return httpx.Response(
                200,
                json={
                    "states": [
                        {
                            "from": "2026-12-23T09:40:04.252634+01:00",
                            "to": "2026-12-23T22:45:00+01:00",
                            "state": 1,
                        }
                    ]
                },
            )
        return httpx.Response(404, json={"message": "weg"})

    transport = httpx.MockTransport(handler)
    with ApiClient(_config(), transport=transport) as client:
        assert client.now("74072") == 1
        phases = client.states_relative("74072", 0, 48)
    assert len(phases) == 1
    assert all(req.method == "GET" for req in seen)
    assert all(
        req.headers.get("user-agent")
        == "stromgedacht-cli/0.1 (+https://github.com/smlfg/stromgedacht-cli)"
        for req in seen
    )


@pytest.mark.parametrize("status", [404, 410, 302])
def test_client_nicht_gefunden_status(status):
    def handler(request: httpx.Request) -> httpx.Response:
        headers = {"Location": "/"} if status == 302 else {}
        return httpx.Response(status, headers=headers, json={"message": "weg"})

    with ApiClient(_config(), transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AppError) as exc:
            client.now("74072")
    assert exc.value.exit_code == 1
    assert "nicht gefunden" in exc.value.message.lower()


def test_client_html_statt_json_ist_nicht_gefunden():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"<html>Startseite</html>",
            headers={"Content-Type": "text/html; charset=utf-8"},
        )

    with ApiClient(_config(), transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AppError) as exc:
            client.states_relative("74072", 0, 48)
    assert exc.value.exit_code == 1
    assert "nicht gefunden" in exc.value.message.lower()


def test_client_quellhinweis_im_200_body():
    hint = "Zu viele Treffer – bitte Zeitraum einschränken."

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": hint})

    with ApiClient(_config(), transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AppError) as exc:
            client.forecast("74072", datetime(2026, 12, 23, tzinfo=TZ), datetime(2026, 12, 23, 23, 59, tzinfo=TZ))
    assert exc.value.exit_code == 3
    assert "Quelle meldet" in exc.value.message
    assert "Zu viele Treffer" in exc.value.message


def test_client_http_400_meldungen():
    def handler_zip(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"message": "No data is available for the specified zip code (10115)."},
        )

    with ApiClient(_config(), transport=httpx.MockTransport(handler_zip)) as client:
        with pytest.raises(AppError) as exc:
            client.now("10115")
    assert exc.value.exit_code == 1
    assert "Baden-Württemberg" in exc.value.message

    def handler_forecast(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={
                "message": "The forecast for the next day is available from about 18:00 German time"
            },
        )

    with ApiClient(_config(), transport=httpx.MockTransport(handler_forecast)) as client:
        with pytest.raises(AppError) as exc:
            client.forecast("74072", datetime(2026, 12, 23, tzinfo=TZ), datetime(2026, 12, 23, 23, 59, tzinfo=TZ))
    assert exc.value.exit_code == 1
    assert "18:00" in exc.value.message
    assert "heutige" in exc.value.next_step


def test_client_http_400_validation_errors_2_tage():
    def handler_states(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={
                "type": "https://tools.ietf.org/html/rfc9110#section-15.5.1",
                "title": "One or more validation errors occurred.",
                "status": 400,
                "errors": {
                    "to": [
                        "The provided field to must be no more than 2 days "
                        "in the future (2026-12-26T23:59:59+01:00)."
                    ]
                },
            },
        )

    with ApiClient(_config(), transport=httpx.MockTransport(handler_states)) as client:
        with pytest.raises(AppError) as exc:
            client.states(
                "70173",
                datetime(2026, 12, 27, 0, 0, tzinfo=TZ),
                datetime(2026, 12, 28, 23, 59, tzinfo=TZ),
            )
    assert exc.value.exit_code == 1
    assert "2 Tage" in exc.value.message
    assert "--bis" in exc.value.next_step
    assert "One or more validation" not in exc.value.message


def test_pytest_sammelt_nur_tests():
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert 'testpaths = ["tests"]' in text


def test_ortsauflösung_mit_mock():
    tuebingen = json.loads(
        (REPO / "tests/fixtures/acceptance/openplz_tuebingen.json").read_text(encoding="utf-8")
    )
    berlin = json.loads(
        (REPO / "tests/fixtures/acceptance/openplz_berlin.json").read_text(encoding="utf-8")
    )

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.params.get("name", "")
        if name == "Tübingen":
            return httpx.Response(200, json=tuebingen)
        if name == "Berlin":
            return httpx.Response(200, json=berlin)
        return httpx.Response(200, json=[])

    with ApiClient(_config(), transport=httpx.MockTransport(handler)) as client:
        loc = resolve_location(client, "Tuebingen")
        assert loc.name == "Tübingen" and loc.plz == "72070"
        direct = resolve_location(client, "74072")
        assert direct.plz == "74072" and direct.direct
        with pytest.raises(AppError) as exc:
            resolve_location(client, "Berlin")
    assert exc.value.exit_code == 1
    assert "Baden-Württemberg" in exc.value.message

