"""Heure locale, format 12 h et a.m./p.m. (logique pure, testable)."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo


def now(tz: str = "Europe/Paris") -> datetime:
    try:
        return datetime.now(ZoneInfo(tz))
    except Exception:  # fuseau inconnu : heure système
        return datetime.now().astimezone()


def hour12(hour24: int) -> int:
    """0 → 12, 13 → 1, 12 → 12."""
    return hour24 % 12 or 12


def meridiem(hour24: int) -> str:
    """« a.m. » le matin (0 h à 11 h 59), « p.m. » l'après-midi et le soir."""
    return "a.m." if hour24 < 12 else "p.m."


def short_label(hour24: int, minute: int) -> str:
    """Ligne discrète du bas : « 10:09 a.m. », « 3:42 p.m. »."""
    return f"{hour12(hour24)}:{minute:02d} {meridiem(hour24)}"
