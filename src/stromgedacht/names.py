"""Ortsnamen-Auflösung mit Umlaut-Tippvarianten."""

from __future__ import annotations

from itertools import combinations

from .errors import not_found_error, usage_error

REPLACEMENTS = [
    ("ae", "ä"),
    ("oe", "ö"),
    ("ue", "ü"),
    ("ss", "ß"),
]


def _apply_rule(text: str, pair: str, replacement: str) -> str:
    out = text.replace(pair, replacement)
    out = out.replace(pair.capitalize(), replacement.upper())
    out = out.replace(pair.upper(), replacement.upper())
    return out


def candidate_names(raw: str) -> list[str]:
    text = raw.strip()
    seen: set[str] = set()
    variants: list[str] = []

    def add(value: str) -> None:
        if value and value not in seen:
            seen.add(value)
            variants.append(value)

    add(text)
    present = [
        rule for rule in REPLACEMENTS if rule[0] in text.lower()
    ]
    for count in range(len(present), 0, -1):
        for combo in combinations(present, count):
            value = text
            for pair, replacement in combo:
                value = _apply_rule(value, pair, replacement)
            add(value)
    return variants


def _is_bw(entry: dict) -> bool:
    state = entry.get("federalState")
    return isinstance(state, dict) and str(state.get("key")) == "08"


def resolve_location(client, raw: str):
    from .client import Location

    text = str(raw).strip()
    if not text:
        raise usage_error(
            "Ort oder PLZ darf nicht leer sein.",
            "Gib einen Ortsnamen oder eine 5-stellige PLZ an (z. B. stromgedacht status Heilbronn).",
        )
    if text.isdigit() and len(text) == 5:
        return Location(name=f"PLZ {text}", plz=text, direct=True)

    saw_non_bw = False
    for candidate in candidate_names(text):
        entries = client.localities(candidate)
        if entries:
            bw_entries = [
                entry
                for entry in entries
                if isinstance(entry, dict)
                and _is_bw(entry)
                and entry.get("postalCode")
            ]
            if bw_entries:
                def sort_key(entry: dict):
                    code = str(entry.get("postalCode", "")).strip()
                    number = int(code) if code.isdigit() else 10**9
                    return (number, code)

                chosen = min(bw_entries, key=sort_key)
                name = str(chosen.get("name") or text).strip()
                plz = str(chosen.get("postalCode")).strip()
                return Location(name=name, plz=plz, direct=False)
            saw_non_bw = True

    if saw_non_bw:
        raise not_found_error(
            "Keine Ergebnisse in Baden-Württemberg: StromGedacht gilt nur für "
            "Baden-Württemberg (TransnetBW).",
            "Gib einen Ort oder eine PLZ in Baden-Württemberg an "
            "(z. B. stromgedacht status Heilbronn).",
        )
    raise not_found_error(
        f"Ort nicht gefunden: zu '{text}' gibt es keinen Treffer in Baden-Württemberg.",
        "Prüfe die Schreibweise oder gib eine 5-stellige PLZ in "
        "Baden-Württemberg an (z. B. stromgedacht status 74072).",
    )
