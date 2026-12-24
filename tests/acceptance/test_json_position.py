"""Akzeptanztests: --json vor und nach jedem Unterkommando, auch im TTY."""

from __future__ import annotations

import pytest
from _support import (
    StubServer,
    json_response,
    parse_single_json,
    run_cli,
    ux_fake_server,
    workdir,
)

COMMANDS = [
    ("status", ["status", "Heilbronn"]),
    ("zeitfenster", ["zeitfenster", "Heilbronn", "--stunden", "48"]),
    ("laden", ["laden", "Stuttgart", "--stunden", "48", "--min-dauer-min", "45"]),
    ("prognose", ["prognose", "Stuttgart", "--limit", "3"]),
    ("watch", ["watch", "Heilbronn", "--stunden", "48"]),
]

POSITIONS = ["vor", "nach"]


@pytest.mark.parametrize("position", POSITIONS)
@pytest.mark.parametrize(
    "command,args", COMMANDS, ids=[name for name, _ in COMMANDS]
)
def test_json_position_im_tty(command, args, position):
    with ux_fake_server() as server, workdir("json-pos") as work:
        base_args = list(args)
        if command == "watch":
            base_args += ["--state", str(work / "watch.json")]
        if position == "vor":
            full_args = ["--json", *base_args]
        else:
            full_args = [*base_args, "--json"]
        result = run_cli(
            full_args,
            server.base_url,
            tty=True,
            home=work / "home",
            xdg_config=work / "config",
        )
        combined = result.stdout + "\n" + result.stderr
        assert "Traceback" not in combined, combined
        assert result.returncode == 0, (
            f"{command} ({position}): Exit {result.returncode}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
        data = parse_single_json(result.stdout)
        assert isinstance(data, dict)


@pytest.mark.parametrize("position", POSITIONS)
def test_json_fehler_auf_stderr(position):
    def respond(method, path, params, record):
        return json_response({"message": "unbekannt"}, status=404)

    with StubServer(respond) as server, workdir("json-err") as work:
        args = ["status", "74072"]
        full_args = (
            ["--json", *args] if position == "vor" else [*args, "--json"]
        )
        result = run_cli(
            full_args,
            server.base_url,
            tty=True,
            home=work / "home",
            xdg_config=work / "config",
        )
        assert result.returncode == 1
        assert result.stdout.strip() == "", result.stdout
        error = parse_single_json(result.stderr)
        assert error["exit_code"] == 1
        assert "nicht gefunden" in error["fehler"].lower()
        assert "nächster schritt" in error["fehler"].lower()
        assert error["naechster_schritt"].strip()
