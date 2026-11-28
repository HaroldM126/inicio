"""
orders-service/middleware.py
Mecanismos de Resiliencia y Estabilidad:
1. Rate Limiter (Token bucket / Sliding window por IP)
2. Circuit Breaker (Protección contra fallos en servicios externos)
3. Retry with Exponential Backoff (Reintentos progresivos ante fallos transitorios)
Taller 4 - LAB 11
"""

import time
from collections import defaultdict
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
import asyncio
import httpx
import logging
from typing import Callable, Any, Optional

logger = logging.getLogger("orders-resilience")


# ============================================================================
# 2. RATE LIMITER: Limitar la cantidad de solicitudes por IP
# ============================================================================
class RateLimiter:
    """
    Controlador de límite de tasa (Rate Limiting) basado en ventana deslizante por IP.
    Evita abusos y sobrecargas en la API bloqueando solicitudes que excedan el límite.
    """
    def __init__(self, max_requests: int = 100, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = defaultdict(list)

    def is_allowed(self, client_id: str) -> bool:
        """
        Verifica si la solicitud de la IP está permitida dentro de la ventana de tiempo.
        Limpia las marcas de tiempo con más de window_seconds y cuenta las restantes.
        """
        now = time.time()
        # Eliminar las solicitudes que tengan más de window_seconds (60s)
        self.requests[client_id] = [
            t for t in self.requests[client_id] if now - t < self.window_seconds
        ]

        if len(self.requests[client_id]) >= self.max_requests:
            return False

        # Registrar la nueva solicitud permitida
        self.requests[client_id].append(now)
        return True

    def reset(self, client_id: Optional[str] = None):
        """Reinicia el historial de solicitudes (útil para pruebas y mantenimiento)."""
        if client_id:
            self.requests.pop(client_id, None)
        else:
            self.requests.clear()


# Instancia global del Rate Limiter (100 solicitudes cada 60 segundos por IP)
rate_limiter = RateLimiter(max_requests=100, window_seconds=60)


async def rate_limit_middleware(request: Request, call_next):
    """
    Middleware HTTP para FastAPI.
    Intercepta cada solicitud entrante, identifica la IP real (incluso tras proxys)
    y devuelve HTTP 429 Too Many Requests con encabezado 'Retry-After: 60' si se excede el límite.
    """
    # Identificar la IP del cliente (soporta cabecera X-Forwarded-For para balanceadores)
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        client_ip = forwarded.split(",")[0].strip()
    elif request.client:
        client_ip = request.client.host
    else:
        client_ip = "127.0.0.1"

    # Ignorar documentación /docs y /openapi.json del rate limit estricto si se desea navegación fluida
    if not rate_limiter.is_allowed(client_ip):
        logger.warning(f"Rate limit excedido para la IP: {client_ip}")
        return JSONResponse(
            status_code=429,
            content={
                "error": "Too many requests",
                "message": "Has excedido el límite de solicitudes permitidas. Por favor espera antes de reintentar.",
                "client_ip": client_ip,
                "retry_after_seconds": 60
            },
            headers={"Retry-After": "60"}
        )

    response = await call_next(request)
    return response


# ============================================================================
# 3. CIRCUIT BREAKER: Proteger llamadas a servicios externos
# ============================================================================
class CircuitBreaker:
    """
    Patrón Circuit Breaker con tres estados:
    - CLOSED: Funcionamiento normal, solicitudes permitidas.
    - OPEN: Bloqueado temporalmente tras alcanzar el umbral de fallos consecutivos.
    - HALF_OPEN: Permite una solicitud de prueba para verificar si el servicio externo se recuperó.
    """
    STATE_CLOSED = "closed"
    STATE_OPEN = "open"
    STATE_HALF_OPEN = "half_open"

    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = 0.0
        self.state = self.STATE_CLOSED

    def can_execute(self) -> bool:
        """
        Determina si se permite realizar la llamada al servicio externo según el estado actual.
        """
        now = time.time()
        if self.state == self.STATE_CLOSED:
            return True

        if self.state == self.STATE_OPEN:
            # Comprobar si ya transcurrió el tiempo de recuperación (60 segundos)
            if now - self.last_failure_time >= self.recovery_timeout:
                logger.info(f"Tiempo de recuperación ({self.recovery_timeout}s) transcurrido. Cambiando estado a HALF_OPEN.")
                self.state = self.STATE_HALF_OPEN
                return True
            return False

        if self.state == self.STATE_HALF_OPEN:
            # Permite una prueba de recuperación
            return True

        return False

    def record_success(self):
        """Registra una operación exitosa: reinicia contador y cierra el circuito."""
        self.failure_count = 0
        self.state = self.STATE_CLOSED
        logger.info("Operación exitosa en servicio externo. Circuit Breaker cerrado (CLOSED).")

    def record_failure(self):
        """Registra una operación fallida: incrementa contador y abre el circuito si alcanza el umbral."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        logger.warning(f"Fallo en servicio externo ({self.failure_count}/{self.failure_threshold}).")
        if self.failure_count >= self.failure_threshold:
            self.state = self.STATE_OPEN
            logger.error(f"Umbral de fallos alcanzado. Circuit Breaker abierto (OPEN) durante {self.recovery_timeout}s.")

    def trip(self):
        """Fuerza la apertura del circuito (útil para demostración y testing)."""
        self.failure_count = self.failure_threshold
        self.last_failure_time = time.time()
        self.state = self.STATE_OPEN

    def reset(self):
        """Fuerza el restablecimiento del circuito a estado cerrado (CLOSED)."""
        self.failure_count = 0
        self.last_failure_time = 0.0
        self.state = self.STATE_CLOSED


# Controlador específico para el servicio de catálogo
catalog_circuit = CircuitBreaker(failure_threshold=5, recovery_timeout=60)


async def call_catalog_with_breaker(url: str) -> dict:
    """
    Ejecuta una petición GET al servicio de catálogo protegiéndola mediante el Circuit Breaker.
    - Si el circuito está OPEN: lanza inmediatamente HTTPException 503 (fast-fail).
    - Espera máximo 5 segundos por la respuesta.
    - Si responde 200 OK: registra éxito y retorna datos JSON.
    - Si falla o da timeout: registra fallo y devuelve HTTP 503.
    """
    if not catalog_circuit.can_execute():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"El servicio de catálogo está temporalmente no disponible (Circuit Breaker: {catalog_circuit.state.upper()}). "
                f"Llamada bloqueada preventivamente para proteger el sistema."
            )
        )

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                catalog_circuit.record_success()
                return resp.json()
            elif resp.status_code == 404:
                # 404 significa que el espacio no existe, no que el servicio esté caído
                raise HTTPException(status_code=404, detail="Space not found in catalog")
            else:
                catalog_circuit.record_failure()
                raise HTTPException(
                    status_code=resp.status_code, 
                    detail=f"Error retornado por servicio de catálogo: {resp.text}"
                )
    except HTTPException:
        # Reenviar excepciones HTTP explícitas (como el 404)
        raise
    except Exception as e:
        catalog_circuit.record_failure()
        logger.error(f"Excepción al contactar catálogo ({url}): {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Catalog service unavailable: {str(e)}"
        )


# ============================================================================
# 4. RETRY WITH BACKOFF: Reintentos con espera exponencial
# ============================================================================
async def retry_with_backoff(
    func: Callable[[], Any], 
    max_retries: int = 3, 
    base_delay: float = 1.0
) -> Any:
    """
    Ejecuta una función asíncrona reintentándola hasta max_retries veces en caso de fallo,
    aplicando espera exponencial progresiva entre cada intento:
      - Intento 1: espera base_delay * 2^0 = 1.0s
      - Intento 2: espera base_delay * 2^1 = 2.0s
      - Intento 3: si vuelve a fallar, lanza la última excepción.
    """
    last_exception = None

    for attempt in range(max_retries):
        try:
            return await func()
        except Exception as e:
            last_exception = e
            if attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)
                logger.warning(
                    f"Retry {attempt + 1}/{max_retries} after {delay}s: {str(e)}"
                )
                print(f"Retry {attempt + 1}/{max_retries} after {delay}s: {str(e)}")
                await asyncio.sleep(delay)

    raise last_exception
