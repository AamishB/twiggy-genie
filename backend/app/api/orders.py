from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, DbSession
from app.core import orders
from app.core.schemas import OrderOut, OrderPreview

router = APIRouter(prefix="/api/orders", tags=["orders"])


class PlaceOrderIn(BaseModel):
    confirmation_id: str = Field(max_length=40)
    confirm_high_value: bool = False


@router.post("/preview", response_model=OrderPreview)
def preview(user: CurrentUser, db: DbSession) -> OrderPreview:
    result = orders.preview_order(db, user)
    db.commit()
    return result


@router.post("", response_model=OrderOut, status_code=201)
def place(body: PlaceOrderIn, user: CurrentUser, db: DbSession) -> OrderOut:
    result = orders.place_order(db, user, body.confirmation_id, body.confirm_high_value)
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