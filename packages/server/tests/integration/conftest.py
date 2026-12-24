"""
Integration test fixtures: in-process FastAPI client with isolated DB.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

# Override DB before importing app
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

# Patch the engine before app import
import turtle_server.db as db_module  # noqa: E402

_test_engine = create_async_engine(TEST_DB_URL, echo=False)
_TestSessionLocal = async_sessionmaker(_test_engine, expire_on_commit=False)

db_module.engine = _test_engine
db_module.AsyncSessionLocal = _TestSessionLocal


async def _override_get_db():
    async with _TestSessionLocal() as session:
        yield session


from turtle_server.main import app  # noqa: E402
from turtle_server.db import Base, get_db  # noqa: E402
from turtle_server.discovery import load_plugins  # noqa: E402

app.dependency_overrides[get_db] = _override_get_db

# Load plugins once at conftest import time so the registry is populated
_plugins_dir = Path(__file__).parent.parent.parent / "plugins"
load_plugins(_plugins_dir)


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    """Create tables before each test, drop after. Re-loads plugins to guard against
    unit tests (e.g. test_discovery) that call load_plugins() with a temp dir and
    clear the global callables registry."""
    load_plugins(_plugins_dir)
    async with _test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with _test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client():
    """Async HTTP client wired directly to the FastAPI app."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
