from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import NotFound
from app.core.eta import delivery_eta, haversine_km, is_open_now
from app.core.geo import area_coordinates
from app.core.rules import effective_constraints, violations
from app.core.schemas import (
    AppliedConstraints,
    DishOut,
    MenuOut,
    RestaurantResult,
    RestaurantSummary,
    SearchFilters,
    SearchResult,
)
from app.db.models import Dish, Restaurant, User


def restaurant_summary(user: User, restaurant: Restaurant, now: datetime | None) -> RestaurantSummary:
    distance = haversine_km(area_coordinates(user.city, user.area), (restaurant.lat, restaurant.lng))
    return RestaurantSummary(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        rating=restaurant.rating,
        price_band=restaurant.price_band,
        open_now=is_open_now(restaurant.is_open, restaurant.open_hours, now),
        open_hours=restaurant.open_hours,
        distance_km=round(distance, 1),
        delivers_to_you=restaurant.city == user.city,
    )


def dish_out(dish: Dish, summary: RestaurantSummary) -> DishOut:
    eta = delivery_eta(dish.prep_minutes, summary.distance_km) if summary.delivers_to_you else None
    return DishOut(
        id=dish.id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=list(dish.allergens),
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        eta_minutes=eta,
    )


def _matches_query(query: str, dish: Dish, restaurant: Restaurant) -> bool:
    haystack = f"{dish.name} {restaurant.cuisine}".lower()
    return all(word in haystack for word in query.lower().split())


def search_restaurants(
    db: Session, user: User, filters: SearchFilters, now: datetime | None = None
) -> SearchResult:
    constraints = effective_constraints(user, filters.diet, filters.avoid_allergens)
    city = filters.city or user.city
    restaurants = db.scalars(
        select(Restaurant).where(Restaurant.city == city).options(selectinload(Restaurant.dishes))
    ).all()

    results: list[RestaurantResult] = []
    for restaurant in restaurants:
        summary = restaurant_summary(user, restaurant, now)
        if not summary.open_now and not filters.include_closed:
            continue
        if filters.cuisine and restaurant.cuisine.lower() != filters.cuisine.lower():
            continue
        if filters.min_rating is not None and restaurant.rating < filters.min_rating:
            continue

        matches: list[DishOut] = []
        for dish in restaurant.dishes:
            if violations(dish, constraints):
                continue
            if filters.max_price is not None and dish.price > filters.max_price:
                continue
            if filters.min_spice is not None and dish.spice_level < filters.min_spice:
                continue
            if filters.max_spice is not None and dish.spice_level > filters.max_spice:
                continue
            if filters.query and not _matches_query(filters.query, dish, restaurant):
                continue
            out = dish_out(dish, summary)
            if filters.max_eta_minutes is not None and (
                out.eta_minutes is None or out.eta_minutes > filters.max_eta_minutes
            ):
                continue
            matches.append(out)

        if not matches:
            continue
        matches.sort(key=lambda d: (-d.rating, d.price))
        etas = [d.eta_minutes for d in matches if d.eta_minutes is not None]
        results.append(
            RestaurantResult(
                **summary.model_dump(),
                fastest_eta_minutes=min(etas) if etas else None,
                matching_count=len(matches),
                matching_dishes=matches[:3],
            )
        )

    results.sort(key=lambda r: (-r.rating, r.fastest_eta_minutes or 999))
    return SearchResult(
        applied=AppliedConstraints(
            city=city, diet=constraints.diet, avoid_allergens=sorted(constraints.allergens)
        ),
        restaurants=results[: filters.limit],
    )


def get_menu(db: Session, user: User, restaurant_id: str, now: datetime | None = None) -> MenuOut:
    restaurant = db.get(Restaurant, restaurant_id.strip().upper())  # agents may send "r001"
    if restaurant is None:
        raise NotFound("RESTAURANT_NOT_FOUND", f"No restaurant with id {restaurant_id}")

    constraints = effective_constraints(user)
    summary = restaurant_summary(user, restaurant, now)
    shown: list[DishOut] = []
    hidden: dict[str, int] = {}
    for dish in sorted(restaurant.dishes, key=lambda d: (-d.rating, d.price)):
        reasons = violations(dish, constraints)
        if reasons:
            for reason in reasons:
                hidden[reason] = hidden.get(reason, 0) + 1
        else:
            shown.append(dish_out(dish, summary))

    return MenuOut(
        restaurant=summary,
        dishes=shown,
        hidden_count=sum(1 for d in restaurant.dishes if violations(d, constraints)),
        hidden_reasons=hidden,
    )