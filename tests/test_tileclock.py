"""Heure « HH:MM » en tuiles animées."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from datetime import datetime

import numpy as np
import pygame
import pytest

from enceinte.config import Config
from enceinte.display.scenes.tileclock import TileClockScene, hhmm
from enceinte.display.watch import tiles


@pytest.fixture(scope="module", autouse=True)
def display():
    pygame.display.init()
    pygame.font.init()
    yield


def test_hhmm_format():
    assert hhmm(datetime(2026, 12, 12, 15, 42), False) == "0342"
    assert hhmm(datetime(2026, 12, 12, 15, 42), True) == "1542"
    assert hhmm(datetime(2026, 12, 12, 0, 5), False) == "1205"
    assert hhmm(datetime(2026, 12, 12, 0, 5), True) == "0005"


def test_masks():
    m = tiles.digits_mask("1111")
    assert m.shape == (tiles.ROWS, tiles.COLS)
    assert not (m & tiles.colon_mask()).any()
    assert tiles.colon_mask().sum() == 2
    assert (tiles.digits_mask("8888") | tiles.colon_mask()).sum() <= tiles._cells().sum()


def test_animator_wave():
    a = tiles.TileAnimator()
    a.set_target(tiles.digits_mask("0000"), 0.0)
    a.step(0.05)
    left = [lvl for (r, c), lvl in a.levels.items() if c < 3]
    right = [lvl for (r, c), lvl in a.levels.items() if c > 9]
    assert left and not right                 # la vague part de la gauche
    a.step(2.0)
    assert not a.busy
    assert set(a.levels) == {tuple(x) for x in np.argwhere(tiles.digits_mask("0000"))}
    a.set_target(tiles.digits_mask("0001"), 3.0)   # une minute passe : seules les tuiles changées bougent
    a.step(3.05)
    assert a.busy
    a.step(5.0)
    assert set(a.levels) == {tuple(x) for x in np.argwhere(tiles.digits_mask("0001"))}


def test_scene_draws_digits_and_blinks():
    s = TileClockScene(200, height=340)
    s.settle(datetime(2026, 12, 12, 15, 42, 0, 100_000))
    assert s._label == "p.m."
    surf = pygame.Surface((200, 340))
    s.draw(surf)
    px = pygame.surfarray.array3d(surf)
    assert px.max() > 200                     # tuiles claires sur fond rouge
    on = {c for c, lvl in s.anim.levels.items() if lvl > 0.5}
    assert set(tiles.COLON) <= on            # deux points allumés (1re demi-seconde)
    # demi-seconde suivante : les deux points s'éteignent (fondu)
    s.update(datetime(2026, 12, 12, 15, 42, 0, 700_000), 0.03)
    import time
    t = time.monotonic()
    s.anim.step(t + 1)
    assert not (set(tiles.COLON) & {c for c, lvl in s.anim.levels.items() if lvl > 0.5})


def test_config_clock_settings(tmp_path):
    cfg = Config(tmp_path / "c.json")
    assert cfg["clock_style"] == "hhmm" and cfg["clock_24h"] is False
    assert cfg.update(clock_style="hour", clock_24h=1)["clock_style"] == "hour"
    assert cfg.update(clock_style="disco")["clock_style"] == "hhmm"


def test_app_switches_clock_style(tmp_path):
    from enceinte.display.app import DisplayApp, parse_args
    from enceinte.display.scenes.clock import ClockScene
    app = DisplayApp(parse_args(["--dev", "--config", str(tmp_path / "c.json"),
                                 "--socket", str(tmp_path / "s.sock")]))
    try:
        assert isinstance(app.scenes["clock"], TileClockScene)
        app.apply_changes({"clock_style": "hour"})
        assert isinstance(app.scenes["clock"], ClockScene)
        app.apply_changes({"clock_style": "hhmm", "clock_24h": True})
        assert app.scenes["clock"].use_24h is True
    finally:
        app.close()
