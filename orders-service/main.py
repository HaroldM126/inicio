import os
import logging
from fastapi import FastAPI, HTTPException, Query, Path, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import httpx
from datetime import datetime

from database import get_db, SessionLocal, Order, User, OrderStatus, test_connection, init_db
from auth import router as auth_router, get_current_user, require_role, UserInDB, seed_demo_users
from middleware import (
    rate_limit_middleware, 
    rate_limiter, 
    catalog_circuit, 
    call_catalog_with_breaker, 
    retry_with_backoff
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("orders-service")

app = FastAPI(title="Coworking Orders Service", version="2.0.0")

# Registrar Middleware de Rate Limiting (LAB 11)
app.middleware("http")(rate_limit_middleware)

# Registrar Router de Autenticación y RBAC (LAB 10)
app.include_router(auth_router)

# URL del servicio de catálogo (admite local o AWS Lambda desplegado en LAB 6)
LAMBDA_CATALOG_URL = "https://k1h74jypdi.execute-api.us-east-2.amazonaws.com/Prod"
CATALOG_SERVICE_URL = os.getenv("CATALOG_SERVICE_URL", LAMBDA_CATALOG_URL)
ANALYTICS_SERVICE_URL = os.getenv("ANALYTICS_SERVICE_URL", "http://localhost:8003")


class OrderResponse(BaseModel):
    id: int
    space_id: int
    user_email: str
    hours: int
    space_name: str
    total_price: float
    status: str
    created_at: Optional[str] = None


@app.on_event("startup")
def on_startup():
    logger.info("Iniciando orders-service y verificando conexión a PostgreSQL RDS...")
    db_connected = test_connection(retries=2, delay=1.0)
    if db_connected:
        logger.info("Conexión exitosa a PostgreSQL RDS.")
        init_db()
        # Sembrar usuarios iniciales para pruebas directas en Swagger
        try:
            with SessionLocal() as db:
                seed_demo_users(db)
        except Exception as seed_err:
            logger.warning(f"Aviso al sembrar usuarios demo: {seed_err}")
    else:
        logger.warning("No se pudo conectar a PostgreSQL en el arranque. Las solicitudes reintentarán la conexión vía pool.")


@app.get("/health")
def health_check():
    db_status = "connected" if test_connection(retries=1, delay=0.5) else "disconnected"
    return {
        "status": "ok", 
        "service": "orders-service",
        "database": {
            "type": "PostgreSQL RDS",
            "status": db_status
        }
    }


def emit_analytics_event(event_type: str, payload: dict):
    """
    Envía métricas/eventos de forma asíncrona hacia analytics-service.
    Incluye timeout y fallback a localhost si se ejecuta fuera de Docker.
    """
    targets = [
        f"{ANALYTICS_SERVICE_URL}/events",
        "http://localhost:8003/events",
        "http://127.0.0.1:8003/events"
    ]
    for endpoint in targets:
        try:
            with httpx.Client(timeout=3.0) as client:
                res = client.post(endpoint, json={"event_type": event_type, "payload": payload})
                if res.status_code == 200:
                    return
        except Exception:
            continue
    logger.warning("No se pudo contactar a analytics-service (continúa flujo de orden).")


@app.post("/orders", summary="Crear una orden de reserva de espacio (Requiere autenticación)")
async def create_order(
    space_id: int = Query(1, description="ID del espacio a reservar", examples=[1]),
    user_email: Optional[str] = Query(None, description="Correo del usuario (opcional, por defecto el del token)", examples=["user@coworking.com"]),
    hours: int = Query(2, gt=0, description="Cantidad de horas de reserva", examples=[2]),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    effective_email = user_email or current_user.email

    # 1. Consultar al catálogo protegiendo la llamada con Circuit Breaker y Retry with Backoff
    endpoints_to_try = [
        f"{CATALOG_SERVICE_URL}/spaces/{space_id}",
        f"{LAMBDA_CATALOG_URL}/spaces/{space_id}",
        f"http://localhost:8001/spaces/{space_id}"
    ]

    async def fetch_catalog_space():
        last_error = None
        for endpoint in endpoints_to_try:
            try:
                return await call_catalog_with_breaker(endpoint)
            except HTTPException as he:
                if he.status_code == 404:
                    raise he
                last_error = he
            except Exception as ex:
                last_error = ex
        if isinstance(last_error, HTTPException):
            raise last_error
        raise HTTPException(status_code=503, detail="Catalog service unavailable")

    # Ejecutar consulta con Retry with Backoff (máximo 3 intentos con espera progresiva)
    try:
        space_data = await retry_with_backoff(fetch_catalog_space, max_retries=3, base_delay=0.5)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Error consultando catálogo tras reintentos: {str(e)}")

    # Validación contractural de precio por hora (soporta retrocompatibilidad)
    price_per_hour = space_data.get("price_per_hour") or space_data.get("hourly_rate")
    if price_per_hour is None:
        raise HTTPException(
            status_code=500, 
            detail="Error de contrato: 'price_per_hour' no proporcionado por el servicio de catálogo"
        )
    total_price = float(price_per_hour) * hours
    space_name = space_data.get("name", f"Space {space_id}")

    # 2. Registrar o validar usuario en tabla users (PostgreSQL RDS)
    try:
        user = db.query(User).filter(User.email == effective_email).first()
        if not user:
            user = User(
                email=effective_email,
                full_name=effective_email.split("@")[0].capitalize(),
                role="user"
            )
            db.add(user)
            db.flush()

        # 3. Guardar orden en tabla orders (PostgreSQL RDS)
        new_order = Order(
            space_id=space_id,
            user_email=effective_email,
            hours=hours,
            space_name=space_name,
            total_price=total_price,
            status=OrderStatus.CONFIRMED,
            created_at=datetime.utcnow()
        )
        db.add(new_order)
        db.commit()
        db.refresh(new_order)
        order_dict = new_order.to_dict()
    except Exception as e:
        db.rollback()
        logger.error(f"Error al guardar la orden en PostgreSQL RDS: {e}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

    # 4. Enviar telemetría/evento hacia analytics-service (MongoDB Atlas)
    emit_analytics_event("ORDER_CREATED", order_dict)

    return order_dict


@app.get("/orders")
def get_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Obtiene la lista de órdenes persistidas en PostgreSQL RDS.
    - Rol 'admin' o 'superadmin': visualiza todas las órdenes del sistema.
    - Rol 'user': visualiza únicamente sus propias órdenes.
    """
    try:
        user_role = (current_user.role or "user").lower()
        if user_role in ("admin", "superadmin"):
            orders = db.query(Order).order_by(Order.id.desc()).all()
        else:
            orders = db.query(Order).filter(Order.user_email == current_user.email).order_by(Order.id.desc()).all()
        return [order.to_dict() for order in orders]
    except Exception as e:
        logger.error(f"Error al consultar órdenes: {e}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.get("/orders/{order_id}", summary="Consultar orden por ID (Requiere autenticación)")
def get_order_by_id(
    order_id: int = Path(..., description="ID numérico de la orden a consultar", examples=[1]), 
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Obtiene el detalle de una orden específica desde PostgreSQL RDS."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    user_role = (current_user.role or "user").lower()
    if user_role not in ("admin", "superadmin") and order.user_email != current_user.email:
        raise HTTPException(
            status_code=403, 
            detail="No tienes permisos para consultar esta orden."
        )
    return order.to_dict()


# Endpoints protegidos con RBAC según LAB 10
@app.get("/admin")
async def panel_admin(
    current_user: User = Depends(require_role("admin"))
):
    """
    Ruta protegida por rol.
    Permitido para usuarios con rol 'admin' o 'superadmin'.
    Usuarios con rol 'user' reciben HTTP 403 Forbidden.
    """
    return {
        "mensaje": "Acceso autorizado",
        "usuario": current_user.email,
        "rol": current_user.role
    }


@app.get("/superadmin")
async def panel_superadmin(
    current_user: User = Depends(require_role("superadmin"))
):
    """
    Ruta protegida exclusivamente para rol 'superadmin'.
    Usuarios con rol 'admin' o 'user' reciben HTTP 403 Forbidden.
    """
    return {
        "mensaje": "Acceso de superadministrador autorizado",
        "usuario": current_user.email,
        "rol": current_user.role
    }


catalog_events_log = []

@app.post("/catalog-events")
def handle_catalog_event(event_data: dict):
    """
    Endpoint para recibir notificaciones de eventos desde la Lambda consumer
    cuando cambia la disponibilidad de un espacio en el catálogo.
    """
    logger.info(f"Evento de catálogo recibido en orders-service: {event_data}")
    catalog_events_log.append(event_data)
    
    # Reenviar evento recibido a analytics-service
    emit_analytics_event("CATALOG_AVAILABILITY_CHANGED", event_data)

    return {
        "status": "received",
        "message": f"Disponibilidad de espacio {event_data.get('space_id')} actualizada",
        "event": event_data
    }


@app.get("/catalog-events")
def get_catalog_events():
    return catalog_events_log


# ============================================================================
# Endpoints de Monitoreo y Resiliencia (LAB 11)
# ============================================================================
@app.get(
    "/resilience/status", 
    tags=["Resiliencia (LAB 11)"], 
    summary="Consultar estado de Rate Limiter y Circuit Breaker"
)
def get_resilience_status():
    """
    Retorna el estado actual del Rate Limiter (solicitudes e IPs registradas)
    y del Circuit Breaker (estado CLOSED, OPEN o HALF_OPEN, fallos y tiempos).
    """
    return {
        "rate_limiter": {
            "max_requests": rate_limiter.max_requests,
            "window_seconds": rate_limiter.window_seconds,
            "tracked_clients_count": len(rate_limiter.requests),
            "status": "active"
        },
        "circuit_breaker": {
            "target_service": "catalog-service",
            "state": catalog_circuit.state.upper(),
            "failure_count": catalog_circuit.failure_count,
            "failure_threshold": catalog_circuit.failure_threshold,
            "recovery_timeout_seconds": catalog_circuit.recovery_timeout,
            "last_failure_timestamp": catalog_circuit.last_failure_time
        }
    }


@app.post(
    "/resilience/circuit-breaker/trip", 
    tags=["Resiliencia (LAB 11)"], 
    summary="Forzar Circuit Breaker a OPEN (Simular caída de catálogo)"
)
def trip_circuit_breaker():
    """
    Fuerza el Circuit Breaker al estado OPEN para simular una caída de catalog-service
    y comprobar la protección y fallo rápido (HTTP 503) en Swagger.
    """
    catalog_circuit.trip()
    return {
        "status": "tripped",
        "state": catalog_circuit.state.upper(),
        "message": "Circuit Breaker forzado a OPEN. Nuevas llamadas a catálogo serán bloqueadas de inmediato."
    }


@app.post(
    "/resilience/circuit-breaker/reset", 
    tags=["Resiliencia (LAB 11)"], 
    summary="Restablecer Circuit Breaker a CLOSED (Recuperación)"
)
def reset_circuit_breaker():
    """
    Restablece el Circuit Breaker al estado normal CLOSED.
    """
    catalog_circuit.reset()
    return {
        "status": "reset",
        "state": catalog_circuit.state.upper(),
        "message": "Circuit Breaker restablecido a CLOSED. Funcionamiento normal reactivado."
    }


@app.post(
    "/resilience/rate-limiter/reset", 
    tags=["Resiliencia (LAB 11)"], 
    summary="Reiniciar contador del Rate Limiter"
)
def reset_rate_limiter():
    """
    Reinicia el historial de peticiones por IP del Rate Limiter.
    """
    rate_limiter.reset()
    return {
        "status": "reset",
        "message": "Contadores del Rate Limiter reiniciados a cero."
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8002, reload=True)
