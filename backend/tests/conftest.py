import uuid

import pytest
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import engine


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
            "email": f"user-{uuid.uuid4().hex[:8]}@test.local",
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