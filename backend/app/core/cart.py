"""The cart and its guardrails. Every path that changes the cart goes through check_dish()."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.catalogue import dish_out, restaurant_summary
from app.core.errors import Blocked, Conflict, NotFound
from app.core.eta import delivery_eta
from app.core.rules import Constraints, effective_constraints, violations
from app.core.schemas import CartLine, CartOut
from app.db.models import CartItem, Dish, User

MAX_QUANTITY = 20
MAX_LINES = 15


def _load_items(db: Session, user: User) -> list[CartItem]:
    return list(
        db.scalars(
            select(CartItem)
            .where(CartItem.user_id == user.id)
            .options(selectinload(CartItem.dish).selectinload(Dish.restaurant))
            .order_by(CartItem.added_at)
        )
    )


def _raise_if_unsafe(dish: Dish, constraints: Constraints) -> None:
    reasons = violations(dish, constraints)
    if "allergen" in reasons:
        found = sorted(set(dish.allergens) & constraints.allergens)
        raise Blocked(
            "ALLERGEN_BLOCKED",
            f"{dish.name} contains {', '.join(found)}, which you avoid.",
            {"dish_id": dish.id, "allergens": found},
        )
    if "diet" in reasons:
        raise Blocked(
            "DIET_BLOCKED",
            f"{dish.name} doesn't fit a {constraints.diet} diet.",
            {"dish_id": dish.id, "veg_type": dish.veg_type, "diet": constraints.diet},
        )


def check_dish(
    db: Session,
    user: User,
    dish_id: str,
    avoid_allergens: list[str] | None = None,
    now: datetime | None = None,
) -> Dish:
    """The guardrail gate: the dish must exist, be safe for this user, deliverable and open."""
    dish = db.get(Dish, dish_id.strip().upper())
    if dish is None:
        raise NotFound("DISH_NOT_FOUND", f"No dish with id {dish_id}")

    _raise_if_unsafe(dish, effective_constraints(user, avoid=avoid_allergens))

    summary = restaurant_summary(user, dish.restaurant, now)
    if not summary.delivers_to_you:
        raise Blocked(
            "OUT_OF_DELIVERY_AREA",
            f"{dish.restaurant.name} is in {dish.restaurant.city} and doesn't deliver to {user.city}.",
        )
    if not summary.open_now:
        raise Blocked("RESTAURANT_CLOSED", f"{dish.restaurant.name} isn't taking orders right now.")
    return dish


def add_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    avoid_allergens: list[str] | None = None,
    now: datetime | None = None,
) -> CartOut:
    if not 1 <= quantity <= MAX_QUANTITY:
        raise Blocked("QUANTITY_LIMIT", f"Quantity must be between 1 and {MAX_QUANTITY}.")
    dish = check_dish(db, user, dish_id, avoid_allergens, now)

    items = _load_items(db, user)
    others = [i for i in items if i.dish.restaurant_id != dish.restaurant_id]
    if others:
        if not replace_cart:
            raise Conflict(
                "DIFFERENT_RESTAURANT",
                f"Your cart has items from {others[0].dish.restaurant.name}. "
                f"Set replace_cart to start a new cart from {dish.restaurant.name}.",
            )
        for item in items:
            db.delete(item)
        db.flush()
        items = []

    existing = next((i for i in items if i.dish_id == dish.id), None)
    if existing:
        if existing.quantity + quantity > MAX_QUANTITY:
            raise Blocked("QUANTITY_LIMIT", f"At most {MAX_QUANTITY} of one dish.")
        existing.quantity += quantity
    else:
        if len(items) >= MAX_LINES:
            raise Blocked("CART_FULL", f"A cart holds at most {MAX_LINES} different dishes.")
        db.add(CartItem(user_id=user.id, dish_id=dish.id, quantity=quantity))
    db.flush()
    return view_cart(db, user, now)


def update_cart_item(
    db: Session, user: User, dish_id: str, quantity: int, now: datetime | None = None
) -> CartOut:
    """Set a line's quantity. 0 removes it. Re-checks safety, since the profile may have changed."""
    item = db.get(CartItem, (user.id, dish_id.strip().upper()))
    if item is None:
        raise NotFound("NOT_IN_CART", f"{dish_id} isn't in your cart.")
    if quantity == 0:
        db.delete(item)
    else:
        if not 1 <= quantity <= MAX_QUANTITY:
            raise Blocked("QUANTITY_LIMIT", f"Quantity must be between 0 and {MAX_QUANTITY}.")
        check_dish(db, user, item.dish_id, now=now)
        item.quantity = quantity
    db.flush()
    return view_cart(db, user, now)


def clear_cart(db: Session, user: User) -> CartOut:
    for item in _load_items(db, user):
        db.delete(item)
    db.flush()
    return view_cart(db, user)


def view_cart(db: Session, user: User, now: datetime | None = None) -> CartOut:
    """The cart, with every line re-checked against the user's current profile."""
    items = _load_items(db, user)
    if not items:
        return CartOut(
            restaurant=None, lines=[], item_count=0, subtotal=0,
            eta_minutes=None, problems=[], ready_to_order=False,
        )

    restaurant = items[0].dish.restaurant
    summary = restaurant_summary(user, restaurant, now)
    constraints = effective_constraints(user)

    lines = []
    for item in items:
        codes = {"allergen": "ALLERGEN_BLOCKED", "diet": "DIET_BLOCKED"}
        problems = [codes[r] for r in violations(item.dish, constraints)]
        lines.append(
            CartLine(
                dish=dish_out(item.dish, summary),
                quantity=item.quantity,
                line_total=item.dish.price * item.quantity,
                problems=problems,
            )
        )

    cart_problems = []
    if not summary.delivers_to_you:
        cart_problems.append("OUT_OF_DELIVERY_AREA")
    if not summary.open_now:
        cart_problems.append("RESTAURANT_CLOSED")

    eta = (
        delivery_eta(max(i.dish.prep_minutes for i in items), summary.distance_km)
        if summary.delivers_to_you
        else None
    )
    return CartOut(
        restaurant=summary,
        lines=lines,
        item_count=sum(i.quantity for i in items),
        subtotal=sum(line.line_total for line in lines),
        eta_minutes=eta,
        problems=cart_problems,
        ready_to_order=not cart_problems and all(not line.problems for line in lines),
    )