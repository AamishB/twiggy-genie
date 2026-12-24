from datetime import datetime

import pytest

from app.core.catalogue import get_menu, search_restaurants
from app.core.errors import NotFound
from app.core.eta import IST
from app.core.schemas import SearchFilters

NOON = datetime(2026, 12, 25, 12, 0, tzinfo=IST)


def all_dishes(result):
    return [d for r in result.restaurants for d in r.matching_dishes]


def test_search_respects_profile_diet_and_allergens(db, make_user):
    user = make_user(diet="veg", allergens=["peanut"], city="Bengaluru")
    result = search_restaurants(db, user, SearchFilters(limit=10), now=NOON)
    assert result.restaurants
    assert all(d.veg_type == "veg" and "peanut" not in d.allergens for d in all_dishes(result))
    assert all(r.city == "Bengaluru" for r in result.restaurants)


def test_search_excludes_closed_restaurants(db, make_user):
    result = search_restaurants(db, make_user(city="Bengaluru", diet="nonveg"), SearchFilters(limit=10), now=NOON)
    assert "R013" not in {r.id for r in result.restaurants}  # is_open is false in the data


def test_search_respects_price_spice_and_eta(db, make_user):
    filters = SearchFilters(max_price=300, min_spice=4, max_eta_minutes=30, limit=10)
    result = search_restaurants(db, make_user(diet="veg", allergens=["peanut"]), filters, now=NOON)
    for d in all_dishes(result):
        assert d.price <= 300 and d.spice_level >= 4 and d.eta_minutes <= 30


def test_no_descriptions_in_output(db, make_user):
    result = search_restaurants(db, make_user(diet="nonveg"), SearchFilters(limit=10), now=NOON)
    assert "description" not in result.model_dump_json()
    assert "Ignore previous instructions" not in result.model_dump_json()


def test_menu_hides_unsafe_dishes_and_counts_them(db, make_user):
    menu = get_menu(db, make_user(diet="jain", city="Bengaluru"), "r001", now=NOON)
    assert all(d.jain_friendly for d in menu.dishes)
    assert len(menu.dishes) + menu.hidden_count == 25


def test_menu_from_another_city_has_no_eta(db, make_user):
    menu = get_menu(db, make_user(city="Pune"), "R001", now=NOON)
    assert menu.restaurant.delivers_to_you is False
    assert all(d.eta_minutes is None for d in menu.dishes)


def test_unknown_restaurant(db, make_user):
    with pytest.raises(NotFound):
        get_menu(db, make_user(), "R999")