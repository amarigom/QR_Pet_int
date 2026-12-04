from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy.dialects import postgresql

from app.api.v1.endpoints.scans import router
from app.core.database import get_db
from app.repositories.scan_repository import ScanRepository
from app.schemas.scan import ScanUpdate
from app.services.dashboard_service import DashboardService
from app.services import scan_service
from app.services.scan_service import ScanService, _procesar_tareas_secundarias_escaneo


def make_scan():
    owner = SimpleNamespace(nombre="Ana", telefono="123", email="ana@example.test")
    pet = SimpleNamespace(
        id=uuid4(), nombre="Canela", especie="perro", raza="Mestiza",
        foto_url=None, notas=None, estado="en_casa", owner=owner,
    )
    qr = SimpleNamespace(id=uuid4(), codigo="QR-1", activo=True, mascota=pet)
    scan = SimpleNamespace(
        id=uuid4(), qr=qr, latitud=-37.32, longitud=-59.13,
        mensaje_encontrador="Encontrada", telefono_encontrador="456",
        created_at=datetime(2026, 1, 1), direccion_aproximada=None,
    )
    return qr, scan


@pytest.mark.asyncio
async def test_process_active_assigned_qr_creates_scan():
    qr, scan = make_scan()
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(scalar_one_or_none=lambda: qr)
    service = ScanService(db)
    service.scan_repo.create = AsyncMock(return_value=scan)

    result = await service.process_scan_from_qr(qr.codigo)

    service.scan_repo.create.assert_awaited_once_with(qr_id=qr.id)
    db.commit.assert_awaited_once()
    assert result["scan_id"] == str(scan.id)
    assert result["pet"]["nombre"] == "Canela"
    assert result["owner"]["telefono"] == "123"


@pytest.mark.asyncio
@pytest.mark.parametrize("qr_kind", ["missing", "inactive", "unassigned"])
async def test_process_invalid_qr_does_not_create_scan(qr_kind):
    qr, _ = make_scan()
    if qr_kind == "missing":
        qr = None
    elif qr_kind == "inactive":
        qr.activo = False
    else:
        qr.mascota = None
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(scalar_one_or_none=lambda: qr)
    service = ScanService(db)
    service.scan_repo.create = AsyncMock()

    with pytest.raises(HTTPException) as error:
        await service.process_scan_from_qr("QR-1")

    assert error.value.status_code == 404
    service.scan_repo.create.assert_not_awaited()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_location_commits_and_schedules_secondary_work():
    _, scan = make_scan()
    db = AsyncMock()
    service = ScanService(db)
    service.scan_repo.update_location_with_relations = AsyncMock(return_value=scan)
    tasks = BackgroundTasks()
    payload = ScanUpdate(
        latitud=scan.latitud, longitud=scan.longitud,
        mensaje_encontrador=scan.mensaje_encontrador,
        telefono_encontrador=scan.telefono_encontrador,
    )

    result = await service.update_scan_location(scan.id, payload, tasks)

    service.scan_repo.update_location_with_relations.assert_awaited_once_with(
        scan_id=scan.id, latitud=-37.32, longitud=-59.13,
        mensaje_encontrador="Encontrada", telefono_encontrador="456",
    )
    db.commit.assert_awaited_once()
    assert result["google_maps_url"] == "https://www.google.com/maps?q=-37.32,-59.13"
    assert len(tasks.tasks) == 1
    task = tasks.tasks[0]
    assert task.func is _procesar_tareas_secundarias_escaneo
    assert task.kwargs["scan_id"] == scan.id
    assert task.kwargs["enviar_correo"] is True
    assert task.kwargs["owner_email"] == "ana@example.test"


@pytest.mark.asyncio
async def test_update_missing_scan_does_not_commit_or_schedule():
    db = AsyncMock()
    service = ScanService(db)
    service.scan_repo.update_location_with_relations = AsyncMock(return_value=None)
    tasks = BackgroundTasks()

    with pytest.raises(HTTPException) as error:
        await service.update_scan_location(uuid4(), ScanUpdate(latitud=0, longitud=0), tasks)

    assert error.value.status_code == 404
    db.commit.assert_not_awaited()
    assert not tasks.tasks


@pytest.mark.asyncio
async def test_update_zero_coordinates_without_message_does_not_request_email():
    _, scan = make_scan()
    scan.latitud = scan.longitud = 0
    scan.mensaje_encontrador = scan.telefono_encontrador = None
    service = ScanService(AsyncMock())
    service.scan_repo.update_location_with_relations = AsyncMock(return_value=scan)
    tasks = BackgroundTasks()

    result = await service.update_scan_location(
        scan.id, ScanUpdate(latitud=0, longitud=0), tasks,
    )

    assert result["google_maps_url"] == "https://www.google.com/maps?q=0,0"
    assert tasks.tasks[0].kwargs["enviar_correo"] is False
    assert tasks.tasks[0].kwargs["latitud"] == 0
    assert tasks.tasks[0].kwargs["longitud"] == 0


@pytest.mark.asyncio
async def test_update_failed_commit_does_not_schedule():
    _, scan = make_scan()
    db = AsyncMock()
    db.commit.side_effect = RuntimeError("database unavailable")
    service = ScanService(db)
    service.scan_repo.update_location_with_relations = AsyncMock(return_value=scan)
    tasks = BackgroundTasks()

    with pytest.raises(RuntimeError, match="database unavailable"):
        await service.update_scan_location(scan.id, ScanUpdate(latitud=0, longitud=0), tasks)

    assert not tasks.tasks


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "suffix", "payload"),
    [
        ("PATCH", "/location", {"latitud": -37.32, "longitud": -59.13}),
        ("PUT", "", {"mensaje_encontrador": "Encontrada"}),
    ],
)
async def test_update_endpoints_run_background_work_after_commit(
    monkeypatch, method, suffix, payload,
):
    _, scan = make_scan()
    db = AsyncMock()
    repository_update = AsyncMock(return_value=scan)
    monkeypatch.setattr(ScanRepository, "update_location_with_relations", repository_update)

    async def background(**kwargs):
        db.commit.assert_awaited_once()

    background_work = AsyncMock(side_effect=background)
    monkeypatch.setattr(scan_service, "_procesar_tareas_secundarias_escaneo", background_work)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test",
    ) as client:
        response = await client.request(method, f"/scans/{scan.id}{suffix}", json=payload)

    assert response.status_code == 200
    assert response.json()["scan_id"] == str(scan.id)
    background_work.assert_awaited_once()
    assert background_work.await_args.kwargs["scan_id"] == scan.id
    assert background_work.await_args.kwargs["latitud"] == payload.get("latitud")
    assert background_work.await_args.kwargs["longitud"] == payload.get("longitud")


@pytest.mark.asyncio
async def test_location_endpoint_missing_scan_does_not_run_background(monkeypatch):
    db = AsyncMock()
    monkeypatch.setattr(
        ScanRepository, "update_location_with_relations", AsyncMock(return_value=None)
    )
    background_work = AsyncMock()
    monkeypatch.setattr(scan_service, "_procesar_tareas_secundarias_escaneo", background_work)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test",
    ) as client:
        response = await client.patch(
            f"/scans/{uuid4()}/location", json={"latitud": 0, "longitud": 0},
        )

    assert response.status_code == 404
    db.commit.assert_not_awaited()
    background_work.assert_not_awaited()


@pytest.mark.asyncio
async def test_background_email_is_sent_to_the_pet_owner(monkeypatch):
    send_email = AsyncMock()
    monkeypatch.setattr(scan_service, "send_scan_notification_email", send_email)

    await _procesar_tareas_secundarias_escaneo(
        scan_id=uuid4(), latitud=None, longitud=None, enviar_correo=True,
        owner_email="owner@example.test", owner_nombre="Ana", pet_nombre="Canela",
        coordenadas_str="No proporcionada", mensaje="Encontrada", telefono="123",
    )

    send_email.assert_awaited_once_with(
        to_email="owner@example.test", owner_name="Ana", pet_name="Canela",
        ubicacion_ip="No proporcionada", mensaje="Encontrada", telefono="123",
    )


@pytest.mark.asyncio
async def test_background_address_update_only_matches_original_coordinates(monkeypatch):
    monkeypatch.setattr(
        scan_service, "obtener_direccion_reversa", AsyncMock(return_value="Dirección")
    )
    db = AsyncMock()
    session_context = AsyncMock()
    session_context.__aenter__.return_value = db
    monkeypatch.setattr(scan_service, "AsyncSessionLocal", lambda: session_context)
    scan_id = uuid4()

    await _procesar_tareas_secundarias_escaneo(
        scan_id=scan_id, latitud=-37.32, longitud=-59.13, enviar_correo=False,
        owner_email=None, owner_nombre=None, pet_nombre="Canela",
        coordenadas_str="-37.32, -59.13", mensaje="", telefono="",
    )

    compiled = db.execute.await_args.args[0].compile(dialect=postgresql.dialect())
    assert scan_id in compiled.params.values()
    assert -37.32 in compiled.params.values()
    assert -59.13 in compiled.params.values()
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_latest_user_scan_query_filters_owner_and_physical_qrs():
    result = SimpleNamespace(scalars=lambda: SimpleNamespace(
        unique=lambda: SimpleNamespace(all=lambda: [])
    ))
    db = SimpleNamespace(execute=AsyncMock(return_value=result))
    owner_id = uuid4()

    assert await ScanRepository(db).get_latest_scans_by_user(owner_id) == []

    query = db.execute.await_args.args[0]
    compiled = query.compile(dialect=postgresql.dialect())
    assert "mascotas.usuario_id" in str(compiled)
    assert "codigos_qr.tipo" in str(compiled)
    assert owner_id in compiled.params.values()
    assert "FISICO" in compiled.params.values()


@pytest.mark.asyncio
async def test_dashboard_and_admin_serialize_scan_coordinates():
    _, scan = make_scan()
    dashboard = DashboardService(AsyncMock())
    dashboard.dashboard_repo.get_user_dashboard_data = AsyncMock(return_value={
        "total_pets": 0, "active_qrs": 0, "total_scans": 1,
        "scans_last_30_days": 1, "pets": [], "recent_scans": [scan],
    })
    admin = ScanService(AsyncMock())
    admin.scan_repo.get_all_with_details = AsyncMock(return_value=[scan])
    admin.scan_repo.count = AsyncMock(return_value=1)

    user_data = await dashboard.get_user_dashboard_summary(uuid4())
    admin_data = await admin.get_all_scans(page=1, limit=20)

    user_scan = user_data["recent_scans"][0]
    admin_scan = admin_data["items"][0]
    assert (user_scan.latitud, user_scan.longitud, user_scan.pet_name) == (
        -37.32, -59.13, "Canela",
    )
    assert (admin_scan["latitud"], admin_scan["longitud"], admin_scan["pet_name"]) == (
        -37.32, -59.13, "Canela",
    )
    admin.scan_repo.get_all_with_details.assert_awaited_once_with(20, 0)
