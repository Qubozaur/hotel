import os

# Must be set before the app is imported: cheap password hashing keeps the suite fast.
os.environ.setdefault("BCRYPT_ROUNDS", "4")

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import create_app
from app.models import Room, User, UserRole
from app.security import hash_password

# Run against PostgreSQL by setting e.g.
# TEST_DATABASE_URL=postgresql+psycopg://roombook:roombook@localhost:5432/roombook_test
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "sqlite://")
IS_POSTGRES = TEST_DATABASE_URL.startswith("postgresql")

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine() -> Iterator[Engine]:
    if IS_POSTGRES:
        engine = create_engine(TEST_DATABASE_URL)
    else:
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    app = create_app()

    def override_get_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client


def _login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post("/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def make_user(db: Session) -> Callable[..., User]:
    def _make(email: str, role: UserRole = UserRole.USER) -> User:
        user = User(
            email=email,
            full_name=email.split("@")[0],
            hashed_password=hash_password(PASSWORD),
            role=role,
        )
        db.add(user)
        db.commit()
        return user

    return _make


@pytest.fixture
def user_headers(client: TestClient, make_user) -> dict[str, str]:
    make_user("alice@example.com")
    return _login(client, "alice@example.com")


@pytest.fixture
def other_headers(client: TestClient, make_user) -> dict[str, str]:
    make_user("bob@example.com")
    return _login(client, "bob@example.com")


@pytest.fixture
def admin_headers(client: TestClient, make_user) -> dict[str, str]:
    make_user("admin@example.com", role=UserRole.ADMIN)
    return _login(client, "admin@example.com")


@pytest.fixture
def room(db: Session) -> Room:
    room = Room(name="Aquarium", capacity=8, floor=2)
    db.add(room)
    db.commit()
    return room


def tomorrow_at(hour: int, minute: int = 0) -> datetime:
    day = datetime.now(UTC) + timedelta(days=1)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def iso(value: datetime) -> str:
    return value.isoformat()
