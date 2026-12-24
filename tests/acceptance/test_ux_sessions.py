"""Akzeptanztests: jede UX-Sitzung aus docs/UX.md gegen den Fake-Server."""

from __future__ import annotations

import shlex

import pytest
from _support import REPO, run_cli, ux_fake_server, workdir
from ux_spec import parse

SPEC = parse(REPO / "docs" / "UX.md")


def _blocks(session):
    blocks = []
    current = None
    for step in session.steps:
        if step.kind == "command":
            text = step.text.strip()
            if text.startswith(("pipx install", "pip install")):
                current = None
                continue
            current = {"command": text, "expect": [], "exit": 0}
            blocks.append(current)
        elif current is not None and step.kind == "expect":
            current["expect"].append(step.text)
        elif current is not None and step.kind == "exit":
            current["exit"] = int(step.text.split()[-1])
    return blocks


@pytest.mark.parametrize(
    "session", SPEC.sessions, ids=[s.title for s in SPEC.sessions]
)
def test_ux_session(session):
    blocks = _blocks(session)
    assert blocks, f"Sitzung {session.title!r} hat keinen ausführbaren Befehl"
    with workdir("ux-session") as work, ux_fake_server() as server:
        for block in blocks:
            args = shlex.split(block["command"])
            assert args and args[0] == "stromgedacht", block["command"]
            result = run_cli(
                args[1:],
                server.base_url,
                tty=True,
                home=work / "home",
                xdg_config=work / "config",
            )
            combined = result.stdout + "\n" + result.stderr
            assert "Traceback" not in combined, combined
            assert result.returncode == block["exit"], (
                f"{block['command']}: Exit {result.returncode} != {block['exit']}\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )
            for expected in block["expect"]:
                assert expected in result.stdout, (
                    f"{block['command']}: erwartete Zeile fehlt: {expected!r}\n"
                    f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
                )
        assert server.requests, "kein Request am Fake-Server angekommen"
