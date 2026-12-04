import ipaddress
import os
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from limits import parse
from slowapi import Limiter

from app.utils.logger import logger


def is_serverless() -> bool:
    return bool(os.getenv("VERCEL"))


def client_ip(request: Request) -> str:
    if is_serverless():
        address = request.headers.get("x-real-ip", "")
    else:
        address = request.client.host if request.client else ""
    try:
        return str(ipaddress.ip_address(address))
    except ValueError:
        logger.error("No se pudo determinar la IP para limitar autenticación")
        raise HTTPException(
            status_code=503,
            detail="Protección de autenticación no disponible",
            headers={"Retry-After": "30"},
        )


def check_auth_rate_limit(request: Request) -> None:
    requires_redis = is_serverless() or os.getenv("ENVIRONMENT", "development") != "development"
    if requires_redis and not valid_redis_url(os.getenv("REDIS_URL", "")):
        logger.error("REDIS_URL no está configurada correctamente para el limitador")
        raise HTTPException(
            status_code=503,
            detail="Protección de autenticación no disponible",
            headers={"Retry-After": "30"},
        )
    if not limiter.limiter.hit(parse("5/minute"), client_ip(request), request.url.path):
        raise HTTPException(status_code=429, detail="Demasiados intentos. Intentá nuevamente más tarde.")


def valid_redis_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return parsed.scheme in {"redis", "rediss"} and bool(parsed.hostname)
    except ValueError:
        return False


redis_url = os.getenv("REDIS_URL", "")
storage_uri = redis_url if valid_redis_url(redis_url) else "memory://"
storage_options = (
    {"socket_connect_timeout": 2, "socket_timeout": 2}
    if storage_uri != "memory://"
    else {}
)
limiter = Limiter(
    key_func=client_ip,
    storage_uri=storage_uri,
    storage_options=storage_options,
    swallow_errors=False,
)
