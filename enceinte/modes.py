"""Choix de ce que l'écran affiche, selon le mode et l'état de lecture.

- clock : toujours l'heure ;
- music : la musique, ou « Aucune lecture » s'il n'y a pas de morceau ;
- auto  : la musique dès que ça joue ; l'heure après « auto_delay_s »
          secondes sans lecture (pause, arrêt, déconnexion).
"""
from __future__ import annotations

from .media.model import PlayerState

MODES = ("clock", "music", "auto")
LABELS = {"clock": "Heure", "music": "Musique", "auto": "Auto"}

CLOCK, MUSIC, IDLE = "clock", "music", "idle"   # scènes


def next_mode(mode: str) -> str:
    """Mode suivant (appui sur l'écran) : Heure → Musique → Auto → Heure."""
    i = MODES.index(mode) if mode in MODES else -1
    return MODES[(i + 1) % len(MODES)]


class ModeController:
    def __init__(self, auto_delay_s: float = 10.0):
        self.auto_delay_s = auto_delay_s
        self._last_playing: float | None = None

    def scene(self, mode: str, state: PlayerState, now: float) -> str:
        """Scène à afficher. « now » : temps monotone en secondes."""
        if state.playing and state.has_track:
            self._last_playing = now
        if mode == CLOCK:
            return CLOCK
        if mode == MUSIC:
            return MUSIC if state.has_track else IDLE
        # auto
        if state.playing and state.has_track:
            return MUSIC
        if (self._last_playing is not None and state.has_track
                and now - self._last_playing < self.auto_delay_s):
            return MUSIC
        return CLOCK
