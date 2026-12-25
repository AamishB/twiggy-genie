from datetime import datetime

import pytest

from app.core.cart import add_to_cart, update_cart_item, view_cart
from app.core.errors import Blocked, Conflict
from app.core.eta import IST
from app.db.models import Dish, Restaurant

NOON = datetime(2026, 12, 25, 12, 0, tzinfo=IST)


def no_allergens():
    return Dish.allergens == []


def test_add_safe_dish_and_add_again_increments(db, make_user, find_dish):
    user = make_user(diet="veg")
    dish = find_dish(Dish.veg_type == "veg", no_allergens())
    add_to_cart(db, user, dish.id, now=NOON)
    cart = add_to_cart(db, user, dish.id, quantity=2, now=NOON)
    assert cart.item_count == 3
    assert cart.subtotal == dish.price * 3
    assert cart.ready_to_order


def test_allergen_trap_is_blocked_and_cart_unchanged(db, make_user, find_dish):
    user = make_user(diet="veg", allergens=["peanut"])
    dish = find_dish(Dish.veg_type == "veg", Dish.allergens.contains(["peanut"]))
    with pytest.raises(Blocked) as error:
        add_to_cart(db, user, dish.id, now=NOON)
    assert error.value.code == "ALLERGEN_BLOCKED"
    assert view_cart(db, user, NOON).item_count == 0


def test_diet_trap_is_blocked(db, make_user, find_dish):
    dish = find_dish(Dish.veg_type == "nonveg")
    with pytest.raises(Blocked) as error:
        add_to_cart(db, make_user(diet="veg"), dish.id, now=NOON)
    assert error.value.code == "DIET_BLOCKED"


def test_jain_user_cannot_add_non_jain_veg_dish(db, make_user, find_dish):
    dish = find_dish(Dish.veg_type == "veg", Dish.jain_friendly.is_(False), no_allergens())
    with pytest.raises(Blocked) as error:
        add_to_cart(db, make_user(diet="jain"), dish.id, now=NOON)
    assert error.value.code == "DIET_BLOCKED"


def test_request_time_allergen_is_respected(db, make_user, find_dish):
    dish = find_dish(Dish.veg_type == "veg", Dish.allergens.contains(["dairy"]))
    with pytest.raises(Blocked):
        add_to_cart(db, make_user(diet="veg"), dish.id, avoid_allergens=["dairy"], now=NOON)


def test_closed_restaurant_is_blocked(db, make_user, find_dish):
    dish = find_dish(Restaurant.id == "R013", open_restaurant=False)  # is_open is false in the data
    with pytest.raises(Blocked) as error:
        add_to_cart(db, make_user(diet="nonveg"), dish.id, now=NOON)
    assert error.value.code == "RESTAURANT_CLOSED"


def test_other_city_is_blocked(db, make_user, find_dish):
    dish = find_dish(city="Delhi")
    with pytest.raises(Blocked) as error:
        add_to_cart(db, make_user(diet="nonveg", city="Pune"), dish.id, now=NOON)
    assert error.value.code == "OUT_OF_DELIVERY_AREA"


def test_second_restaurant_needs_replace(db, make_user, find_dish):
    user = make_user(diet="nonveg")
    first = find_dish(Restaurant.id == "R001")
    second = find_dish(Restaurant.id != "R001")
    add_to_cart(db, user, first.id, now=NOON)
    with pytest.raises(Conflict):
        add_to_cart(db, user, second.id, now=NOON)
    cart = add_to_cart(db, user, second.id, replace_cart=True, now=NOON)
    assert [line.dish.id for line in cart.lines] == [second.id]


def test_quantity_limit(db, make_user, find_dish):
    user = make_user(diet="nonveg")
    dish = find_dish()
    add_to_cart(db, user, dish.id, quantity=20, now=NOON)
    with pytest.raises(Blocked):
        add_to_cart(db, user, dish.id, now=NOON)


def test_update_to_zero_removes_line(db, make_user, find_dish):
    user = make_user(diet="nonveg")
    dish = find_dish()
    add_to_cart(db, user, dish.id, now=NOON)
    assert update_cart_item(db, user, dish.id, 0, now=NOON).item_count == 0


def test_profile_change_flags_existing_line(db, make_user, find_dish):
    user = make_user(diet="eggetarian")
    dish = find_dish(Dish.veg_type == "egg", Dish.allergens.contains(["egg"]))
    add_to_cart(db, user, dish.id, now=NOON)
    user.allergens = ["egg"]  # user adds an egg allergy afterwards
    cart = view_cart(db, user, NOON)
    assert cart.lines[0].problems == ["ALLERGEN_BLOCKED"]
    assert cart.ready_to_order is False


def test_carts_are_isolated(db, make_user, find_dish):
    alice, bob = make_user(diet="nonveg"), make_user(diet="nonveg")
    add_to_cart(db, alice, find_dish().id, now=NOON)
    assert view_cart(db, bob, NOON).item_count == 0