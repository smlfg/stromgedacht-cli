"""Umsetzung der Unterkommandos."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .client import ApiClient, Config, Location, Phase, load_config
from .errors import not_found_error, source_error, usage_error
from .names import resolve_location
from .statuses import (
    STATUS_FILTERS,
    WATCH_TARGETS,
    empfehlung,
    status_name,
    status_object,
)
from .timeutil import (
    TZ,
    add_days,
    day_bounds,
    duration_minutes,
    floor_15,
    format_dt,
    parse_date_strict,
    parse_iso_local,
    to_local,
)


@dataclass
class CommandResult:
    data: dict
    lines: list[str]


@dataclass
class Window:
    von: datetime
    bis: datetime
    state: int

    @property
    def dauer_min(self) -> int:
        return duration_minutes(self.von, self.bis)

    def to_dict(self) -> dict:
        return {
            "von": self.von.isoformat(),
            "bis": self.bis.isoformat(),
            "dauer_min": self.dauer_min,
            "state": self.state,
            "status": status_name(self.state),
        }

    def line(self, index: int) -> str:
        return (
            f"{index}) {format_dt(self.von)}–{format_dt(self.bis)} "
            f"({self.dauer_min} min) {status_name(self.state)}"
        )


def _ort_line(location: Location) -> str:
    return f"Ort: {location.display}"


def _parse_int(value, option: str, minimum: int) -> int:
    text = str(value).strip()
    try:
        number = int(text, 10)
    except (TypeError, ValueError):
        raise usage_error(
            f"Ungültiger Wert für {option}: {value!r}. "
            f"Erwartet wird eine ganze Zahl >= {minimum}.",
            f"Verwende eine ganze Zahl, z. B. {option} {max(minimum, 1)}.",
        )
    if number < minimum:
        raise usage_error(
            f"Ungültiger Wert für {option}: {number}. "
            f"Erwartet wird eine ganze Zahl >= {minimum}.",
            f"Verwende eine ganze Zahl >= {minimum}.",
        )
    return number


def _parse_date_arg(value: str, option: str) -> date:
    try:
        return parse_date_strict(value)
    except (ValueError, TypeError):
        raise usage_error(
            f"Ungültiges Datum für {option}: {value!r}. "
            "Erwartet wird JJJJ-MM-TT (z. B. 2026-12-23).",
            f"Verwende das Format JJJJ-MM-TT, z. B. {option} 2026-12-23.",
        )


def _parse_iso_arg(value: str, option: str, *, end_of_day: bool = False) -> datetime:
    text = str(value).strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            day = parse_date_strict(text)
        except ValueError:
            day = None
        if day is not None:
            start, end = day_bounds(day)
            return end if end_of_day else start
    try:
        return parse_iso_local(text)
    except (ValueError, TypeError):
        raise usage_error(
            f"Ungültiger Zeitpunkt für {option}: {value!r}. "
            "Erwartet wird ISO 8601 (z. B. 2026-12-23T06:00:00+01:00) "
            "oder JJJJ-MM-TT.",
            f"Verwende ISO 8601 oder JJJJ-MM-TT, z. B. "
            f"{option} 2026-12-23T06:00:00+01:00.",
        )


def _parse_status_filter(value: str) -> tuple[int, str]:
    key = str(value).strip().lower()
    if key not in STATUS_FILTERS:
        raise usage_error(
            f"Ungültiger Wert für --status: {value!r}. "
            "Erlaubte Werte: supergruen, gruen, orange, rot.",
            "Verwende --status supergruen, gruen, orange oder rot.",
        )
    return STATUS_FILTERS[key], key


def _parse_target(value: str) -> tuple[int, str]:
    key = str(value).strip().lower()
    if key not in WATCH_TARGETS:
        raise usage_error(
            f"Ungültiger Wert für --ziel: {value!r}. "
            "Erlaubte Werte: supergruen, orange, rot.",
            "Verwende --ziel supergruen, orange oder rot.",
        )
    return WATCH_TARGETS[key], key


def _next_wechsel(phases: list[Phase], in_stunden: int) -> tuple[Phase, Phase] | None:
    if not phases:
        return None
    base = phases[0].from_dt
    target = base + timedelta(hours=in_stunden)
    index = None
    for i, phase in enumerate(phases):
        if phase.from_dt <= target < phase.to_dt:
            index = i
            break
    if index is None:
        for phase in phases:
            if phase.from_dt > target:
                return None, phase
        return None
    for j in range(index + 1, len(phases)):
        if phases[j].state != phases[index].state:
            return phases[j], phases[j]
    return None


def run_status(args, config: Config, client: ApiClient) -> CommandResult:
    in_stunden = _parse_int(args.in_stunden, "--in-stunden", 0)
    location = resolve_location(client, args.ort_oder_plz)
    state = client.now(location.plz, in_stunden)
    phases = client.states_relative(location.plz, 0, max(in_stunden, 1))

    next_json = None
    next_line = "Nächster Wechsel: keiner im Zeitraum"
    found = _next_wechsel(phases, in_stunden)
    if found is not None:
        previous, nxt = found
        if previous is None:
            # target liegt vor der ersten Phase: Wechsel zur ersten Phase
            next_json = {
                "zeit": nxt.from_dt.isoformat(),
                "status": {"code": nxt.state, "name": status_name(nxt.state)},
                "bis": nxt.to_dt.isoformat(),
            }
            next_line = (
                f"Nächster Wechsel: {format_dt(nxt.from_dt)} auf "
                f"{status_name(nxt.state)} (bis {format_dt(nxt.to_dt)})"
            )
        else:
            next_json = {
                "zeit": nxt.from_dt.isoformat(),
                "status": {"code": nxt.state, "name": status_name(nxt.state)},
                "bis": nxt.to_dt.isoformat(),
            }
            next_line = (
                f"Nächster Wechsel: {format_dt(nxt.from_dt)} auf "
                f"{status_name(nxt.state)} (bis {format_dt(nxt.to_dt)})"
            )

    info = status_object(state)
    data = {
        "ort": location.name,
        "plz": location.plz,
        "status": info,
        "empfehlung": empfehlung(state),
        "naechster_wechsel": next_json,
        "in_stunden": in_stunden,
    }
    lines = [
        _ort_line(location),
        f"Netzstatus: {info['name']} ({info['beschreibung']})",
        f"Empfehlung: {empfehlung(state)}",
        next_line,
    ]
    return CommandResult(data=data, lines=lines)


