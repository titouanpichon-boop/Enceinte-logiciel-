"""Heure locale et géométrie des aiguilles (logique pure, testable)."""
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


def hand_angles(hour24: int, minute: int, second: float = 0.0) -> tuple[float, float]:
    """Angles (degrés, sens horaire depuis midi) des aiguilles heure et minute.

    Mouvement continu : l'aiguille des minutes avance avec les secondes,
    celle des heures avec les minutes.
    """
    minute_angle = (minute + second / 60.0) * 6.0
    hour_angle = ((hour24 % 12) + minute / 60.0 + second / 3600.0) * 30.0
    return hour_angle % 360.0, minute_angle % 360.0
