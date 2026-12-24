"""Unit-Test: Watch-Signatur ohne volatile Zeitstempel."""

from __future__ import annotations

import json
from datetime import datetime

from stromgedacht.client import Phase
from stromgedacht.commands import _build_signature


def test_watch_signatur_ohne_volatile_zeitstempel():
    phases_a = [
        Phase(
            datetime.fromisoformat("2026-12-23T09:40:04.252634+01:00"),
            datetime.fromisoformat("2026-12-23T22:45:00+01:00"),
            1,
        ),
        Phase(
            datetime.fromisoformat("2026-12-23T22:45:00+01:00"),
            datetime.fromisoformat("2026-12-24T00:00:00+01:00"),
            -1,
        ),
        Phase(
            datetime.fromisoformat("2026-12-24T00:00:00+01:00"),
            datetime.fromisoformat("2026-12-25T09:40:04.252634+01:00"),
            1,
        ),
    ]
    phases_b = [
        Phase(
            datetime.fromisoformat("2026-12-23T10:02:11.999999+01:00"),
            datetime.fromisoformat("2026-12-23T22:45:00+01:00"),
            1,
        ),
        phases_a[1],
        Phase(
            datetime.fromisoformat("2026-12-24T00:00:00+01:00"),
            datetime.fromisoformat("2026-12-25T10:02:11.999999+01:00"),
            1,
        ),
    ]
    sig_a = _build_signature("74072", 1, phases_a)
    sig_b = _build_signature("74072", 1, phases_b)
    assert sig_a == sig_b
    assert sig_a["phasen"][-1] == {"state": 1, "bis": None}
    assert sig_a["phasen"][0]["bis"] == "2026-12-23T22:45:00+01:00"
    canonical_a = json.dumps(sig_a, sort_keys=True, separators=(",", ":"))
    canonical_b = json.dumps(sig_b, sort_keys=True, separators=(",", ":"))
    assert canonical_a == canonical_b
    assert "09:40" not in canonical_a and "10:02" not in canonical_a
