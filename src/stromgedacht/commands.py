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


def _relative_zeitraum(phases: list[Phase], stunden: int) -> tuple[datetime, datetime]:
    if phases:
        return phases[0].from_dt, phases[-1].to_dt
    now = datetime.now(TZ)
    return now, now + timedelta(hours=stunden)


def _fetch_relative(
    client: ApiClient,
    plz: str,
    hours_past: int,
    hours_future: int,
    predicate,
    limit: int,
) -> tuple[list[Window], tuple[datetime, datetime]]:
    phases = client.states_relative(plz, hours_past, hours_future)
    zeitraum = _relative_zeitraum(phases, hours_future)
    windows: list[Window] = []
    for phase in phases:
        window = Window(phase.from_dt, phase.to_dt, phase.state)
        if predicate(window):
            windows.append(window)
            if len(windows) >= limit:
                break
    return windows, zeitraum


def _fetch_by_days(
    client: ApiClient,
    plz: str,
    start_day: date,
    end_day: date,
    predicate,
    limit: int,
) -> tuple[list[Window], tuple[datetime, datetime]]:
    if end_day < start_day:
        raise usage_error(
            "--bis darf nicht vor --von liegen.",
            "Wähle ein --bis-Datum, das am oder nach --von liegt.",
        )
    z_von, _ = day_bounds(start_day)
    _, z_bis = day_bounds(end_day)
    windows: list[Window] = []
    day = start_day
    while day <= end_day and len(windows) < limit:
        start_dt, end_dt = day_bounds(day)
        phases = client.states(plz, start_dt, end_dt)
        for phase in phases:
            window = Window(phase.from_dt, phase.to_dt, phase.state)
            if predicate(window):
                windows.append(window)
                if len(windows) >= limit:
                    break
        day = add_days(day, 1)
    return windows, (z_von, z_bis)


def _fetch_windows(
    client: ApiClient,
    location: Location,
    config: Config,
    *,
    stunden: int,
    vergangenheit: int,
    von_date: date | None,
    bis_date: date | None,
    predicate,
    limit: int,
) -> tuple[list[Window], tuple[datetime, datetime]]:
    if von_date is not None or bis_date is not None:
        start_day = von_date or config.heute
        end_day = bis_date or start_day
        return _fetch_by_days(client, location.plz, start_day, end_day, predicate, limit)
    return _fetch_relative(
        client, location.plz, vergangenheit, stunden, predicate, limit
    )


def run_zeitfenster(args, config: Config, client: ApiClient) -> CommandResult:
    stunden = _parse_int(args.stunden, "--stunden", 1)
    vergangenheit = _parse_int(args.vergangenheit, "--vergangenheit", 0)
    limit = _parse_int(args.limit, "--limit", 1)
    status_code = None
    status_label = None
    if args.status is not None:
        status_code, status_label = _parse_status_filter(args.status)
    von_date = _parse_date_arg(args.von, "--von") if args.von else None
    bis_date = _parse_date_arg(args.bis, "--bis") if args.bis else None
    if von_date and bis_date and bis_date < von_date:
        raise usage_error(
            "--bis darf nicht vor --von liegen.",
            "Wähle ein --bis-Datum, das am oder nach --von liegt.",
        )

    location = resolve_location(client, args.ort_oder_plz)

    def predicate(window: Window) -> bool:
        return status_code is None or window.state == status_code

    windows, (z_von, z_bis) = _fetch_windows(
        client,
        location,
        config,
        stunden=stunden,
        vergangenheit=vergangenheit,
        von_date=von_date,
        bis_date=bis_date,
        predicate=predicate,
        limit=limit,
    )

    data = {
        "ort": location.name,
        "plz": location.plz,
        "zeitraum": {"von": z_von.isoformat(), "bis": z_bis.isoformat()},
        "filter": {"status": status_label},
        "anzahl": len(windows),
        "fenster": [window.to_dict() for window in windows],
    }
    lines = [_ort_line(location)]
    if not windows:
        line = "Keine Zeitfenster im gewählten Zeitraum."
        if status_label is not None:
            line += f" (Filter: {status_label})"
        lines.append(line)
    else:
        for index, window in enumerate(windows, start=1):
            lines.append(window.line(index))
    return CommandResult(data=data, lines=lines)


def run_laden(args, config: Config, client: ApiClient) -> CommandResult:
    stunden = _parse_int(args.stunden, "--stunden", 1)
    min_dauer = _parse_int(args.min_dauer_min, "--min-dauer-min", 0)
    limit = _parse_int(args.limit, "--limit", 1)
    auch_gruen = bool(args.auch_gruen)
    von_date = _parse_date_arg(args.von, "--von") if args.von else None
    bis_date = _parse_date_arg(args.bis, "--bis") if args.bis else None
    if von_date and bis_date and bis_date < von_date:
        raise usage_error(
            "--bis darf nicht vor --von liegen.",
            "Wähle ein --bis-Datum, das am oder nach --von liegt.",
        )

    location = resolve_location(client, args.ort_oder_plz)
    allowed = {1, -1} if auch_gruen else {-1}

    def predicate(window: Window) -> bool:
        return window.state in allowed and window.dauer_min >= min_dauer

    windows, (z_von, z_bis) = _fetch_windows(
        client,
        location,
        config,
        stunden=stunden,
        vergangenheit=0,
        von_date=von_date,
        bis_date=bis_date,
        predicate=predicate,
        limit=limit,
    )

    data = {
        "ort": location.name,
        "plz": location.plz,
        "zeitraum": {"von": z_von.isoformat(), "bis": z_bis.isoformat()},
        "filter": {"status": None},
        "mindestdauer_min": min_dauer,
        "auch_gruen": auch_gruen,
        "anzahl": len(windows),
        "fenster": [window.to_dict() for window in windows],
    }
    lines = [_ort_line(location)]
    if not windows:
        if auch_gruen:
            message = "Keine Supergrün- oder Grün-Zeitfenster im gewählten Zeitraum."
            tipp = "Tipp: --stunden erhöhen oder --min-dauer-min verringern."
        else:
            message = "Keine Supergrün-Zeitfenster im gewählten Zeitraum."
            tipp = "Tipp: --auch-gruen aktivieren oder --stunden erhöhen."
        lines.append(message)
        lines.append(tipp)
        data["hinweis"] = f"{message} {tipp}"
    else:
        label = "Supergrün/Grün" if auch_gruen else "Supergrün"
        lines.append(
            f"Beste Zeitfenster für {label} (mindestens {min_dauer} min):"
        )
        for index, window in enumerate(windows, start=1):
            lines.append(window.line(index))
    return CommandResult(data=data, lines=lines)


