from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.core.auth import hash_password, verify_password
from app.core.exceptions import AuthenticationException, ConflictException, ResourceNotFoundException
from app.schemas.user import UserCreate, UserLogin, UserUpdate
from app.schemas.veterinario import AccountActivation, RegistroVeterinarioCreate
from app.services import auth_service
from app.services.auth_service import AuthService


def user(**changes):
    values = dict(
        id=uuid4(), email="test@example.com", nombre="Test", telefono=None,
        avatar_url=None, rol="usuario", created_at=datetime(2026, 1, 1),
        pending_activation=False, password_hash=hash_password("password123"),
    )
    values.update(changes)
    return SimpleNamespace(**values)


@pytest.mark.asyncio
async def test_register_hashes_password_and_commits():
    db = AsyncMock()
    service = AuthService(db)
    service.user_repo.email_exists = AsyncMock(return_value=False)
    created = user()
    service.user_repo.create = AsyncMock(return_value=created)
    payload = UserCreate(email=created.email, nombre=created.nombre, password="password123")

    result = await service.register(payload)

    assert result.email == created.email
    arguments = service.user_repo.create.await_args.kwargs
    assert arguments["rol"] == "usuario"
    assert arguments["password_hash"] != payload.password
    assert verify_password(payload.password, arguments["password_hash"])
    db.commit.assert_awaited_once()
    db.refresh.assert_awaited_once_with(created)


@pytest.mark.asyncio
async def test_register_duplicate_does_not_create_or_commit():
    db = AsyncMock()
    service = AuthService(db)
    service.user_repo.email_exists = AsyncMock(return_value=True)
    service.user_repo.create = AsyncMock()

    with pytest.raises(ConflictException):
        await service.register(UserCreate(email="test@example.com", nombre="Test", password="password123"))

    service.user_repo.create.assert_not_awaited()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_login_returns_jwt_and_user():
    account = user()
    service = AuthService(AsyncMock())
    service.user_repo.get_by_email = AsyncMock(return_value=account)
    result = await service.login(UserLogin(email=account.email, password="password123"))
    assert result.access_token
    assert result.user.id == account.id


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["missing", "password", "pending"])
async def test_login_rejects_invalid_or_unactivated_account(kind):
    account = None if kind == "missing" else user(pending_activation=kind == "pending")
    service = AuthService(AsyncMock())
    service.user_repo.get_by_email = AsyncMock(return_value=account)
    password = "wrong" if kind == "password" else "password123"

    with pytest.raises(AuthenticationException):
        await service.login(UserLogin(email="test@example.com", password=password))


@pytest.mark.asyncio
async def test_get_and_update_user_profile():
    account = user()
    db = AsyncMock()
    service = AuthService(db)
    service.user_repo.get_by_id = AsyncMock(return_value=account)
    service.user_repo.update_user = AsyncMock(return_value=account)
    assert (await service.get_user(str(account.id))).id == account.id
    assert (await service.update_user_profile(account.id, UserUpdate(nombre="Nuevo"))).id == account.id
    service.user_repo.update_user.assert_awaited_once_with(
        user_id=account.id, nombre="Nuevo", telefono=None, avatar_url=None,
        whatsapp_recordatorios_consent=None,
    )
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_missing_user_profile_raises_not_found():
    service = AuthService(AsyncMock())
    service.user_repo.get_by_id = AsyncMock(return_value=None)
    service.user_repo.update_user = AsyncMock(return_value=None)
    with pytest.raises(ResourceNotFoundException):
        await service.get_user(str(uuid4()))
    with pytest.raises(ResourceNotFoundException):
        await service.update_user_profile(uuid4(), UserUpdate(nombre="Test"))
    service.db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_activate_client_delegates_to_activation_service(monkeypatch):
    account = user()
    activate = AsyncMock(return_value=account)
    monkeypatch.setattr(
        auth_service, "VeterinarianClientService",
        lambda db: SimpleNamespace(activate_account=activate),
    )
    result = await AuthService(AsyncMock()).activate_client_account(
        AccountActivation(token="x" * 32, password="password123")
    )
    assert result.id == account.id
    activate.assert_awaited_once_with("x" * 32, "password123")


@pytest.mark.asyncio
async def test_veterinarian_registration_rejects_duplicate_license(monkeypatch):
    db = AsyncMock()
    service = AuthService(db)
    service.user_repo.email_exists = AsyncMock(return_value=False)
    service.user_repo.create = AsyncMock()
    vet_repo = SimpleNamespace(matricula_exists=AsyncMock(return_value=True))
    monkeypatch.setattr(auth_service, "VeterinarioRepository", lambda db: vet_repo)
    data = RegistroVeterinarioCreate(
        email="vet@example.com", nombre="Vet", password="password123",
        perfil={"nombre_clinica": "Clinica", "matricula": "123"},
    )
    with pytest.raises(ConflictException):
        await service.register_veterinario(data)
    service.user_repo.create.assert_not_awaited()
    db.commit.assert_not_awaited()
