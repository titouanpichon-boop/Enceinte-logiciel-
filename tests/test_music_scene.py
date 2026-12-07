import dataclasses
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from enceinte.media.fake_player import FakeLyrics, FakePlayer
from enceinte.media.lyrics import parse_lrc
from enceinte.media.model import PLAYING, PlayerState, Track
from enceinte.media.service import MediaSnapshot


@pytest.fixture(scope="module", autouse=True)
def display():
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1, 1))


def snap_for(index, pos_ms, lyrics=True, cover=True, version=1):
    p = FakePlayer(start_index=index, start_ms=pos_ms)
    st = dataclasses.replace(p.snapshot(), rate=0.0)
    return MediaSnapshot(st, p.cover_bytes(st.track) if cover else None, True,
                         FakeLyrics().fetch(st.track) if lyrics else None, True, version)


def render(scene, steps=60):
    for _ in range(steps):
        scene.update(None, 1 / 30)
    surf = pygame.Surface((300, 300))
    scene.draw(surf)
    return surf


def test_layouts():
    from enceinte.display.scenes.music import MusicScene
    s = MusicScene(300)
    s.set_media(snap_for(0, 33_000))
    render(s)
    assert s._layout == "lyrics" and s.idx >= 0
    s2 = MusicScene(300)
    s2.set_media(snap_for(0, 33_000), lyrics_enabled=False)
    render(s2)
    assert s2._layout == "cover"


def test_current_line_follows_position():
    from enceinte.display.scenes.music import MusicScene
    s = MusicScene(300)
    s.set_media(snap_for(0, 31_000))
    render(s, 10)
    lyr = FakeLyrics().fetch(FakePlayer().snapshot().track)
    assert lyr.lines[s.idx][1] == "Lumière d'hiver, reste encore"


def test_scroll_settles_then_idle():
    from enceinte.display.scenes.music import MusicScene
    s = MusicScene(300)
    s.set_media(snap_for(0, 31_000))
    render(s, 120)
    assert s.update(None, 1 / 30) is False   # rien ne bouge : pas de redessin


def test_long_title_marquee_and_generated_cover():
    from enceinte.display.scenes.music import MusicScene
    s = MusicScene(300)
    s.set_media(snap_for(1, 5_000, lyrics=False, cover=False))
    render(s, 5)
    assert s.marquee
    assert s.update(None, 1 / 30) is True    # le titre défile


def test_track_change_requests_fade():
    from enceinte.display.scenes.music import MusicScene
    s = MusicScene(300)
    s.set_media(snap_for(0, 1000))
    assert s.wants_fade is False             # premier affichage : pas de fondu
    s.set_media(snap_for(2, 1000))
    assert s.wants_fade is True


def test_empty_lyric_line_and_bad_cover():
    from enceinte.display.scenes.music import MusicScene
    t = Track("Instrumental", "Quelqu'un", "", 60_000)
    st = PlayerState(PLAYING, t, 3000, rate=0.0)
    lyr = parse_lrc("[00:01.00]\n[00:05.00]Fin")
    s = MusicScene(300)
    s.set_media(MediaSnapshot(st, b"pas une image", True, lyr, True, 1))
    render(s)                                 # pas d'exception, pochette générée


def test_idle_scene():
    from enceinte.display.scenes.idle import IdleScene
    s = IdleScene(300)
    assert s.update(None, 0) is True
    assert s.update(None, 0) is False


def test_pause_blurs_screen_progressively():
    import numpy as np
    from enceinte.display.scenes.music import MusicScene
    from enceinte.media.model import PAUSED

    s = MusicScene(300)
    playing = snap_for(0, 33_000)
    s.set_media(playing)
    sharp = pygame.surfarray.array3d(render(s, 90)).astype(int)
    paused = MediaSnapshot(dataclasses.replace(playing.state, status=PAUSED), playing.cover,
                           True, playing.lyrics, True, 1)
    s.set_media(paused)
    assert s.update(None, 1 / 30) is True            # transition en cours
    blurred = pygame.surfarray.array3d(render(s, 30)).astype(int)
    assert s.update(None, 1 / 30) is False           # flou posé : plus de redessin
    # le flou lisse l'image : beaucoup moins de contraste entre pixels voisins
    def detail(a):
        return np.abs(np.diff(a, axis=0)).mean()
    assert detail(blurred) < 0.5 * detail(sharp)
    s.set_media(playing)                             # reprise : redevient net
    again = pygame.surfarray.array3d(render(s, 30)).astype(int)
    assert detail(again) > 0.9 * detail(sharp)
