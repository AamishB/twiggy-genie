"""Preview, confirmation, placing, tracking and cancelling orders."""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.core.cart import clear_cart, view_cart
from app.core.errors import Blocked, Conflict, NotFound
from app.core.schemas import (
    CartOut,
    DeliveryTo,
    OrderItemOut,
    OrderOut,
    OrderPreview,
    TimelineStep,
)
from app.core.security import utcnow
from app.db.models import Confirmation, Order, OrderItem, User

CONFIRMATION_TTL = timedelta(minutes=10)
HIGH_VALUE_LIMIT = 2000  # rupees; above this the user must confirm the amount again
CANCELLABLE = {"PLACED", "ACCEPTED"}


# ---------- Confirmation ----------

def _fingerprint(cart: CartOut) -> str:
    """Any change to restaurant, dishes, quantities or prices changes this hash."""
    parts = [cart.restaurant.id] + [
        f"{line.dish.id}:{line.quantity}:{line.dish.price}"
        for line in sorted(cart.lines, key=lambda line: line.dish.id)
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _require_ready(cart: CartOut) -> None:
    if not cart.lines:
        raise Blocked("CART_EMPTY", "Your cart is empty.")
    if not cart.ready_to_order:
        problems = list(cart.problems) + [
            f"{line.dish.name}: {', '.join(line.problems)}" for line in cart.lines if line.problems
        ]
        raise Blocked(
            "CART_NOT_READY", "This cart can't be ordered: " + "; ".join(problems), {"problems": problems}
        )


def preview_order(db: Session, user: User, now: datetime | None = None) -> OrderPreview:
    now = now or utcnow()
    cart = view_cart(db, user, now)
    _require_ready(cart)

    confirmation = Confirmation(
        id="cnf_" + secrets.token_urlsafe(16),
        user_id=user.id,
        cart_hash=_fingerprint(cart),
        total=cart.subtotal,
        created_at=now,
        expires_at=now + CONFIRMATION_TTL,
    )
    db.add(confirmation)
    db.flush()

    high_value = cart.subtotal > HIGH_VALUE_LIMIT
    warnings = []
    if cart.subtotal > user.default_budget:
        warnings.append(f"Total ₹{cart.subtotal} is above your usual budget of ₹{user.default_budget}.")
    if high_value:
        warnings.append(
            f"Total ₹{cart.subtotal} is above ₹{HIGH_VALUE_LIMIT}. The user must confirm this amount explicitly."
        )
    return OrderPreview(
        cart=cart,
        total=cart.subtotal,
        delivery_to=DeliveryTo(city=user.city, area=user.area, address_line=user.address_line),
        confirmation_id=confirmation.id,
        expires_at=confirmation.expires_at,
        requires_high_value_confirmation=high_value,
        warnings=warnings,
        requires_budget_confirmation=cart.subtotal > user.default_budget and not high_value,
    )


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    confirm_high_value: bool = False,
    confirm_over_budget: bool = False,
    now: datetime | None = None,
) -> OrderOut:
    now = now or utcnow()
    confirmation = db.scalar(
        select(Confirmation)
        .where(Confirmation.id == confirmation_id.strip(), Confirmation.user_id == user.id)
        .with_for_update()  # lock the row: two simultaneous calls can't both use it
    )
    if confirmation is None:
        raise NotFound("CONFIRMATION_NOT_FOUND", "Unknown confirmation id. Call preview_order first.")
    if confirmation.used_at is not None:
        raise Conflict("CONFIRMATION_USED", "This confirmation was already used. Call preview_order again.")
    if confirmation.expires_at <= now:
        raise Blocked("CONFIRMATION_EXPIRED", "This confirmation has expired. Call preview_order again.")

    cart = view_cart(db, user, now)
    _require_ready(cart)  # still safe, open and deliverable right now
    if _fingerprint(cart) != confirmation.cart_hash:
        raise Conflict(
            "CART_CHANGED",
            "The cart changed after the preview. Show the user the new preview and ask again.",
        )
    if cart.subtotal > HIGH_VALUE_LIMIT and not confirm_high_value:
        raise Blocked(
            "HIGH_VALUE_NEEDS_CONFIRMATION",
            f"The total is ₹{cart.subtotal}, above ₹{HIGH_VALUE_LIMIT}. Ask the user to confirm this "
            "amount, then call place_order again with confirm_high_value set to true.",
            {"total": cart.subtotal},
        )
    if cart.subtotal > user.default_budget and not (confirm_over_budget or confirm_high_value):
        raise Blocked(
            "OVER_BUDGET_NEEDS_CONFIRMATION",
            f"The total is ₹{cart.subtotal}, above the user's budget of ₹{user.default_budget}. "
            "Ask the user to confirm this amount, then call place_order again with confirm_over_budget set to true.",
            {"total": cart.subtotal, "budget": user.default_budget},
        )

    prep = max(line.dish.prep_minutes for line in cart.lines)
    order = Order(
        user_id=user.id,
        restaurant_id=cart.restaurant.id,
        total=cart.subtotal,
        prep_minutes=prep,
        travel_minutes=cart.eta_minutes - prep,
        delivery_city=user.city,
        delivery_area=user.area,
        address_line=user.address_line,
        placed_at=now,
    )
    order.items = [
        OrderItem(dish_id=line.dish.id, name=line.dish.name, price=line.dish.price, quantity=line.quantity)
        for line in cart.lines
    ]
    db.add(order)
    confirmation.used_at = now
    clear_cart(db, user)
    db.flush()
    return order_out(order, now)


# ---------- Simulator ----------

def _schedule(order: Order) -> list[tuple[str, int]]:
    """(status, simulated minutes after placing)."""
    return [
        ("PLACED", 0),
        ("ACCEPTED", 1),
        ("PREPARING", 2),
        ("OUT_FOR_DELIVERY", order.prep_minutes),
        ("DELIVERED", order.prep_minutes + order.travel_minutes),
    ]


def _real_time(order: Order, simulated_minutes: float) -> datetime:
    return order.placed_at + timedelta(minutes=simulated_minutes / get_settings().simulation_speed)


def order_out(order: Order, now: datetime | None = None) -> OrderOut:
    now = now or utcnow()
    current_end = order.cancelled_at or now
    timeline = [
        TimelineStep(status=status, at=_real_time(order, minutes), reached=_real_time(order, minutes) <= current_end)
        for status, minutes in _schedule(order)
    ]
    reached = [step.status for step in timeline if step.reached]
    status = "CANCELLED" if order.cancelled_at else reached[-1]
    if order.cancelled_at:
        timeline.append(TimelineStep(status="CANCELLED", at=order.cancelled_at, reached=True))

    eta = order.prep_minutes + order.travel_minutes
    return OrderOut(
        id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name,
        items=[OrderItemOut(dish_id=i.dish_id, name=i.name, price=i.price, quantity=i.quantity) for i in order.items],
        total=order.total,
        status=status,
        placed_at=order.placed_at,
        eta_minutes=eta,
        arrives_at=_real_time(order, eta),
        cancellable=status in CANCELLABLE,
        timeline=timeline,
    )


# ---------- Tracking and cancelling ----------

def _get_order(db: Session, user: User, order_id: str) -> Order:
    try:
        key = uuid.UUID(str(order_id).strip())
    except ValueError:
        raise NotFound("ORDER_NOT_FOUND", f"No order with id {order_id}") from None
    order = db.scalar(
        select(Order)
        .where(Order.id == key, Order.user_id == user.id)  # only your own orders
        .options(selectinload(Order.items), selectinload(Order.restaurant))
    )
    if order is None:
        raise NotFound("ORDER_NOT_FOUND", f"No order with id {order_id}")
    return order


def track_order(db: Session, user: User, order_id: str, now: datetime | None = None) -> OrderOut:
    return order_out(_get_order(db, user, order_id), now)


def list_orders(db: Session, user: User, now: datetime | None = None, limit: int = 10) -> list[OrderOut]:
    orders = db.scalars(
        select(Order)
        .where(Order.user_id == user.id)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .order_by(Order.placed_at.desc())
        .limit(limit)
    )
    return [order_out(order, now) for order in orders]


def cancel_order(db: Session, user: User, order_id: str, now: datetime | None = None) -> OrderOut:
    now = now or utcnow()
    order = _get_order(db, user, order_id)
    current = order_out(order, now)
    if not current.cancellable:
        raise Blocked(
            "ORDER_NOT_CANCELLABLE",
            f"The order is already {current.status.lower().replace('_', ' ')} and can't be cancelled.",
        )
    order.cancelled_at = now
    db.flush()
    return order_out(order, now)