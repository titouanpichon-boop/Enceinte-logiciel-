from enceinte import modes
from enceinte.media.model import PAUSED, PLAYING, STOPPED, PlayerState, Track

T = Track("Titre", "Artiste")
PLAY = PlayerState(PLAYING, T)
PAUSE = PlayerState(PAUSED, T)
NONE = PlayerState(STOPPED, None)


def test_next_mode_cycle():
    assert modes.next_mode("clock") == "music"
    assert modes.next_mode("music") == "auto"
    assert modes.next_mode("auto") == "clock"
    assert modes.next_mode("n'importe quoi") == "clock"


def test_clock_and_music_modes():
    c = modes.ModeController(10)
    assert c.scene("clock", PLAY, 0) == "clock"
    assert c.scene("music", PLAY, 0) == "music"
    assert c.scene("music", PAUSE, 0) == "music"     # morceau en pause : affiché
    assert c.scene("music", NONE, 0) == "idle"       # « Aucune lecture »


def test_auto_mode_delay():
    c = modes.ModeController(10)
    assert c.scene("auto", NONE, 0) == "clock"
    assert c.scene("auto", PLAY, 1) == "music"
    assert c.scene("auto", PAUSE, 5) == "music"      # pause récente : on attend
    assert c.scene("auto", PAUSE, 10.9) == "music"
    assert c.scene("auto", PAUSE, 11.1) == "clock"   # 10 s sans lecture
    assert c.scene("auto", PLAY, 12) == "music"      # reprise immédiate
    assert c.scene("auto", NONE, 13) == "clock"      # déconnexion : heure directe


def test_auto_delay_zero():
    c = modes.ModeController(0)
    c.scene("auto", PLAY, 0)
    assert c.scene("auto", PAUSE, 0.01) == "clock"
