"""Netzstatus-Codes, Namen und Handlungsempfehlungen."""

from __future__ import annotations

STATUS_INFO = {
    -1: ("Supergrün", "Stromüberschuss"),
    1: ("Grün", "Normalbetrieb"),
    3: ("Orange", "Verbrauch reduzieren"),
    4: ("Rot", "Strommangel vorbeugen"),
    -99: ("Unbekannt", "Keine Daten"),
}

EMPFEHLUNGEN = {
    -1: "Stromverbrauch jetzt vorziehen (z. B. E-Auto laden, Waschmaschine starten).",
    1: "Normaler Stromverbrauch ist möglich.",
    3: "Stromverbrauch reduzieren, um Kosten und CO₂ zu sparen.",
    4: "Stromverbrauch dringend reduzieren, um Strommangel vorzubeugen.",
    -99: "Keine Empfehlung verfügbar; bitte später erneut abfragen.",
}

STATUS_FILTERS = {
    "supergruen": -1,
    "gruen": 1,
    "orange": 3,
    "rot": 4,
}

WATCH_TARGETS = {
    "supergruen": -1,
    "orange": 3,
    "rot": 4,
}


def status_info(code: int) -> tuple[str, str]:
    return STATUS_INFO.get(code, ("Unbekannt", "Unbekannt"))


def status_name(code: int) -> str:
    return status_info(code)[0]


def status_description(code: int) -> str:
    return status_info(code)[1]


def status_object(code: int) -> dict:
    name, description = status_info(code)
    return {"code": code, "name": name, "beschreibung": description}


def empfehlung(code: int) -> str:
    return EMPFEHLUNGEN.get(code, EMPFEHLUNGEN[-99])
