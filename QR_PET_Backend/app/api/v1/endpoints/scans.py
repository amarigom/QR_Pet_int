import uuid
from typing import Dict, Any, List
from fastapi import APIRouter, BackgroundTasks, Depends, Query, HTTPException,status

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.scan import ScanCreate, ScanResponse, ScanLocation, ScanLocationUpdate, ScanUpdate
from app.schemas.common import SuccessResponse, PaginatedResponse
from app.repositories.scan_repository import ScanRepository
# Si en algún momento necesitas el detalle completo (Scan + QR + Mascota)
# importarías ScanDetailResponse de app.schemas.composite

# 2. Core y Seguridad
from app.core.database import get_db
from app.api.v1.dependencies import (
    get_current_user,
    require_admin,
    require_veterinarian,
)
from app.models.user import User
from app.schemas.scan import VeterinarianScanResponse
from app.services.scan_service import ScanService
from uuid import UUID

router = APIRouter(prefix="/scans", tags=["Escaneos (Scans)"])

@router.get(
    "/veterinario/qr/{codigo_qr}",
    response_model=VeterinarianScanResponse,
)
async def get_veterinarian_pet_from_qr(
    codigo_qr: str,
    veterinarian: User = Depends(require_veterinarian),
    db: AsyncSession = Depends(get_db),
):
    pet = await ScanService(db).get_veterinarian_pet_from_qr(
        codigo_qr, veterinarian
    )
    return {"pet": pet}


@router.post("", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_scan(
    scan_data: ScanCreate, 
    db: AsyncSession = Depends(get_db)
):
    """
    Público: Registra un nuevo escaneo cuando alguien encuentra una mascota.
    No requiere autenticación.
    """
    service = ScanService(db)
    return await service.create_scan(scan_data)

@router.put("/{scan_id}", response_model=Dict[str, Any])
async def update_scan(
    scan_id: UUID,
    scan_data: ScanUpdate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """
    Actualiza un escaneo existente con ubicación o mensaje del encontrador.
    """
    service = ScanService(db)
    
    
    updated_scan = await service.update_scan_location(scan_id, scan_data, background_tasks)
    
    if not updated_scan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Registro de escaneo no encontrado"
        )
    
    return updated_scan


@router.patch("/{scan_id}/location", response_model=Dict[str, Any])
async def update_scan_location(
    scan_id: UUID,
    location_data: ScanLocationUpdate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Público: guarda las coordenadas GPS del escaneo creado al abrir el QR."""
    service = ScanService(db)
    return await service.update_scan_location(scan_id, location_data, background_tasks)

@router.get("", response_model=PaginatedResponse[ScanLocation])
async def get_all_scans(
    page: int = Query(1, ge=1),
    limit: int = Query(100, ge=1, le=500),
    admin: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db)
):
    """
    Admin: Obtiene el historial global de todos los escaneos en el sistema.
    """
    service = ScanService(db)
    return await service.get_all_scans(page, limit)


@router.get("/pet/{pet_id}", response_model=Dict[str, Any])
async def get_pet_scans(
    pet_id: uuid.UUID,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Usuario: Obtiene el historial de escaneos de una mascota propia.
    """
    service = ScanService(db)
    return await service.get_pet_scans(pet_id, page, limit)
# En tu archivo de routers de scans

@router.post("/process/{codigo_qr}", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def process_scan_by_code(
    codigo_qr: str, 
    db: AsyncSession = Depends(get_db)
):
    """
    Público: Procesa el escaneo usando el código del QR (ej: -V9WPYPYNLW).
    Crea el registro y devuelve los datos de la mascota + scan_id.
    """
    service = ScanService(db)
    # Aquí deberías tener un método en el service que busque la mascota por código,
    # cree el escaneo y devuelva todo el combo.
    return await service.process_scan_from_qr(codigo_qr)

@router.get("/user/latest", response_model=Dict[str, Any])
async def get_user_latest_scans(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Usuario: Obtiene el último escaneo registrado de cada una de sus mascotas.
    Pensado específicamente para renderizar el mapa general del usuario común.
    """
    # Extraemos el ID del usuario del token/dependencia (ajustalo si en tu dict se llama 'id')
    user_id = user.id 
    
    service = ScanService(db)
    return await service.get_user_latest_scans(user_id)