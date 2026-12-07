from enceinte import timeutil


def test_hour12():
    assert [timeutil.hour12(h) for h in (0, 1, 11, 12, 13, 23)] == [12, 1, 11, 12, 1, 11]


def test_meridiem():
    assert timeutil.meridiem(0) == "a.m."
    assert timeutil.meridiem(11) == "a.m."
    assert timeutil.meridiem(12) == "p.m."
    assert timeutil.meridiem(23) == "p.m."


def test_hand_angles():
    assert timeutil.hand_angles(0, 0) == (0.0, 0.0)
    assert timeutil.hand_angles(3, 0) == (90.0, 0.0)
    h, m = timeutil.hand_angles(15, 30)
    assert (h, m) == (105.0, 180.0)
    # mouvement continu de l'aiguille des minutes avec les secondes
    _, m = timeutil.hand_angles(10, 9, 30)
    assert abs(m - 57.0) < 1e-9


def test_now_bad_timezone_falls_back():
    assert timeutil.now("Nulle/Part").tzinfo is not None
