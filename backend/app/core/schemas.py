import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.core.domain import Allergen, City, Diet


class SearchFilters(BaseModel):
    query: str | None = Field(None, max_length=60, description="Words to find in dish names or cuisine, e.g. 'paneer'")
    cuisine: str | None = Field(None, max_length=40)
    city: City | None = Field(None, description="Defaults to the user's city")
    diet: Diet | None = Field(None, description="Can only make the profile diet stricter")
    avoid_allergens: list[Allergen] = Field(default_factory=list, description="Added to the profile's allergens")
    max_price: int | None = Field(None, gt=0, description="Maximum price per dish, in rupees")
    min_spice: int | None = Field(None, ge=0, le=5)
    max_spice: int | None = Field(None, ge=0, le=5)
    min_rating: float | None = Field(None, ge=0, le=5)
    max_eta_minutes: int | None = Field(None, gt=0)
    include_closed: bool = False
    limit: int = Field(5, ge=1, le=10)


class DishOut(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int | None  # None when the restaurant doesn't deliver to the user


class RestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    open_now: bool
    open_hours: str
    distance_km: float
    delivers_to_you: bool


class RestaurantResult(RestaurantSummary):
    fastest_eta_minutes: int | None
    matching_count: int
    matching_dishes: list[DishOut]  # the top 3


class AppliedConstraints(BaseModel):
    city: str
    diet: str
    avoid_allergens: list[str]


class SearchResult(BaseModel):
    applied: AppliedConstraints  # tells the caller exactly which rules were enforced
    restaurants: list[RestaurantResult]


class MenuOut(BaseModel):
    restaurant: RestaurantSummary
    dishes: list[DishOut]
    hidden_count: int
    hidden_reasons: dict[str, int]  # e.g. {"diet": 6, "allergen": 3}
    
class CartLine(BaseModel):
    dish: DishOut
    quantity: int
    line_total: int
    problems: list[str]  # e.g. ["ALLERGEN_BLOCKED"]; empty means fine


class CartOut(BaseModel):
    restaurant: RestaurantSummary | None
    lines: list[CartLine]
    item_count: int
    subtotal: int
    eta_minutes: int | None
    problems: list[str]  # cart-level, e.g. ["RESTAURANT_CLOSED"]
    ready_to_order: bool
    
class DeliveryTo(BaseModel):
    city: str
    area: str
    address_line: str | None


class OrderPreview(BaseModel):
    cart: CartOut
    total: int
    delivery_to: DeliveryTo
    confirmation_id: str
    expires_at: datetime
    requires_high_value_confirmation: bool
    warnings: list[str]
    requires_budget_confirmation: bool


class OrderItemOut(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int


class TimelineStep(BaseModel):
    status: str
    at: datetime
    reached: bool


class OrderOut(BaseModel):
    id: uuid.UUID
    restaurant_id: str
    restaurant_name: str
    items: list[OrderItemOut]
    total: int
    status: str
    placed_at: datetime
    eta_minutes: int
    arrives_at: datetime  # real clock time, at simulation speed
    cancellable: bool
    timeline: list[TimelineStep]