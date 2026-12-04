import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.database import AsyncSessionLocal
from app.core.exceptions import ResourceNotFoundException
from app.core.mail import send_scan_notification_email
from app.models.pet import Pet
from app.models.qr import QRCode
from app.models.scan import Scan
from app.models.user import User
from app.repositories.qr_repository import QRRepository
from app.repositories.scan_repository import ScanRepository
from app.repositories.turno_repository import TurnoRepository
from app.schemas.scan import (
    ScanCreate,
    ScanLocationUpdate,
    ScanResponse,
)
from app.services.geocoding import obtener_direccion_reversa


async def _procesar_tareas_secundarias_escaneo(
    scan_id: uuid.UUID,
    latitud: Optional[float],
    longitud: Optional[float],
    enviar_correo: bool,
    owner_email: Optional[str],
    owner_nombre: Optional[str],
    pet_nombre: str,
    coordenadas_str: str,
    mensaje: str,
    telefono: str,
) -> None:
    """Corre en background después de responder 200 OK al cliente."""
    # 1. Geocodificación reversa y guardado diferido con su propia sesión DB
    if latitud is not None and longitud is not None:
        try:
            direccion_real = await obtener_direccion_reversa(latitud, longitud)
            if direccion_real:
                async with AsyncSessionLocal() as bg_db:
                    await bg_db.execute(
                        update(Scan)
                        .where(
                            Scan.id == scan_id,
                            Scan.latitud == latitud,
                            Scan.longitud == longitud,
                        )
                        .values(direccion_aproximada=direccion_real)
                    )
                    await bg_db.commit()
        except Exception as geo_err:
            print(f"❌ [GEOCODING BG] Error al obtener dirección: {geo_err}")

    # 2. Envío de correo diferido
    if enviar_correo and owner_email:
        try:
            await send_scan_notification_email(
                to_email=owner_email,
                owner_name=owner_nombre,
                pet_name=pet_nombre,
                ubicacion_ip=coordenadas_str,
                mensaje=mensaje,
                telefono=telefono,
            )
            print("✅ [CORREO BG] Notificación enviada exitosamente.")
        except Exception as mail_err:
            print(f"❌ [CORREO BG] Error en el envío: {mail_err}")


class ScanService:
    """Service para gestionar el registro y consulta de escaneos"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.scan_repo = ScanRepository(db)
        self.qr_repo = QRRepository(db)
        self.turno_repo = TurnoRepository(db)

    async def get_veterinarian_pet_from_qr(
        self, codigo_qr: str, veterinarian: User
    ) -> Pet:
        stmt = (
            select(QRCode)
            .options(joinedload(QRCode.mascota))
            .where(
                QRCode.codigo == codigo_qr.strip().upper(),
                QRCode.activo.is_(True),
            )
        )
        result = await self.db.execute(stmt)
        qr = result.scalar_one_or_none()
        if (
            qr is None
            or qr.mascota is None
            or not await self.turno_repo.has_veterinarian_patient(
                veterinarian.id, qr.mascota.id
            )
        ):
            raise ResourceNotFoundException(
                "Ficha veterinaria",
                detail="Mascota no asignada a este veterinario.",
            )
        return qr.mascota

    async def create_scan(self, scan_data: ScanCreate) -> Dict[str, Any]:
        """Registra un nuevo escaneo a partir del código de un QR."""
        qr = await self.qr_repo.get_by_code(scan_data.codigo)
        if not qr:
            raise ResourceNotFoundException(
                "Código QR", "El código escaneado no existe"
            )
        if not qr.activo:
            raise ResourceNotFoundException(
                "Código QR", "Este código QR está inactivo"
            )

        scan = await self.scan_repo.create(
            qr_id=qr.id, **scan_data.model_dump(exclude={"codigo"})
        )

        if scan.latitud is not None and scan.longitud is not None:
            scan.direccion_aproximada = await obtener_direccion_reversa(
                scan.latitud, scan.longitud
            )
        else:
            scan.direccion_aproximada = "Ubicación aproximada"

        await self.db.commit()
        await self.db.refresh(scan)

        return {
            "success": True,
            "message": "Escaneo registrado. El dueño será notificado.",
            "scan": ScanResponse.model_validate(scan),
        }

    async def process_scan_from_qr(self, codigo_qr: str) -> Dict[str, Any]:
        """Punto de entrada para el escaneo inicial. Busca mascota y dueño."""
        stmt = (
            select(QRCode)
            .options(joinedload(QRCode.mascota).joinedload(Pet.owner))
            .where(QRCode.codigo == codigo_qr)
        )

        result = await self.db.execute(stmt)
        qr = result.scalar_one_or_none()

        if not qr:
            raise ResourceNotFoundException("Código QR", "QR no encontrado")

        if not qr.activo:
            raise ResourceNotFoundException(
                "Código QR", "Este código QR está inactivo"
            )

        if not qr.mascota:
            raise ResourceNotFoundException(
                "Mascota", "Este QR no tiene una mascota asignada"
            )

        scan = await self.scan_repo.create(qr_id=qr.id)
        scan.direccion_aproximada = "Esperando coordenadas GPS..."

        await self.db.commit()
        await self.db.refresh(scan)
        pet_data = qr.mascota
        owner_data = pet_data.owner

        return {
            "scan_id": str(scan.id),
            "pet": {
                "id": str(pet_data.id),
                "nombre": pet_data.nombre,
                "especie": pet_data.especie,
                "raza": pet_data.raza or "",
                "foto_url": pet_data.foto_url or "",
                "notas": pet_data.notas or "",
                "estado": pet_data.estado,
            },
            "owner": {
                "nombre": owner_data.nombre if owner_data else "Dueño",
                "telefono": owner_data.telefono if owner_data else "",
            },
        }

    async def update_scan_data(
        self, scan_id: UUID, data: ScanResponse
    ) -> Optional[Scan]:
        """Actualiza los datos del escaneo (ubicación, mensaje)."""
        result = await self.db.execute(select(Scan).where(Scan.id == scan_id))
        db_scan = result.scalar_one_or_none()

        if not db_scan:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(db_scan, key, value)

        if getattr(data, "mensaje_encontrador", None):
            db_scan.mensaje_encontrador = data.mensaje_encontrador
        if getattr(data, "telefono_encontrador", None):
            db_scan.telefono_encontrador = data.telefono_encontrador

        await self.db.commit()
        await self.db.refresh(db_scan)

        return db_scan

    async def get_pet_scans(
        self, pet_id: UUID, page: int = 1, limit: int = 20
    ) -> Dict[str, Any]:
        """Obtiene el historial de escaneos de una mascota específica"""
        offset = (page - 1) * limit
        scans = await self.scan_repo.get_by_mascota(pet_id, limit, offset)
        total = await self.scan_repo.count_by_mascota(pet_id)

        return {
            "items": [ScanResponse.model_validate(s) for s in scans],
            "total": total,
            "page": page,
            "limit": limit,
            "pages": (total + limit - 1) // limit,
        }

    async def get_all_scans(
        self, page: int = 1, limit: int = 100
    ) -> Dict[str, Any]:
        """Listado administrativo global. Vuelve leyendo directo de Neon sin APIs externas."""
        offset = (page - 1) * limit
        scans = await self.scan_repo.get_all_with_details(limit, offset)
        total = await self.scan_repo.count()

        return {
            "items": [
                {
                    "id": str(s.id),
                    "qr_codigo": s.qr.codigo if s.qr else "N/A",
                    "pet_name": (
                        s.qr.mascota.nombre
                        if s.qr and s.qr.mascota
                        else "Sin asignar"
                    ),
                    "escaneado_en": s.created_at,
                    "direccion_aproximada": s.direccion_aproximada or "",
                    "latitud": s.latitud,
                    "longitud": s.longitud,
                }
                for s in scans
            ],
            "total": total,
            "page": page,
            "limit": limit,
        }

    async def get_admin_heatmap_data(self) -> List[Dict[str, Any]]:
        """Lógica de negocio para el mapa de calor"""
        scans = await self.scan_repo.get_all_scans_with_coords()

        return [
            {
                "id": str(s.id),
                "latitud": s.latitud,
                "longitud": s.longitud,
                "mascota_nombre": (
                    s.qr.mascota.nombre if s.qr and s.qr.mascota else "Mascota"
                ),
                "fecha": s.created_at.isoformat(),
            }
            for s in scans
        ]

    async def update_scan_location(
        self,
        scan_id: uuid.UUID,
        location_data: Any,
        background_tasks: Optional[BackgroundTasks] = None,
    ) -> Dict[str, Any]:
        """Guarda coordenadas/formulario rápido y delega geocoding + email a background."""
        fields_sent = (
            location_data.model_dump(exclude_unset=True)
            if hasattr(location_data, "model_dump")
            else dict(location_data)
        )

        # 1. Actualiza en memoria con sus relaciones ya cargadas
        scan_record = await self.scan_repo.update_location_with_relations(
            scan_id=scan_id,
            latitud=fields_sent.get("latitud"),
            longitud=fields_sent.get("longitud"),
            mensaje_encontrador=fields_sent.get("mensaje_encontrador"),
            telefono_encontrador=fields_sent.get("telefono_encontrador"),
        )

        if not scan_record:
            raise HTTPException(status_code=404, detail="Registro no encontrado")

        # 2. Extraemos los datos en memoria ANTES del commit para evitar db.refresh()
        lat_db = scan_record.latitud
        lng_db = scan_record.longitud
        mensaje_db = scan_record.mensaje_encontrador or "No proporcionado"
        telefono_db = scan_record.telefono_encontrador or "No proporcionado"

        owner = (
            scan_record.qr.mascota.owner
            if scan_record.qr and scan_record.qr.mascota
            else None
        )
        pet = scan_record.qr.mascota if scan_record.qr else None

        owner_telefono = owner.telefono if owner else None
        owner_email = getattr(owner, "email", None) if owner else None
        owner_nombre = owner.nombre if owner else None
        pet_nombre = pet.nombre if pet else "Mascota"

        tiene_mensaje = bool(
            fields_sent.get("mensaje_encontrador") or scan_record.mensaje_encontrador
        )
        tiene_telefono = bool(
            fields_sent.get("telefono_encontrador")
            or scan_record.telefono_encontrador
        )
        enviar_correo = tiene_mensaje or tiene_telefono

        # 3. Única operación de escritura en Neon (sin refresh posterior)
        await self.db.commit()

        # 4. Encolamos geocoding y correo para que corran después de enviar el response
        coordenadas_str = (
            f"{lat_db}, {lng_db}" if lat_db is not None else "No proporcionada"
        )
        if background_tasks is not None:
            background_tasks.add_task(
                _procesar_tareas_secundarias_escaneo,
                scan_id=scan_id,
                latitud=fields_sent.get("latitud"),
                longitud=fields_sent.get("longitud"),
                enviar_correo=enviar_correo,
                owner_email=owner_email,
                owner_nombre=owner_nombre,
                pet_nombre=pet_nombre,
                coordenadas_str=coordenadas_str,
                mensaje=mensaje_db,
                telefono=telefono_db,
            )
        else:
            print("ℹ️ [TIRO UBICACIÓN] Coordenadas almacenadas (sin BackgroundTasks).")

        google_maps_url = (
            f"https://www.google.com/maps?q={lat_db},{lng_db}"
            if lat_db is not None and lng_db is not None
            else None
        )

        return {
            "scan_id": str(scan_id),
            "status": "updated",
            "telefono_dueno": owner_telefono,
            "pet_name": pet_nombre,
            "google_maps_url": google_maps_url,
        }

    async def get_user_latest_scans(
        self, user_id, limit: int = 100, offset: int = 0
    ):
        return await self.scan_repo.get_latest_scans_by_user(
            user_id=user_id,
            limit=limit,
            offset=offset,
        )