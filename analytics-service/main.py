import logging
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, Dict, Any

from mongodb_client import (
    MongoDBManager,
    record_event,
    record_log,
    get_top_spaces,
    get_revenue_analytics,
    get_user_analytics,
    get_kpis_summary
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("analytics-service")

app = FastAPI(title="Coworking Analytics Service", version="1.0.0")


class EventRequest(BaseModel):
    event_type: str
    payload: Dict[str, Any]


class LogRequest(BaseModel):
    service: str
    level: str = "INFO"
    message: str
    details: Optional[Dict[str, Any]] = None


@app.on_event("startup")
def on_startup():
    logger.info("Iniciando analytics-service y conectando con MongoDB Atlas...")
    MongoDBManager.get_client()


@app.get("/health")
def health_check():
    connected = MongoDBManager.is_connected()
    return {
        "status": "ok",
        "service": "analytics-service",
        "database": {
            "type": "MongoDB Atlas",
            "status": "connected" if connected else "disconnected"
        }
    }


@app.post("/events")
def ingest_event(req: EventRequest):
    """
    Recibe eventos asíncronos de órdenes o cambios de catálogo para analytics.
    """
    try:
        saved_event = record_event(req.event_type, req.payload)
        return {"status": "recorded", "event": saved_event}
    except Exception as e:
        logger.error(f"Error registrando evento en MongoDB Atlas: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/logs")
def ingest_log(req: LogRequest):
    """
    Recibe logs centralizados para auditoría en MongoDB Atlas.
    """
    try:
        saved_log = record_log(req.service, req.level, req.message, req.details)
        return {"status": "logged", "log": saved_log}
    except Exception as e:
        logger.error(f"Error registrando log: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/analytics/top-spaces")
def analytics_top_spaces(limit: int = Query(5, ge=1, le=50)):
    """
    Retorna los espacios con mayor demanda y facturación en la plataforma.
    """
    return get_top_spaces(limit=limit)


@app.get("/analytics/revenue")
def analytics_revenue(days: int = Query(30, ge=1, le=365)):
    """
    Retorna la tendencia de facturación diaria acumulada.
    """
    return get_revenue_analytics(days=days)


@app.get("/analytics/users")
def analytics_users(limit: int = Query(10, ge=1, le=100)):
    """
    Retorna los usuarios más activos y su métrica de consumo.
    """
    return get_user_analytics(limit=limit)


@app.get("/analytics/kpis")
def analytics_kpis():
    """
    Retorna los KPIs globales de la plataforma calculados en tiempo real.
    """
    return get_kpis_summary()


@app.get("/analytics/events")
def list_raw_events(limit: int = Query(20, ge=1, le=100)):
    """
    Lista los eventos recientes registrados en MongoDB Atlas.
    """
    db = MongoDBManager.get_db()
    if db is None:
        return []
    
    events = list(db["order_events"].find().sort("created_at", -1).limit(limit))
    for e in events:
        e["_id"] = str(e["_id"])
        if isinstance(e.get("created_at"), object) and hasattr(e.get("created_at"), "isoformat"):
            e["created_at"] = e["created_at"].isoformat()
    return events


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8003, reload=True)
