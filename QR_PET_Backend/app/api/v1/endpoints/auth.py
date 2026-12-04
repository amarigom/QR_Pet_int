from fastapi import APIRouter, Depends, status,Request, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.composite import AuthRegisterResponse

# 1. Imports de Esquemas (Ahora SEGUROS y directos)
from app.schemas.user import UserCreate, UserLogin, TokenResponse, UserResponse, UserUpdate

# 2. Core y Seguridad
from app.core.database import get_db
from app.core.rate_limit import check_auth_rate_limit
from app.api.v1.dependencies import get_current_user
from fastapi import Body
from app.services.auth_service import AuthService
from app.models.user import User 
from app.core.auth import create_access_token
from app.schemas.veterinario import (
    AccountActivation,
    RegistroVeterinarioCreate,
    AuthVeterinarioRegisterResponse,
)
# Importamos el modelo para la anotación del Depends

router = APIRouter(prefix="/auth", tags=["Autenticación"])

@router.post("/activate-account", response_model=UserResponse)
async def activate_account(
    data: AccountActivation,
    db: AsyncSession = Depends(get_db),
):
    return await AuthService(db).activate_client_account(data)

@router.post("/register", response_model=AuthRegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserCreate,
    rate_limit: None = Depends(check_auth_rate_limit),
    db: AsyncSession = Depends(get_db)
):
    """
    Registra un nuevo usuario en el sistema.
    """
    auth_service = AuthService(db)
    
    # 1. retorna el objeto de la base de datos)
    new_user = await auth_service.register(user_data)
    
    
    access_token = create_access_token(data={"sub": str(new_user.id)})
    
    # 3. Armamos la estructura que machea con AuthRegisterResponse
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": new_user  # Pydantic se encarga de transformarlo a UserResponse solo
    }
@router.post("/login", response_model=TokenResponse)
async def login(
    rate_limit: None = Depends(check_auth_rate_limit),
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db)
):
    """
    Endpoint compatible con OAuth2 para obtener el access_token.
    """
    auth_service = AuthService(db)
    
    login_data = UserLogin(
        email=form_data.username, 
        password=form_data.password
    )
    return await auth_service.login(login_data)


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """
    Retorna el perfil del usuario actual autenticado de forma limpia.
    """
    try:
        return UserResponse(
            id=current_user.id,
            email=current_user.email,
            nombre=current_user.nombre,
            telefono=current_user.telefono,
            rol=current_user.rol,
            avatar_url=current_user.avatar_url,
            created_at=current_user.created_at,
            whatsapp_recordatorios_consent=current_user.whatsapp_recordatorios_consent,
        )
    except Exception as e:
        # Imprime la falla exacta en la consola de Uvicorn/FastAPI
        print(f"ERROR CONCRETO EN USERRESPONSE: {type(e).__name__} - {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Error al serializar el perfil de usuario: {str(e)}"
        )

@router.put("/me", response_model=UserResponse)
async def update_me(
    user_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db) # 👈 Inyectamos la sesión primero
):
    """
    Actualiza el perfil del usuario autenticado de forma segura.
    """
    try:
        # 🎯 Instanciamos el servicio pasándole la DB manualmente para evitar el error de FastAPI
        auth_service = AuthService(db) 
        
        updated_user = await auth_service.update_user_profile(
            user_id=current_user.id, 
            user_data=user_data
        )
        return updated_user
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
        
   
@router.post("/register-veterinario", response_model=AuthVeterinarioRegisterResponse, status_code=status.HTTP_201_CREATED)
async def register_veterinario(
    vet_data: RegistroVeterinarioCreate, 
    db: AsyncSession = Depends(get_db)
):
    """Registra una clínica o profesional veterinario en la plataforma."""
    auth_service = AuthService(db)
    return await auth_service.register_veterinario(vet_data)