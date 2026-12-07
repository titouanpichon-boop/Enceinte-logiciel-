import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame
import pytest

from enceinte.display.watch import pixelfont


def test_text_bitmap_shapes():
    assert pixelfont.text_bitmap("7").shape == (pixelfont.ROWS, pixelfont.COLS)
    assert pixelfont.text_bitmap("12").shape == (pixelfont.ROWS, 4 + 1 + 6)  # « 1 » rogné
    for d in "0123456789":
        assert pixelfont.glyph(d).any()


@pytest.fixture(scope="module")
def scene():
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((1, 1))
    from enceinte.display.scenes.clock import ClockScene
    return ClockScene(300)


def test_face_cache_per_hour(scene):
    a = scene.face_for(9)
    assert scene.face_for(9) is a           # même heure : cache
    assert scene.face_for(21) is a          # 9 p.m. : même chiffre, même image
    assert scene.face_for(10) is not a


def test_redraw_once_per_minute(scene):
    from datetime import datetime
    scene.update(datetime(2026, 12, 7, 10, 9, 0), 0)
    assert scene.update(datetime(2026, 12, 7, 10, 9, 30), 0) is False
    assert scene.update(datetime(2026, 12, 7, 10, 10, 0), 0) is True


def test_bg_color_changes():
    from enceinte.display.scenes.clock import ClockScene
    navy = ClockScene(300, bg_color="#14213D")
    arr = _render(navy, 3)
    r, g, b = arr[150, 20]                   # haut du carré, hors chiffre
    assert b > r and b > g


def _render(scene, hour):
    from datetime import datetime
    scene.update(datetime(2026, 12, 7, hour, 42), 0)
    surf = pygame.Surface((300, 300))
    scene.draw(surf)
    return pygame.surfarray.array3d(surf).astype(int)


def test_full_red_background_and_tiles(scene):
    arr = _render(scene, 15)
    r, g, b = arr[2, 2]                      # coin : rouge (plus de boîtier)
    assert r > 100 and g < 60 and b < 70
    px = arr.reshape(-1, 3)
    red = (px[:, 0] > 120) & (px[:, 1] < 80)
    tiles = px[:, 1] > 120
    assert red.mean() > 0.5
    assert tiles.mean() > 0.1


def test_digits_are_centered(scene):
    for hour in (10, 12, 3, 7):
        arr = _render(scene, hour)[:, :250]   # sans la ligne a.m./p.m.
        xs, ys = np.where(arr[:, :, 1] > 120)  # pixels des tuiles (x, y)
        cx = (xs.min() + xs.max()) / 2
        assert abs(cx - 150) < 6, (hour, cx)


def test_tile_color_changes(scene):
    from enceinte.display.scenes.clock import ClockScene
    gold = ClockScene(300, "#E2B85A")
    arr = _render(gold, 3)
    xs, ys = np.where(arr[:, :, 1] > 100)
    r, g, b = arr[xs, ys].mean(axis=0)
    assert r > g > b + 40                    # tuiles dorées, pas grises


def test_parse_color():
    from enceinte.display.watch.face import parse_color
    assert parse_color("#ff8000") == (255, 128, 0)
    assert parse_color("00FF00") == (0, 255, 0)
    assert parse_color("pas une couleur") == parse_color("#F3E7D3")


def test_mosaic_memory_is_bounded():
    """Le Pi Zero 2 W n'a que 512 Mo : le cadran est calculé par bandes."""
    import tracemalloc

    from enceinte.display.watch.face import build_mosaic
    from enceinte.display.watch.pixelfont import text_bitmap

    tracemalloc.start()
    build_mosaic(600, text_bitmap("10"))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert peak < 40 * 1024 * 1024
