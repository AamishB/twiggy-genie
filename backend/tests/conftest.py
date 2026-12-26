import uuid
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Dish, Restaurant, User
from app.db.session import engine, get_db
from app.main import create_app


@pytest.fixture
def db():
    """A session whose changes are rolled back after each test, even after commit()."""
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def make_user(db):
    def _make(**overrides) -> User:
        fields = {
            "email": f"user-{uuid.uuid4().hex[:8]}@example.com",
            "password_hash": "not-used",
            "name": "Test User",
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
        }
        fields.update(overrides)
        user = User(**fields)
        db.add(user)
        db.flush()
        return user

    return _make

@pytest.fixture
def client(db):
    app = create_app(session_factory=lambda: nullcontext(db))
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
        
@pytest.fixture
def find_dish(db):
    """First dish matching the conditions, from a normal-hours open restaurant unless told otherwise."""

    def _find(*conditions, city="Bengaluru", open_restaurant=True) -> Dish:
        query = select(Dish).join(Restaurant).where(Restaurant.city == city, *conditions)
        if open_restaurant:
            query = query.where(Restaurant.is_open.is_(True), Restaurant.open_hours == "10:00-23:00")
        dish = db.scalars(query.order_by(Dish.id).limit(1)).first()
        assert dish is not None, "no dish matches these conditions"
        return dish

    return _find