"""Fehlerklassen mit Exit-Codes und nächstem Schritt."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AppError(Exception):
    message: str
    next_step: str
    typ: str = "quelle"
    exit_code: int = 3

    def __post_init__(self) -> None:
        super().__init__(self.message)


def usage_error(message: str, next_step: str | None = None) -> AppError:
    return AppError(
        message=message,
        next_step=next_step or "Prüfe die Eingabe mit --help.",
        typ="usage",
        exit_code=2,
    )


def not_found_error(message: str, next_step: str | None = None) -> AppError:
    return AppError(
        message=message,
        next_step=next_step
        or "Prüfe die PLZ oder den Ort und versuche es erneut (z. B. stromgedacht status Heilbronn).",
        typ="nicht_gefunden",
        exit_code=1,
    )


def source_error(message: str, next_step: str | None = None) -> AppError:
    return AppError(
        message=message,
        next_step=next_step
        or "Versuche es später erneut oder prüfe Ort, PLZ und Zeitraum.",
        typ="quelle",
        exit_code=3,
    )


def network_error(message: str, next_step: str | None = None) -> AppError:
    return AppError(
        message=message,
        next_step=next_step or "Prüfe die Internetverbindung und versuche es erneut.",
        typ="netzwerk",
        exit_code=3,
    )


def auth_error(message: str, next_step: str | None = None) -> AppError:
    return AppError(
        message=message,
        next_step=next_step
        or "Der Dienst bietet keinen Login; prüfe die Basis-URL in STROMGEDACHT_BASE_URL.",
        typ="auth",
        exit_code=4,
    )


def abort_error(message: str = "Abgebrochen.") -> AppError:
    return AppError(
        message=message,
        next_step="Führe den Befehl erneut aus.",
        typ="abbruch",
        exit_code=130,
    )


def error_payload(err: AppError) -> dict:
    message = err.message
    if err.next_step and "nächster schritt" not in message.lower():
        message = f"{message} Nächster Schritt: {err.next_step}"
    return {
        "fehler": message,
        "naechster_schritt": err.next_step,
        "typ": err.typ,
        "exit_code": err.exit_code,
    }
