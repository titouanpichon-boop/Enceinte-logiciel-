from enceinte import timeutil


def test_hour12():
    assert [timeutil.hour12(h) for h in (0, 1, 11, 12, 13, 23)] == [12, 1, 11, 12, 1, 11]


def test_meridiem():
    assert timeutil.meridiem(0) == "a.m."
    assert timeutil.meridiem(11) == "a.m."
    assert timeutil.meridiem(12) == "p.m."
    assert timeutil.meridiem(23) == "p.m."


def test_short_label():
    assert timeutil.short_label(10, 9) == "10:09 a.m."
    assert timeutil.short_label(15, 42) == "3:42 p.m."
    assert timeutil.short_label(0, 5) == "12:05 a.m."
    assert timeutil.short_label(12, 0) == "12:00 p.m."


def test_now_bad_timezone_falls_back():
    assert timeutil.now("Nulle/Part").tzinfo is not None
