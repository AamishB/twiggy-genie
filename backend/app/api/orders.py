import uuid

import anyio
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, DbSession
from app.core import orders
from app.core.errors import NotFound
from app.core.schemas import OrderOut, OrderPreview
from app.db.models import User
from app.db.session import SessionLocal

router = APIRouter(prefix="/api/orders", tags=["orders"])


class PlaceOrderIn(BaseModel):
    confirmation_id: str = Field(max_length=40)
    confirm_high_value: bool = False
    confirm_over_budget: bool = False


@router.post("/preview", response_model=OrderPreview)
def preview(user: CurrentUser, db: DbSession) -> OrderPreview:
    result = orders.preview_order(db, user)
    db.commit()
    return result


@router.post("", response_model=OrderOut, status_code=201)
def place(body: PlaceOrderIn, user: CurrentUser, db: DbSession) -> OrderOut:
    result = orders.place_order(
        db, user, body.confirmation_id, body.confirm_high_value, body.confirm_over_budget
    )
    db.commit()
    return result


@router.get("", response_model=list[OrderOut])
def list_mine(user: CurrentUser, db: DbSession) -> list[OrderOut]:
    return orders.list_orders(db, user)


@router.get("/{order_id}", response_model=OrderOut)
def track(order_id: str, user: CurrentUser, db: DbSession) -> OrderOut:
    return orders.track_order(db, user, order_id)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: str, user: CurrentUser, db: DbSession) -> OrderOut:
    result = orders.cancel_order(db, user, order_id)
    db.commit()
    return result

TERMINAL = {"DELIVERED", "CANCELLED"}


def _track(user_id: uuid.UUID, order_id: str) -> OrderOut:
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None:
            raise NotFound("ORDER_NOT_FOUND", f"No order with id {order_id}")
        return orders.track_order(db, user, order_id)


@router.get("/{order_id}/events")
async def order_events(order_id: str, user: CurrentUser) -> StreamingResponse:
    """Push the order's status to the browser whenever it changes, until it's delivered or cancelled."""
    user_id = user.id
    first = await anyio.to_thread.run_sync(_track, user_id, order_id)  # 404 before streaming starts

    async def stream():
        order, last = first, None
        while True:
            if order.status != last:
                yield f"event: status\ndata: {order.model_dump_json()}\n\n"
                last = order.status
            else:
                yield ": keep-alive\n\n"  # a comment line; stops proxies closing an idle stream
            if order.status in TERMINAL:
                yield "event: end\ndata: {}\n\n"
                return
            await anyio.sleep(2)
            order = await anyio.to_thread.run_sync(_track, user_id, order_id)

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )