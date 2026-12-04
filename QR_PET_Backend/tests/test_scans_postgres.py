import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models.pet import Pet
from app.models.qr import QRCode, QRType
from app.models.scan import Scan
from app.models.user import User
from app.schemas.scan import ScanUpdate
from app.services.dashboard_service import DashboardService
from app.services.scan_service import ScanService


@pytest.mark.asyncio
async def test_scan_lifecycle_in_postgresql_qa():
    if os.environ.get("RUN_SCAN_QA_TESTS") != "1":
        pytest.skip("Configure RUN_SCAN_QA_TESTS=1 para autorizar la integración en QA")
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Configure TEST_DATABASE_URL para la integración PostgreSQL de QA")
    if not url.startswith("postgresql+asyncpg://"):
        pytest.fail("TEST_DATABASE_URL debe usar postgresql+asyncpg")

    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                async with AsyncSession(
                    bind=connection, expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                ) as db:
                    suffix = uuid4().hex
                    owner = User(
                        id=uuid4(), email=f"scan-{suffix}@example.test",
                        nombre="Dueño QA", password_hash="test-only",
                    )
                    other_owner = User(
                        id=uuid4(), email=f"other-{suffix}@example.test",
                        nombre="Otro dueño QA", password_hash="test-only",
                    )
                    pet = Pet(
                        id=uuid4(), usuario_id=owner.id, nombre="Mascota QA",
                        especie="perro", estado="en_casa",
                    )
                    qr = QRCode(
                        id=uuid4(), mascota_id=pet.id, codigo=f"QA-{suffix}",
                        activo=True, tipo=QRType.FISICO.value,
                    )
                    db.add_all([owner, other_owner, pet, qr])
                    await db.flush()

                    service = ScanService(db)
                    result = await service.process_scan_from_qr(qr.codigo)
                    scan_id = UUID(result["scan_id"])
                    await service.update_scan_location(
                        scan_id,
                        ScanUpdate(
                            latitud=-37.32, longitud=-59.13,
                            mensaje_encontrador="Encontrada",
                            telefono_encontrador="123456",
                        ),
                    )

                async with AsyncSession(
                    bind=connection, expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                ) as verify_db:
                    stored = (await verify_db.execute(
                        select(Scan).where(Scan.id == scan_id)
                    )).scalar_one()
                    assert (stored.latitud, stored.longitud) == (-37.32, -59.13)
                    assert stored.mensaje_encontrador == "Encontrada"
                    assert stored.telefono_encontrador == "123456"

                    dashboard = DashboardService(verify_db)
                    owner_data = await dashboard.get_user_dashboard_summary(owner.id)
                    other_data = await dashboard.get_user_dashboard_summary(other_owner.id)
                    assert any(s.id == str(scan_id) for s in owner_data["recent_scans"])
                    assert not other_data["recent_scans"]
                    owner_scan = next(
                        s for s in owner_data["recent_scans"] if s.id == str(scan_id)
                    )
                    assert (owner_scan.latitud, owner_scan.longitud) == (-37.32, -59.13)

                    admin_data = await ScanService(verify_db).get_all_scans(limit=100000)
                    admin_scan = next(
                        s for s in admin_data["items"] if s["id"] == str(scan_id)
                    )
                    assert (admin_scan["latitud"], admin_scan["longitud"]) == (-37.32, -59.13)
            finally:
                await transaction.rollback()
        async with AsyncSession(engine) as verify_cleanup:
            assert await verify_cleanup.get(Scan, scan_id) is None
            assert await verify_cleanup.get(User, owner.id) is None
    finally:
        await engine.dispose()
