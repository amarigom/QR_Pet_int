from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.database import get_db
from app.core.auth import hash_password
from app.core.rate_limit import limiter
from app.schemas.user import TokenResponse, UserResponse
from app.services.auth_service import AuthService
from app.repositories.user_repository import UserRepository
from main import create_app


@pytest.fixture
def auth_app(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(limiter, "_limiter", FixedWindowRateLimiter(MemoryStorage()))
    account = SimpleNamespace(
        id=uuid4(), email="test@example.com", nombre="Test", telefono=None,
        avatar_url=None, rol="usuario", created_at=datetime(2026, 1, 1),
    )
    login = AsyncMock(return_value=TokenResponse(
        access_token="test-token", user=UserResponse.model_validate(account),
    ))
    register = AsyncMock(return_value=UserResponse.model_validate(account))
    monkeypatch.setattr(AuthService, "login", login)
    monkeypatch.setattr(AuthService, "register", register)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: AsyncMock()
    return app, login, register


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "payload", "success"),
    [
        ("/api/v1/auth/login", {"data": {"username": "test@example.com", "password": "password123"}}, 200),
        ("/api/v1/auth/register", {"json": {"email": "test@example.com", "nombre": "Test", "password": "password123"}}, 201),
    ],
)
async def test_auth_request_limit_per_ip_and_endpoint(auth_app, path, payload, success):
    app, login, register = auth_app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(5):
            assert (await client.post(path, **payload)).status_code == success
        response = await client.post(path, **payload)
        assert response.status_code == 429
    assert (login if path.endswith("login") else register).await_count == 5


@pytest.mark.asyncio
async def test_local_ignores_forged_forwarded_ip(auth_app):
    app, login, _ = auth_app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for index in range(6):
            response = await client.post(
                "/api/v1/auth/login",
                data={"username": "test@example.com", "password": "password123"},
                headers={"x-real-ip": f"192.0.2.{index + 1}"},
            )
    assert response.status_code == 429
    assert login.await_count == 5


@pytest.mark.asyncio
async def test_invalid_login_requests_are_also_limited(auth_app):
    app, login, _ = auth_app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(5):
            assert (await client.post("/api/v1/auth/login", data={})).status_code == 422
        response = await client.post("/api/v1/auth/login", data={})
    assert response.status_code == 429
    login.assert_not_awaited()


@pytest.mark.asyncio
async def test_login_and_register_have_separate_limits(auth_app):
    app, _, _ = auth_app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(5):
            await client.post(
                "/api/v1/auth/login",
                data={"username": "test@example.com", "password": "password123"},
            )
        response = await client.post(
            "/api/v1/auth/register",
            json={"email": "test@example.com", "nombre": "Test", "password": "password123"},
        )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_login_endpoint_uses_auth_service_and_repository(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(limiter, "_limiter", FixedWindowRateLimiter(MemoryStorage()))
    account = SimpleNamespace(
        id=uuid4(), email="test@example.com", nombre="Test", telefono=None,
        avatar_url=None, rol="usuario", created_at=datetime(2026, 1, 1),
        pending_activation=False, password_hash=hash_password("password123"),
    )
    lookup = AsyncMock(return_value=account)
    monkeypatch.setattr(UserRepository, "get_by_email", lookup)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: AsyncMock()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": "test@example.com", "password": "password123"},
        )
    assert response.status_code == 200
    assert response.json()["user"]["email"] == account.email
    assert response.json()["access_token"]
    lookup.assert_awaited_once_with(account.email)


@pytest.mark.asyncio
async def test_vercel_uses_real_ip_and_separates_clients(auth_app, monkeypatch):
    app, login, _ = auth_app
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("REDIS_URL", "rediss://redis.example.test:6379")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(5):
            response = await client.post(
                "/api/v1/auth/login",
                data={"username": "test@example.com", "password": "password123"},
                headers={"x-real-ip": "192.0.2.1"},
            )
            assert response.status_code == 200
        blocked = await client.post(
            "/api/v1/auth/login", data={"username": "test@example.com", "password": "password123"},
            headers={"x-real-ip": "192.0.2.1"},
        )
        other = await client.post(
            "/api/v1/auth/login", data={"username": "test@example.com", "password": "password123"},
            headers={"x-real-ip": "192.0.2.2"},
        )
    assert blocked.status_code == 429
    assert other.status_code == 200
    assert login.await_count == 6


@pytest.mark.asyncio
async def test_vercel_missing_redis_or_ip_fails_closed(auth_app, monkeypatch):
    app, login, _ = auth_app
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("REDIS_URL", raising=False)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        data = {"username": "test@example.com", "password": "password123"}
        missing_redis = await client.post("/api/v1/auth/login", data=data)
        monkeypatch.setenv("REDIS_URL", "rediss://redis.example.test:6379")
        missing_ip = await client.post("/api/v1/auth/login", data=data)
    for response in (missing_redis, missing_ip):
        assert response.status_code == 503
        assert response.headers["retry-after"] == "30"
    login.assert_not_awaited()


@pytest.mark.asyncio
async def test_redis_failure_returns_503_without_calling_auth(auth_app, monkeypatch):
    app, login, _ = auth_app
    monkeypatch.setattr(limiter._limiter, "hit", lambda *args, **kwargs: (_ for _ in ()).throw(
        RedisConnectionError("unavailable")
    ))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/login", data={"username": "test@example.com", "password": "password123"},
        )
    assert response.status_code == 503
    assert response.headers["retry-after"] == "30"
    login.assert_not_awaited()
