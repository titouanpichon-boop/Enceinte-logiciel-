import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame
import pytest

from enceinte.display.watch import pixelfont


def test_text_bitmap_shapes():
    assert pixelfont.text_bitmap("7").shape == (pixelfont.ROWS, pixelfont.COLS)
    assert pixelfont.text_bitmap("12").shape == (pixelfont.ROWS, 2 * pixelfont.COLS + 1)
    for d in "0123456789":
        assert pixelfont.glyph(d).any()


@pytest.fixture(scope="module")
def scene():
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1, 1))
    from enceinte.display.scenes.clock import ClockScene
    return ClockScene(300)


def test_dial_cache_per_hour(scene):
    a = scene.dial_for(9)
    assert scene.dial_for(9) is a           # même heure : cache
    assert scene.dial_for(21) is not a      # p.m. : autre cadran


def test_render_has_red_dial_and_black_corners(scene):
    from datetime import datetime
    scene.update(datetime(2026, 12, 7, 15, 42), 0)
    surf = pygame.Surface((300, 300))
    scene.draw(surf)
    arr = pygame.surfarray.array3d(surf)
    assert tuple(arr[0, 0]) == (0, 0, 0)                 # coin hors boîtier
    dial = arr[60:240, 60:240].reshape(-1, 3).astype(int)
    red = (dial[:, 0] > 120) & (dial[:, 1] < 80)
    silver = (abs(dial[:, 0] - dial[:, 2]) < 20) & (dial[:, 1] > 120)
    assert red.mean() > 0.3          # cadran rouge
    assert silver.mean() > 0.15      # tuiles argent de la mosaïque
