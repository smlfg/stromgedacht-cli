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
        message = "Keine Supergrün-Zeitfenster im gewählten Zeitraum."
        if auch_gruen:
            message += " Auch mit Grün wurden keine passenden Fenster gefunden."
            tipp = "Tipp: --stunden erhöhen oder --min-dauer-min verringern."
        else:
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


def _mw_round(value: float, digits: int) -> float:
    return round(float(value), digits)


def _int_round(value: float) -> int:
    return int(round(float(value)))


def run_prognose(args, config: Config, client: ApiClient) -> CommandResult:
    interval_raw = str(args.intervall)
    interval = interval_raw.strip().lower()
    if interval not in ("15m", "1h"):
        raise usage_error(
            f"Ungültiger Wert für --intervall: {interval_raw!r}. "
            "Erlaubte Werte: 15m, 1h.",
            "Verwende --intervall 15m oder --intervall 1h.",
        )
    limit = _parse_int(args.limit, "--limit", 1) if args.limit is not None else None

    datum = _parse_date_arg(args.datum, "--datum") if args.datum else None
    von_dt = bis_dt = None
    if args.von or args.bis:
        if datum is not None:
            raise usage_error(
                "--datum kann nicht mit --von/--bis kombiniert werden.",
                "Verwende entweder --datum oder --von/--bis.",
            )
        if args.von:
            von_dt = _parse_iso_arg(args.von, "--von")
        if args.bis:
            bis_dt = _parse_iso_arg(args.bis, "--bis", end_of_day=True)
        if von_dt is None:
            bis_local = to_local(bis_dt)
            von_dt = day_bounds(bis_local.date())[0]
        if bis_dt is None:
            bis_dt = day_bounds(to_local(von_dt).date())[1]
        if bis_dt < von_dt:
            raise usage_error(
                "--bis darf nicht vor --von liegen.",
                "Wähle ein --bis, das am oder nach --von liegt.",
            )
    else:
        day = datum or config.heute
        von_dt, bis_dt = day_bounds(day)

    location = resolve_location(client, args.ort_oder_plz)
    series = client.forecast(location.plz, von_dt, bis_dt)

    load_map = dict(series.load)
    ren_map = dict(series.renewable_energy)
    res_map = dict(series.residual_load)
    thr_map = dict(series.super_green_threshold)
    stamps = sorted(load_map)
    raw_points = []
    for stamp in stamps:
        if not (von_dt <= stamp <= bis_dt):
            continue
        if stamp not in ren_map or stamp not in res_map or stamp not in thr_map:
            continue
        raw_points.append(
            {
                "dt": to_local(stamp),
                "load": load_map[stamp],
                "ren": ren_map[stamp],
                "res": res_map[stamp],
                "thr": thr_map[stamp],
            }
        )

    count = len(raw_points)
    if count:
        loads = [p["load"] for p in raw_points]
        rens = [p["ren"] for p in raw_points]
        ress = [p["res"] for p in raw_points]
        thrs = [p["thr"] for p in raw_points]
        min_load = min(loads)
        max_load = max(loads)
        avg_load = sum(loads) / count
        avg_ren = sum(rens) / count
        avg_res = sum(ress) / count
        avg_thr = sum(thrs) / count
        anteil = (sum(rens) / sum(loads) * 100.0) if sum(loads) else 0.0
        summary = {
            "netzlast": {
                "min_mw": _mw_round(min_load, 1),
                "max_mw": _mw_round(max_load, 1),
                "avg_mw": _mw_round(avg_load, 1),
            },
            "erneuerbare": {
                "avg_mw": _mw_round(avg_ren, 1),
                "anteil_prozent": _mw_round(anteil, 1),
            },
            "residuallast": {"avg_mw": _mw_round(avg_res, 1)},
            "supergruen_schwelle": {"avg_mw": _mw_round(avg_thr, 1)},
            "anzahl_viertelstunden": count,
        }
    else:
        min_load = max_load = avg_load = avg_ren = avg_res = avg_thr = anteil = 0.0
        summary = {
            "netzlast": {"min_mw": 0.0, "max_mw": 0.0, "avg_mw": 0.0},
            "erneuerbare": {"avg_mw": 0.0, "anteil_prozent": 0.0},
            "residuallast": {"avg_mw": 0.0},
            "supergruen_schwelle": {"avg_mw": 0.0},
            "anzahl_viertelstunden": 0,
        }

    if interval == "1h":
        groups: dict[datetime, list[dict]] = {}
        for point in raw_points:
            hour = point["dt"].replace(minute=0, second=0, microsecond=0)
            groups.setdefault(hour, []).append(point)
        display = []
        for hour in sorted(groups):
            group = groups[hour]
            n = len(group)
            load = sum(p["load"] for p in group) / n
            ren = sum(p["ren"] for p in group) / n
            res = sum(p["res"] for p in group) / n
            thr = sum(p["thr"] for p in group) / n
            share = (ren / load * 100.0) if load else 0.0
            display.append(
                {
                    "dt": hour,
                    "load": load,
                    "ren": ren,
                    "res": res,
                    "thr": thr,
                    "anteil": share,
                }
            )
        count_label = f"{len(display)} Stundenwerte"
    else:
        display = [
            {
                "dt": point["dt"],
                "load": point["load"],
                "ren": point["ren"],
                "res": point["res"],
                "thr": point["thr"],
                "anteil": (
                    point["ren"] / point["load"] * 100.0 if point["load"] else 0.0
                ),
            }
            for point in raw_points
        ]
        count_label = f"{len(display)} Viertelstunden"

    selected = display[:limit] if limit is not None else display

    punkte = []
    for point in selected:
        punkte.append(
            {
                "zeit": point["dt"].isoformat(),
                "netzlast_mw": _mw_round(point["load"], 3),
                "erneuerbare_mw": _mw_round(point["ren"], 3),
                "anteil_prozent": _mw_round(point["anteil"], 1),
                "residuallast_mw": _mw_round(point["res"], 3),
                "supergruen_schwelle_mw": _mw_round(point["thr"], 3),
            }
        )

    data = {
        "ort": location.name,
        "plz": location.plz,
        "zeitraum": {"von": von_dt.isoformat(), "bis": bis_dt.isoformat()},
        "intervall": interval,
        "zusammenfassung": summary,
        "anzahl": len(selected),
        "punkte": punkte,
    }

    lines = [_ort_line(location)]
    if not raw_points:
        lines.append("Keine Prognosedaten im gewählten Zeitraum.")
    else:
        first_dt = display[0]["dt"]
        last_dt = display[-1]["dt"]
        if to_local(first_dt).date() == to_local(last_dt).date():
            span = f"{format_dt(first_dt)}–{to_local(last_dt).strftime('%H:%M')}"
        else:
            span = f"{format_dt(first_dt)}–{format_dt(last_dt)}"
        lines.append(f"Zeitraum: {span} ({count_label})")
        lines.append(
            f"Netzlast: {_int_round(min_load)}–{_int_round(max_load)} MW "
            f"(Ø {_int_round(avg_load)} MW)"
        )
        lines.append(
            f"Erneuerbare: Ø {_int_round(avg_ren)} MW ({_int_round(anteil)} %)"
        )
        lines.append(f"Residuallast: Ø {_int_round(avg_res)} MW")
        lines.append(f"Supergrün-Schwelle: Ø {_int_round(avg_thr)} MW")
        for point in selected:
            lines.append(
                f"{format_dt(point['dt'])} | Netzlast {_int_round(point['load'])} MW "
                f"| Erneuerbare {_int_round(point['ren'])} MW "
                f"({_int_round(point['anteil'])} %) "
                f"| Residuallast {_int_round(point['res'])} MW "
                f"| Supergrün {_int_round(point['thr'])} MW"
            )
    return CommandResult(data=data, lines=lines)


def _state_path(state_arg: str | None) -> Path:
    if state_arg:
        return Path(state_arg)
    env_dir = os.environ.get("STROMGEDACHT_STATE_DIR")
    if env_dir:
        base = Path(env_dir)
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        if xdg:
            config_dir = Path(xdg)
        else:
            home = os.environ.get("HOME")
            config_dir = (Path(home) if home else Path.home()) / ".config"
        base = config_dir / "stromgedacht-cli"
    return base / "watch.json"


def _build_signature(plz: str, state: int, phases: list[Phase]) -> dict:
    normalized = []
    last_index = len(phases) - 1
    for index, phase in enumerate(phases):
        if index == last_index:
            normalized.append({"state": phase.state, "bis": None})
        else:
            normalized.append(
                {
                    "state": phase.state,
                    "bis": floor_15(phase.to_dt).isoformat(),
                }
            )
    return {
        "plz": plz,
        "aktueller_status": state,
        "phasen": normalized,
    }


def _load_state(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and "signatur" in data and isinstance(data["signatur"], dict):
        return data["signatur"]
    if isinstance(data, dict) and "aktueller_status" in data:
        return data
    return None


def _save_state(path: Path, signature: dict) -> None:
    text = json.dumps(
        signature, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except OSError as exc:
        raise usage_error(
            f"State-Datei konnte nicht geschrieben werden ({path}): "
            f"{type(exc).__name__}.",
            "Prüfe den Pfad und die Schreibrechte für --state oder "
            "STROMGEDACHT_STATE_DIR.",
        )


def _compute_events(
    old_sig: dict,
    new_sig: dict,
    phases: list[Phase],
    target_code: int | None,
) -> list[dict]:
    events: list[dict] = []
    old_current = old_sig.get("aktueller_status")
    new_current = new_sig.get("aktueller_status")
    if old_current != new_current:
        if target_code is None or new_current == target_code:
            events.append(
                {
                    "typ": "statuswechsel",
                    "beschreibung": (
                        f"Netzstatus wechselt von {status_name(old_current)} "
                        f"auf {status_name(new_current)}."
                    ),
                    "von": old_current,
                    "auf": new_current,
                }
            )
    old_phasen = old_sig.get("phasen")
    if not isinstance(old_phasen, list):
        old_phasen = []
    old_keys = {
        (item.get("state"), item.get("bis"))
        for item in old_phasen
        if isinstance(item, dict)
    }
    watched = {target_code} if target_code is not None else {-1, 3, 4}
    for norm, phase in zip(new_sig.get("phasen", []), phases):
        key = (norm.get("state"), norm.get("bis"))
        if key not in old_keys and norm.get("state") in watched:
            events.append(
                {
                    "typ": "neues_fenster",
                    "beschreibung": (
                        f"Neues {status_name(norm['state'])}-Zeitfenster: "
                        f"{format_dt(phase.from_dt)}–{format_dt(phase.to_dt)}."
                    ),
                    "state": norm["state"],
                    "status": status_name(norm["state"]),
                    "von": phase.from_dt.isoformat(),
                    "bis": phase.to_dt.isoformat(),
                }
            )
    if target_code is not None and new_current == target_code and old_current != target_code:
        events.append(
            {
                "typ": "ziel_aktiv",
                "beschreibung": f"Zielstatus {status_name(target_code)} ist aktiv.",
                "state": target_code,
            }
        )
    return events


def run_watch(args, config: Config, client: ApiClient) -> CommandResult:
    stunden = _parse_int(args.stunden, "--stunden", 1)
    target_code = None
    target_label = None
    if args.ziel is not None:
        target_code, target_label = _parse_target(args.ziel)

    location = resolve_location(client, args.ort_oder_plz)
    state = client.now(location.plz, 0)
    phases = client.states_relative(location.plz, 0, stunden)
    signature = _build_signature(location.plz, state, phases)

    path = _state_path(args.state)
    old_signature = _load_state(path) if path.exists() else None
    baseline = old_signature is None or bool(args.reset)
    if baseline:
        _save_state(path, signature)
        events: list[dict] = []
        geaendert = False
    else:
        events = _compute_events(old_signature, signature, phases, target_code)
        _save_state(path, signature)
        geaendert = bool(events)

    info = status_object(state)
    data = {
        "ort": location.name,
        "plz": location.plz,
        "ziel": target_label,
        "status": info,
        "geaendert": geaendert,
        "anzahl": len(events),
        "ereignisse": events,
    }
    lines = [
        _ort_line(location),
        f"Netzstatus: {info['name']} ({info['beschreibung']})",
    ]
    if baseline:
        lines.append("Überwachung gespeichert.")
    elif events:
        lines.append("Änderung erkannt:")
        for event in events:
            lines.append(f"- {event['beschreibung']}")
    else:
        lines.append("Keine Änderungen.")
    return CommandResult(data=data, lines=lines)
