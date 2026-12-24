"""Unit-Tests für den Fehlervertrag und --help/--version."""

from __future__ import annotations

import json

from stromgedacht.cli import main
from stromgedacht.errors import AppError, abort_error, error_payload, not_found_error


def test_error_payload_enthaelt_naechsten_schritt():
    err = not_found_error("Ressource nicht gefunden (HTTP 404).")
    payload = error_payload(err)
    assert payload["exit_code"] == 1
    assert payload["typ"] == "nicht_gefunden"
    assert "nicht gefunden" in payload["fehler"].lower()
    assert "nächster schritt" in payload["fehler"].lower()
    assert payload["naechster_schritt"]


def test_abort_exit_code_130():
    payload = error_payload(abort_error())
    assert payload["exit_code"] == 130
    assert payload["typ"] == "abbruch"


def test_help_und_version_exit0(capsys):
    assert main(["--version"]) == 0
    out = capsys.readouterr()
    assert "stromgedacht 0.1.0" in out.out
    assert main(["--help"]) == 0
    out = capsys.readouterr()
    assert "usage:" in out.out.lower()
    for sub in ("status", "zeitfenster", "laden", "prognose", "watch"):
        assert main([sub, "--help"]) == 0
        capsys.readouterr()


def test_json_usage_fehler_nur_stderr(capsys):
    code = main(["--json", "zeitfenster", "74072", "--status", "gelb"])
    assert code == 2
    out = capsys.readouterr()
    assert out.out == ""
    payload = json.loads(out.err)
    assert payload["exit_code"] == 2
    assert payload["typ"] == "usage"
    for allowed in ("supergruen", "gruen", "orange", "rot"):
        assert allowed in payload["fehler"].lower()
    assert "anzahl" not in payload["fehler"].lower()
