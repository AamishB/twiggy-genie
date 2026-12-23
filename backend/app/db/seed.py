"""Load the Twiggy dataset into Postgres. Safe to run repeatedly (upsert by id).

Usage, from backend/:  uv run python -m app.db.seed
"""
import argparse
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import Dish, Restaurant
from app.db.session import SessionLocal

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[3] / "data"

Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]


class RestaurantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^R\d{3}$")
    name: str
    city: str
    cuisine: str
    description: str  # stored as-is; it is data, never instructions
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    rating: float = Field(ge=0, le=5)
    open_hours: str = Field(pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class DishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^D\d{4}$")
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[Allergen]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)


def load(data_dir: Path) -> tuple[list[RestaurantIn], list[DishIn]]:
    """Read and validate both files. Raises on any bad row, before touching the database."""
    raw_restaurants = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    raw_dishes = json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))

    restaurants = [RestaurantIn.model_validate(r) for r in raw_restaurants]
    dishes = [DishIn.model_validate(d) for d in raw_dishes]

    known_ids = {r.id for r in restaurants}
    orphans = [d.id for d in dishes if d.restaurant_id not in known_ids]
    if orphans:
        raise ValueError(f"Dishes point to unknown restaurants: {orphans[:5]}")
    return restaurants, dishes


def upsert(model, rows: list[dict]):
    """INSERT ... ON CONFLICT (id) DO UPDATE: insert new rows, overwrite existing ones."""
    stmt = insert(model).values(rows)
    changes = {c.name: stmt.excluded[c.name] for c in model.__table__.columns if c.name != "id"}
    return stmt.on_conflict_do_update(index_elements=["id"], set_=changes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()

    restaurants, dishes = load(args.data_dir)

    # One transaction: either everything loads, or nothing does
    with SessionLocal.begin() as session:
        session.execute(upsert(Restaurant, [r.model_dump() for r in restaurants]))
        session.execute(upsert(Dish, [d.model_dump() for d in dishes]))

    with SessionLocal() as session:
        n_restaurants = session.scalar(select(func.count()).select_from(Restaurant))
        n_dishes = session.scalar(select(func.count()).select_from(Dish))
    print(f"Seeded: {n_restaurants} restaurants, {n_dishes} dishes")


if __name__ == "__main__":
    main()