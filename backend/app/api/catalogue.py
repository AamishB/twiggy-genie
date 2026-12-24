from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.core.catalogue import get_menu, search_restaurants
from app.core.schemas import MenuOut, SearchFilters, SearchResult

router = APIRouter(prefix="/api", tags=["catalogue"])


@router.get("/restaurants", response_model=SearchResult)
def search(filters: Annotated[SearchFilters, Query()], user: CurrentUser, db: DbSession) -> SearchResult:
    return search_restaurants(db, user, filters)


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def menu(restaurant_id: str, user: CurrentUser, db: DbSession) -> MenuOut:
    return get_menu(db, user, restaurant_id)