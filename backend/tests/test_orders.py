from datetime import datetime, timedelta

import pytest

from app.config import get_settings
from app.core.cart import add_to_cart
from app.core.errors import Blocked, Conflict, NotFound
from app.core.eta import IST
from app.core.orders import cancel_order, place_order, preview_order, track_order
from app.db.models import Dish

NOON = datetime(2026, 12, 25, 12, 0, tzinfo=IST)


def later(simulated_minutes: float) -> datetime:
    return NOON + timedelta(minutes=simulated_minutes / get_settings().simulation_speed)


@pytest.fixture
def ready_user(db, make_user, find_dish):
    """A user with one safe dish in the cart."""
    user = make_user(diet="nonveg", default_budget=5000)
    dish = find_dish(Dish.price < 500)
    add_to_cart(db, user, dish.id, now=NOON)
    return user, dish


def test_preview_then_place(db, ready_user):
    user, dish = ready_user
    preview = preview_order(db, user, NOON)
    assert preview.confirmation_id.startswith("cnf_")
    order = place_order(db, user, preview.confirmation_id, now=NOON)
    assert order.status == "PLACED"
    assert order.items[0].price == dish.price


def test_place_without_valid_confirmation_fails(db, ready_user):
    user, _ = ready_user
    with pytest.raises(NotFound):
        place_order(db, user, "cnf_made-up", now=NOON)


def test_confirmation_is_single_use(db, ready_user, find_dish):
    user, dish = ready_user
    preview = preview_order(db, user, NOON)
    place_order(db, user, preview.confirmation_id, now=NOON)
    add_to_cart(db, user, dish.id, now=NOON)
    with pytest.raises(Conflict) as error:
        place_order(db, user, preview.confirmation_id, now=NOON)
    assert error.value.code == "CONFIRMATION_USED"


def test_expired_confirmation_fails(db, ready_user):
    user, _ = ready_user
    preview = preview_order(db, user, NOON)
    with pytest.raises(Blocked) as error:
        place_order(db, user, preview.confirmation_id, now=NOON + timedelta(minutes=11))
    assert error.value.code == "CONFIRMATION_EXPIRED"


def test_changed_cart_invalidates_confirmation(db, ready_user):
    user, dish = ready_user
    preview = preview_order(db, user, NOON)
    add_to_cart(db, user, dish.id, now=NOON)  # quantity 1 -> 2
    with pytest.raises(Conflict) as error:
        place_order(db, user, preview.confirmation_id, now=NOON)
    assert error.value.code == "CART_CHANGED"


def test_other_users_confirmation_is_not_found(db, ready_user, make_user):
    user, _ = ready_user
    preview = preview_order(db, user, NOON)
    with pytest.raises(NotFound):
        place_order(db, make_user(), preview.confirmation_id, now=NOON)


def test_high_value_needs_second_confirmation(db, make_user, find_dish):
    user = make_user(diet="nonveg", default_budget=500)
    dish = find_dish(Dish.price >= 200)
    add_to_cart(db, user, dish.id, quantity=11, now=NOON)  # at least ₹2,200
    preview = preview_order(db, user, NOON)
    assert preview.requires_high_value_confirmation
    assert len(preview.warnings) == 2  # over the budget and over ₹2,000

    with pytest.raises(Blocked) as error:
        place_order(db, user, preview.confirmation_id, now=NOON)
    assert error.value.code == "HIGH_VALUE_NEEDS_CONFIRMATION"

    order = place_order(db, user, preview.confirmation_id, confirm_high_value=True, now=NOON)
    assert order.total >= 2200


def test_cart_is_cleared_after_ordering(db, ready_user):
    user, _ = ready_user
    place_order(db, user, preview_order(db, user, NOON).confirmation_id, now=NOON)
    with pytest.raises(Blocked) as error:
        preview_order(db, user, NOON)
    assert error.value.code == "CART_EMPTY"


def test_status_moves_through_the_lifecycle(db, ready_user):
    user, _ = ready_user
    order = place_order(db, user, preview_order(db, user, NOON).confirmation_id, now=NOON)
    oid = str(order.id)
    assert track_order(db, user, oid, later(0.5)).status == "PLACED"
    assert track_order(db, user, oid, later(1.5)).status == "ACCEPTED"
    assert track_order(db, user, oid, later(3)).status == "PREPARING"
    assert track_order(db, user, oid, later(order.eta_minutes - 0.5)).status == "OUT_FOR_DELIVERY"
    assert track_order(db, user, oid, later(order.eta_minutes)).status == "DELIVERED"


def test_cancel_allowed_early_refused_once_preparing(db, ready_user, find_dish):
    user, dish = ready_user
    order = place_order(db, user, preview_order(db, user, NOON).confirmation_id, now=NOON)
    assert cancel_order(db, user, str(order.id), later(0.5)).status == "CANCELLED"

    add_to_cart(db, user, dish.id, now=NOON)
    second = place_order(db, user, preview_order(db, user, NOON).confirmation_id, now=NOON)
    with pytest.raises(Blocked) as error:
        cancel_order(db, user, str(second.id), later(3))
    assert error.value.code == "ORDER_NOT_CANCELLABLE"


def test_orders_are_isolated(db, ready_user, make_user):
    user, _ = ready_user
    order = place_order(db, user, preview_order(db, user, NOON).confirmation_id, now=NOON)
    with pytest.raises(NotFound):
        track_order(db, make_user(), str(order.id), NOON)
    with pytest.raises(NotFound):
        track_order(db, user, "not-a-uuid", NOON)
        
def test_over_budget_needs_confirmation(db, make_user, find_dish):
    user = make_user(diet="nonveg", default_budget=300)
    dish = find_dish(Dish.price > 300, Dish.price < 700)
    add_to_cart(db, user, dish.id, now=NOON)
    preview = preview_order(db, user, NOON)
    assert preview.requires_budget_confirmation

    with pytest.raises(Blocked) as error:
        place_order(db, user, preview.confirmation_id, now=NOON)
    assert error.value.code == "OVER_BUDGET_NEEDS_CONFIRMATION"

    order = place_order(db, user, preview.confirmation_id, confirm_over_budget=True, now=NOON)
    assert order.total == dish.price


def test_within_budget_needs_no_extra_confirmation(db, ready_user):
    user, _ = ready_user  # budget 5000
    assert not preview_order(db, user, NOON).requires_budget_confirmation