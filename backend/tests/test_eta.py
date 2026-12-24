from datetime import datetime

import pytest

from app.core.eta import IST, delivery_eta, haversine_km, is_open_now, travel_minutes


def at(hour, minute=0):
    return datetime(2026, 12, 25, hour, minute, tzinfo=IST)


def test_one_degree_of_latitude_is_about_111_km():
    assert haversine_km((12.0, 77.0), (13.0, 77.0)) == pytest.approx(111.2, abs=0.5)


def test_travel_rounds_up():
    assert travel_minutes(0.01) == 1


def test_eta_adds_prep_and_travel():
    assert delivery_eta(10, 0) == 10


@pytest.mark.parametrize(
    ("now", "expected"),
    [(at(23), True), (at(1, 30), True), (at(2), False), (at(12), False), (at(18), True)],
)
def test_hours_that_cross_midnight(now, expected):
    assert is_open_now(True, "18:00-02:00", now) is expected


def test_closed_flag_wins_over_hours():
    assert is_open_now(False, "10:00-23:00", at(12)) is False