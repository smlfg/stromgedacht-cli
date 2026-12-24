"""Unit-Tests für die Prognose-Zusammenfassung gegen das Live-Fixture."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import httpx

from stromgedacht.client import ApiClient, Config
from stromgedacht.commands import run_prognose

REPO = Path(__file__).resolve().parents[2]


def test_prognose_fixture_summary_und_limit():
    payload = json.loads(
        (REPO / "tests/fixtures/ux/forecast_70173.json").read_text(encoding="utf-8")
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/forecast"
        return httpx.Response(200, json=payload)

    config = Config(
        base_url="http://fake.test",
        plz_base_url="http://fake.test",
        heute=date(2026, 12, 23),
    )
    args = SimpleNamespace(
        ort_oder_plz="70173",
        datum=None,
        von=None,
        bis=None,
        intervall="15m",
        limit="3",
    )
    with ApiClient(config, transport=httpx.MockTransport(handler)) as client:
        result = run_prognose(args, config, client)
    data = result.data
    assert data["anzahl"] == 3
    assert data["zusammenfassung"]["anzahl_viertelstunden"] == 96
    assert data["zusammenfassung"]["netzlast"]["min_mw"] == 5580.0
    assert data["zusammenfassung"]["netzlast"]["max_mw"] == 7881.0
    assert data["zusammenfassung"]["netzlast"]["avg_mw"] == 6877.3
    assert data["punkte"][0]["zeit"] == "2026-12-23T00:00:00+01:00"
    assert (
        "Zeitraum: 23.12.2026 00:00–23:45 (96 Viertelstunden)" in result.lines
    )
