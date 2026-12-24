"""HTTP-Client und Parser für StromGedacht und OpenPLZ."""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import urlsplit

import httpx

from .errors import (
    AppError,
    auth_error,
    network_error,
    not_found_error,
    source_error,
    usage_error,
)
from .timeutil import TZ, parse_date_strict, parse_iso_datetime

USER_AGENT = "stromgedacht-cli/0.1 (+https://github.com/smlfg/stromgedacht-cli)"
DEFAULT_BASE_URL = "https://api.stromgedacht.de"
DEFAULT_PLZ_BASE_URL = "https://openplzapi.org"
HINT_KEYS = ("message", "hinweis", "error", "detail", "title", "errors")
FORECAST_KEYS = ("load", "renewableEnergy", "residualLoad", "superGreenThreshold")


@dataclass
class Config:
    base_url: str
    plz_base_url: str
    heute: date


@dataclass
class Location:
    name: str
    plz: str
    direct: bool = False

    @property
    def display(self) -> str:
        if self.direct:
            return f"PLZ {self.plz}"
        return f"{self.name} (PLZ {self.plz})"


@dataclass
class Phase:
    from_dt: datetime
    to_dt: datetime
    state: int


@dataclass
class ForecastSeries:
    load: list[tuple[datetime, float]]
    renewable_energy: list[tuple[datetime, float]]
    residual_load: list[tuple[datetime, float]]
    super_green_threshold: list[tuple[datetime, float]]


def _validate_url(name: str, value: str) -> str:
    text = value.strip()
    parts = urlsplit(text)
    if (
        not text
        or parts.scheme not in ("http", "https")
        or not parts.netloc
        or any(char.isspace() for char in text)
    ):
        raise usage_error(
            f"Ungültige URL in {name}: {value!r}.",
            "Setze eine vollständige http(s)-URL, z. B. https://api.stromgedacht.de.",
        )
    return text.rstrip("/")


def load_config() -> Config:
    base_raw = os.environ.get("STROMGEDACHT_BASE_URL")
    if base_raw is None:
        base_url = DEFAULT_BASE_URL
    else:
        base_url = _validate_url("STROMGEDACHT_BASE_URL", base_raw)

    plz_raw = os.environ.get("STROMGEDACHT_PLZ_BASE_URL")
    if plz_raw is not None:
        plz_base_url = _validate_url("STROMGEDACHT_PLZ_BASE_URL", plz_raw)
    elif base_raw is not None:
        plz_base_url = base_url
    else:
        plz_base_url = DEFAULT_PLZ_BASE_URL

    heute_raw = os.environ.get("STROMGEDACHT_HEUTE")
    if heute_raw is not None and heute_raw != "":
        try:
            heute = parse_date_strict(heute_raw)
        except (ValueError, TypeError):
            raise usage_error(
                f"Ungültiges STROMGEDACHT_HEUTE: {heute_raw!r}. "
                "Erwartet wird JJJJ-MM-TT (z. B. 2026-12-23).",
                "Setze STROMGEDACHT_HEUTE auf ein Datum im Format JJJJ-MM-TT "
                "oder entferne die Variable.",
            )
    elif heute_raw == "":
        raise usage_error(
            "Ungültiges STROMGEDACHT_HEUTE: leer. Erwartet wird JJJJ-MM-TT.",
            "Setze STROMGEDACHT_HEUTE auf ein Datum im Format JJJJ-MM-TT "
            "oder entferne die Variable.",
        )
    else:
        heute = datetime.now(TZ).date()

    return Config(base_url=base_url, plz_base_url=plz_base_url, heute=heute)


def _hint_text(value) -> str:
    if isinstance(value, (list, tuple)):
        return "; ".join(str(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _extract_hint(data) -> str | None:
    if isinstance(data, dict):
        for key in HINT_KEYS:
            if key in data:
                value = data[key]
                if value not in (None, "", [], {}):
                    return _hint_text(value)
    return None


def _raise_hint_or_schema(data) -> None:
    hint = _extract_hint(data)
    if hint:
        raise source_error(
            f"Quelle meldet: {hint}",
            "Prüfe Ort, PLZ und Zeitraum oder versuche es später erneut.",
        )
    raise source_error(
        "Unerwartetes Antwortformat der Quelle: erwartete Daten fehlen.",
        "Versuche es später erneut oder prüfe Ort und PLZ.",
    )


def _not_found_message(status: int) -> str:
    if 300 <= status < 400:
        return f"Ressource nicht gefunden (HTTP {status} Redirect)."
    return f"Ressource nicht gefunden (HTTP {status})."


def _error_detail_from_body(resp: httpx.Response) -> str:
    ctype = resp.headers.get("content-type", "").lower()
    text = resp.text
    if "json" in ctype:
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict):
            errors = data.get("errors")
            if isinstance(errors, dict) and errors:
                return "; ".join(
                    f"{key}: {_hint_text(value)}"
                    for key, value in errors.items()
                )
            for key in ("message", "detail", "title", "error", "hinweis"):
                value = data.get(key)
                if value:
                    return _hint_text(value)
    stripped = text.strip()
    return stripped[:300]


class ApiClient:
    def __init__(self, config: Config, transport: httpx.BaseTransport | None = None):
        self.config = config
        self._client = httpx.Client(
            timeout=httpx.Timeout(15.0),
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            transport=transport,
        )

    def __enter__(self) -> "ApiClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _handle_http_error(self, resp: httpx.Response) -> None:
        status = resp.status_code
        detail = _error_detail_from_body(resp)
        low = detail.lower()

        if status in (301, 302, 303, 307, 308) or status in (404, 410):
            raise not_found_error(
                _not_found_message(status),
                "Prüfe die PLZ oder den Ort und versuche es erneut "
                "(z. B. stromgedacht status Heilbronn).",
            )
        if status in (401, 403):
            raise auth_error(f"Zugriff verweigert (HTTP {status}).")
        if status == 429 or status >= 500:
            raise source_error(
                f"Die Quelle ist derzeit nicht verfügbar (HTTP {status}).",
                "Versuche es später erneut.",
            )
        if status == 400:
            if "no data is available for the specified zip code" in low:
                match = re.search(r"\((\d{5})\)", detail)
                plz_part = f" {match.group(1)}" if match else ""
                raise not_found_error(
                    f"Für die PLZ{plz_part} sind keine Daten verfügbar (HTTP 400). "
                    "StromGedacht gilt nur für Baden-Württemberg (TransnetBW).",
                    "Prüfe die Postleitzahl oder gib einen Ort in Baden-Württemberg an "
                    "(z. B. stromgedacht status Heilbronn).",
                )
            if "available from about 18:00" in low or (
                "forecast" in low and "18:00" in low
            ):
                raise not_found_error(
                    "Die Prognose für den Folgetag ist erst ab etwa 18:00 Uhr "
                    "deutscher Zeit verfügbar.",
                    "Ab 18:00 Uhr erneut abfragen oder das heutige Datum verwenden.",
                )
            if "only up to 1 day" in low or "1 day in the future" in low:
                raise not_found_error(
                    "Die Prognose ist nur bis maximal 1 Tag in die Zukunft verfügbar.",
                    "Verwende --datum <heute> oder frage den heutigen Tag ab.",
                )
            if "2 day" in low or "two day" in low or (
                "day" in low and ("maximum" in low or "max" in low)
            ):
                raise not_found_error(
                    "Zeitfenster sind nur bis maximal 2 Tage in die Zukunft verfügbar.",
                    "Setze --bis auf höchstens 2 Tage in der Zukunft oder nutze --stunden.",
                )
            suffix = f": {detail}" if detail else ""
            raise not_found_error(
                f"Die Quelle hat die Anfrage abgelehnt (HTTP 400){suffix}.",
                "Prüfe Ort, PLZ, Datum und Zeitraum und versuche es erneut.",
            )
        suffix = f": {detail}" if detail else ""
        raise not_found_error(
            f"Anfrage nicht gefunden oder abgelehnt (HTTP {status}){suffix}.",
            "Prüfe die Eingaben und versuche es erneut.",
        )

    def _get_json(
        self,
        base_url: str,
        path: str,
        params: dict[str, str | int],
        context: str,
    ):
        url = base_url.rstrip("/") + path
        try:
            resp = self._client.get(url, params=params)
        except httpx.TimeoutException:
            raise network_error(
                f"Zeitüberschreitung beim Abruf der Quelle ({context}).",
            )
        except httpx.RequestError as exc:
            raise network_error(
                f"Netzwerkfehler beim Abruf der Quelle ({context}): "
                f"{type(exc).__name__}.",
            )

        if resp.status_code != 200:
            self._handle_http_error(resp)

        ctype = resp.headers.get("content-type", "")
        if "json" not in ctype.lower():
            raise not_found_error(
                "Antwort nicht gefunden: Die Quelle liefert kein JSON "
                f"(Content-Type: {ctype or 'unbekannt'}).",
                "Prüfe die PLZ oder den Ort und versuche es erneut "
                "(z. B. stromgedacht status Heilbronn).",
            )
        try:
            return json.loads(resp.text)
        except ValueError:
            raise source_error(
                "Antwort der Quelle ist kein gültiges JSON.",
                "Versuche es später erneut oder prüfe Ort und PLZ.",
            )

    def now(self, plz: str, hours_in_future: int = 0) -> int:
        params: dict[str, str | int] = {"zip": plz}
        if hours_in_future > 0:
            params["hoursInFuture"] = hours_in_future
        data = self._get_json(
            self.config.base_url, "/v1/now", params, "aktueller Netzstatus"
        )
        if not isinstance(data, dict) or "state" not in data:
            _raise_hint_or_schema(data)
        state = data.get("state")
        if not isinstance(state, int) or isinstance(state, bool):
            _raise_hint_or_schema(data)
        return int(state)

    def _parse_states(self, data) -> list[Phase]:
        if not isinstance(data, dict) or "states" not in data:
            _raise_hint_or_schema(data)
        states = data.get("states")
        if not isinstance(states, list):
            _raise_hint_or_schema(data)
        phases: list[Phase] = []
        for item in states:
            if not isinstance(item, dict):
                _raise_hint_or_schema({})
            try:
                from_dt = parse_iso_datetime(str(item["from"]))
                to_dt = parse_iso_datetime(str(item["to"]))
                state = item["state"]
            except (KeyError, TypeError, ValueError):
                _raise_hint_or_schema({})
            if not isinstance(state, int) or isinstance(state, bool):
                _raise_hint_or_schema({})
            phases.append(Phase(from_dt=from_dt, to_dt=to_dt, state=int(state)))
        return phases

    def states_relative(
        self, plz: str, hours_in_past: int, hours_in_future: int
    ) -> list[Phase]:
        params: dict[str, str | int] = {
            "zip": plz,
            "hoursInPast": hours_in_past,
            "hoursInFuture": hours_in_future,
        }
        data = self._get_json(
            self.config.base_url, "/v1/statesRelative", params, "relative Zeitfenster"
        )
        return self._parse_states(data)

    def states(self, plz: str, start: datetime, end: datetime) -> list[Phase]:
        params: dict[str, str | int] = {
            "zip": plz,
            "from": start.isoformat(),
            "to": end.isoformat(),
        }
        data = self._get_json(
            self.config.base_url, "/v1/states", params, "Zeitfenster"
        )
        return self._parse_states(data)

    def forecast(
        self, plz: str, start: datetime, end: datetime
    ) -> ForecastSeries:
        params: dict[str, str | int] = {
            "zip": plz,
            "from": start.isoformat(),
            "to": end.isoformat(),
        }
        data = self._get_json(
            self.config.base_url, "/v1/forecast", params, "Prognose"
        )
        if not isinstance(data, dict) or not all(
            key in data and isinstance(data[key], list) for key in FORECAST_KEYS
        ):
            _raise_hint_or_schema(data)

        parsed: dict[str, list[tuple[datetime, float]]] = {}
        for key in FORECAST_KEYS:
            points: list[tuple[datetime, float]] = []
            for item in data[key]:
                if not isinstance(item, dict):
                    _raise_hint_or_schema({})
                try:
                    stamp = parse_iso_datetime(str(item["dateTime"]))
                    value = float(item["value"])
                except (KeyError, TypeError, ValueError):
                    _raise_hint_or_schema({})
                if not math.isfinite(value):
                    _raise_hint_or_schema({})
                points.append((stamp, value))
            parsed[key] = points
        lengths = [len(parsed[key]) for key in FORECAST_KEYS]
        if any(lengths) and not all(lengths):
            _raise_hint_or_schema({})
        if all(lengths):
            base_stamps = {stamp for stamp, _ in parsed["load"]}
            for key in FORECAST_KEYS[1:]:
                if {stamp for stamp, _ in parsed[key]} != base_stamps:
                    _raise_hint_or_schema({})
        return ForecastSeries(
            load=parsed["load"],
            renewable_energy=parsed["renewableEnergy"],
            residual_load=parsed["residualLoad"],
            super_green_threshold=parsed["superGreenThreshold"],
        )

    def localities(self, name: str) -> list:
        data = self._get_json(
            self.config.plz_base_url,
            "/de/Localities",
            {"name": name},
            "Ortssuche",
        )
        if not isinstance(data, list):
            _raise_hint_or_schema(data)
        return data
