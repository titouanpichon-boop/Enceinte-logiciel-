"""Choix de ce que l'écran affiche, selon le mode et l'état de lecture.

- clock : toujours l'heure ;
- music : la musique, ou « Aucune lecture » s'il n'y a pas de morceau ;
- auto  : la musique dès que ça joue ; après « auto_delay_s » secondes sans
          lecture (pause, arrêt, déconnexion), l'heure ou la vidéo choisie
          (réglage « auto_idle ») ;
- video : la vidéo choisie, en boucle (l'heure s'il n'y en a pas).
"""
from __future__ import annotations

from .media.model import PlayerState

MODES = ("clock", "music", "auto", "video")
LABELS = {"clock": "Heure", "music": "Musique", "auto": "Auto", "video": "Vidéo"}

CLOCK, MUSIC, IDLE, VIDEO = "clock", "music", "idle", "video"   # scènes


def next_mode(mode: str, video: bool = False) -> str:
    """Mode suivant (appui sur l'écran) : Heure → Musique → Auto → (Vidéo) → Heure.
    Le mode Vidéo n'est proposé que si une vidéo est prête."""
    cycle = MODES if video else MODES[:3]
    i = cycle.index(mode) if mode in cycle else -1
    return cycle[(i + 1) % len(cycle)]


class ModeController:
    def __init__(self, auto_delay_s: float = 10.0):
        self.auto_delay_s = auto_delay_s
        self._last_playing: float | None = None

    def scene(self, mode: str, state: PlayerState, now: float,
              idle: str = CLOCK, video: bool = False) -> str:
        """Scène à afficher. « now » : temps monotone en secondes. « idle » :
        écran du mode Auto sans musique (clock ou video). « video » : une
        vidéo prête est choisie."""
        if state.playing and state.has_track:
            self._last_playing = now
        rest = VIDEO if idle == VIDEO and video else CLOCK
        if mode == CLOCK:
            return CLOCK
        if mode == VIDEO:
            return VIDEO if video else CLOCK
        if mode == MUSIC:
            return MUSIC if state.has_track else IDLE
        # auto
        if state.playing and state.has_track:
            return MUSIC
        if (self._last_playing is not None and state.has_track
                and now - self._last_playing < self.auto_delay_s):
            return MUSIC
        return rest
