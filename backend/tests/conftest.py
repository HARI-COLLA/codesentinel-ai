"""
pytest configuration and shared fixtures for CodeSentinel AI tests.
Uses an in-memory SQLite database via aiosqlite for fast, isolated tests.
"""
import asyncio
import pytest
import pytest_asyncio
from typing import AsyncGenerator

from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app

# ─── Event loop ───────────────────────────────────────────────────────────────
@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ─── In-memory SQLite engine (fresh per test for isolation) ───────────────────
TEST_DB_URL = "sqlite+aiosqlite://"

@pytest_asyncio.fixture
async def engine():
    """Each test gets a brand-new in-memory database."""
    eng = create_async_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def db(engine) -> AsyncGenerator[AsyncSession, None]:
    """Yield a session bound to the fresh test engine."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Test HTTP client wired to the FastAPI app with the test DB."""
    app.dependency_overrides[get_db] = lambda: db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# ─── Test user helpers ────────────────────────────────────────────────────────
TEST_EMAIL = "test@codesentinel.dev"
TEST_NAME  = "Test User"
TEST_PASS  = "testpass123"


async def _register_and_login(client: AsyncClient) -> dict:
    """Register a user and return the login response JSON."""
    await client.post("/api/v1/register", json={
        "email": TEST_EMAIL, "name": TEST_NAME, "password": TEST_PASS
    })
    r = await client.post("/api/v1/login", json={
        "email": TEST_EMAIL, "password": TEST_PASS
    })
    return r.json()


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict:
    """Return Authorization headers for a logged-in user."""
    data = await _register_and_login(client)
    token = data["tokens"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def org_id(client: AsyncClient, auth_headers: dict) -> str:
    """Create an org and return its ID."""
    r = await client.post(
        "/api/v1/organizations",
        json={"name": "Test Org"},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]
