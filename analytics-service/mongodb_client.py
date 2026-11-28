import os
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from datetime import datetime, timedelta
import logging
import time
from dotenv import load_dotenv

# Cargar variables de entorno desde .env
load_dotenv()
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

logger = logging.getLogger("analytics-mongodb")

# URI de conexión a MongoDB Atlas
# Puede configurarse mediante la variable de entorno MONGO_URI
DEFAULT_MONGO_URI = "mongodb+srv://admin:coworking2026@cluster0.mongodb.net/?retryWrites=true&w=majority"
MONGO_URI = os.getenv("MONGO_URI", DEFAULT_MONGO_URI)
DATABASE_NAME = os.getenv("MONGO_DB_NAME", "coworking_analytics")

class MongoDBManager:
    _client = None
    _db = None

    @classmethod
    def get_client(cls, max_retries: int = 3, retry_delay: float = 2.0):
        """
        Retorna la instancia del cliente de MongoDB con connection pooling y reintentos.
        Manejo de pool optimizado para MongoDB Atlas:
        - maxPoolSize: Máximo número de conexiones en el pool
        - minPoolSize: Mínimo número de conexiones listas
        - maxIdleTimeMS: Cierra conexiones inactivas
        - retryWrites / retryReads: Resiliencia ante fallos transitorios de red
        """
        if cls._client is None:
            for attempt in range(1, max_retries + 1):
                try:
                    logger.info(f"Intentando conectar a MongoDB Atlas (intento {attempt}/{max_retries})...")
                    cls._client = MongoClient(
                        MONGO_URI,
                        maxPoolSize=50,
                        minPoolSize=5,
                        maxIdleTimeMS=45000,
                        serverSelectionTimeoutMS=5000,
                        connectTimeoutMS=5000,
                        socketTimeoutMS=10000,
                        retryWrites=True,
                        retryReads=True
                    )
                    # Forzar verificación de conexión
                    cls._client.admin.command('ping')
                    cls._db = cls._client[DATABASE_NAME]
                    logger.info(f"Conexión exitosa a MongoDB Atlas, base de datos: '{DATABASE_NAME}'.")
                    cls.init_indexes()
                    break
                except (ConnectionFailure, ServerSelectionTimeoutError, Exception) as e:
                    logger.warning(f"Error de conexión a MongoDB Atlas en intento {attempt}: {e}")
                    cls._client = None
                    cls._db = None
                    if attempt < max_retries:
                        time.sleep(retry_delay * attempt)
                    else:
                        logger.error("No se pudo conectar a MongoDB Atlas tras varios intentos.")
        return cls._client

    @classmethod
    def get_db(cls):
        if cls._db is None:
            cls.get_client()
        return cls._db

    @classmethod
    def is_connected(cls) -> bool:
        """Ping rápido para health checks."""
        try:
            client = cls.get_client(max_retries=1)
            if client is None:
                return False
            client.admin.command('ping')
            return True
        except Exception:
            return False

    @classmethod
    def init_indexes(cls):
        """
        LAB 9: Configuración de índices en colecciones de MongoDB Atlas
        para optimizar las consultas de analytics y reportes.
        """
        try:
            if cls._db is None:
                return

            events_col = cls._db["order_events"]
            # 1. Índice para búsquedas por tipo de evento
            events_col.create_index([("event_type", 1)], background=True)
            # 2. Índice temporal para filtros y ordenamientos por fecha
            events_col.create_index([("created_at", -1)], background=True)
            # 3. Índice en campos del payload
            events_col.create_index([("payload.space_id", 1)], background=True)
            events_col.create_index([("payload.user_email", 1)], background=True)
            # 4. Índice compuesto para analytics de espacios en el tiempo
            events_col.create_index(
                [("payload.space_id", 1), ("created_at", -1)], 
                background=True, 
                name="idx_space_date"
            )

            # Colección de logs
            logs_col = cls._db["system_logs"]
            logs_col.create_index([("timestamp", -1)], background=True)
            logs_col.create_index([("service", 1), ("timestamp", -1)], background=True)

            logger.info("Índices de MongoDB Atlas creados/verificados correctamente.")
        except Exception as e:
            logger.warning(f"Aviso al configurar índices en MongoDB: {e}")


# --- Operaciones y Queries de Analytics ---

def record_event(event_type: str, payload: dict) -> dict:
    """Inserta un nuevo evento de telemetría o de orden en MongoDB Atlas."""
    db = MongoDBManager.get_db()
    if db is None:
        raise ConnectionFailure("MongoDB Atlas no disponible")

    doc = {
        "event_type": event_type,
        "payload": payload,
        "created_at": datetime.utcnow(),
        "timestamp": datetime.utcnow().isoformat()
    }
    result = db["order_events"].insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    doc["created_at"] = doc["created_at"].isoformat()
    return doc


def record_log(service: str, level: str, message: str, details: dict = None) -> dict:
    """Inserta un registro de log de auditoría en MongoDB Atlas."""
    db = MongoDBManager.get_db()
    if db is None:
        return {}

    log_doc = {
        "service": service,
        "level": level.upper(),
        "message": message,
        "details": details or {},
        "timestamp": datetime.utcnow()
    }
    result = db["system_logs"].insert_one(log_doc)
    log_doc["_id"] = str(result.inserted_id)
    log_doc["timestamp"] = log_doc["timestamp"].isoformat()
    return log_doc


def get_top_spaces(limit: int = 5) -> list:
    """
    Query de Analytics: Espacios más reservados y facturación generada.
    Utiliza Aggregation Pipeline de MongoDB:
    1. $match: filtra eventos de orden creada
    2. $group: agrupa por space_id calculando métricas
    3. $sort: ordena por total de reservas descendente
    4. $limit: limita resultados
    """
    db = MongoDBManager.get_db()
    if db is None:
        return []

    pipeline = [
        {
            "$match": {
                "event_type": "ORDER_CREATED",
                "payload.space_id": {"$exists": True}
            }
        },
        {
            "$group": {
                "_id": "$payload.space_id",
                "space_name": {"$first": "$payload.space_name"},
                "total_reservations": {"$sum": 1},
                "total_revenue": {"$sum": "$payload.total_price"},
                "total_hours": {"$sum": "$payload.hours"}
            }
        },
        {
            "$sort": {
                "total_reservations": -1,
                "total_revenue": -1
            }
        },
        {
            "$limit": limit
        },
        {
            "$project": {
                "_id": 0,
                "space_id": "$_id",
                "space_name": "$space_name",
                "total_reservations": "$total_reservations",
                "total_revenue": "$total_revenue",
                "total_hours": "$total_hours"
            }
        }
    ]
    results = list(db["order_events"].aggregate(pipeline))
    for r in results:
        r["total_revenue"] = round(float(r.get("total_revenue", 0.0)), 2)
    return results


def get_revenue_analytics(days: int = 30) -> list:
    """
    Query de Analytics: Facturación diaria acumulada de los últimos N días.
    """
    db = MongoDBManager.get_db()
    if db is None:
        return []

    start_date = datetime.utcnow() - timedelta(days=days)

    pipeline = [
        {
            "$match": {
                "event_type": "ORDER_CREATED",
                "created_at": {"$gte": start_date}
            }
        },
        {
            "$group": {
                "_id": {
                    "$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}
                },
                "daily_revenue": {"$sum": "$payload.total_price"},
                "orders_count": {"$sum": 1},
                "hours_booked": {"$sum": "$payload.hours"}
            }
        },
        {
            "$sort": {"_id": 1}
        },
        {
            "$project": {
                "_id": 0,
                "date": "$_id",
                "daily_revenue": "$daily_revenue",
                "orders_count": "$orders_count",
                "hours_booked": "$hours_booked"
            }
        }
    ]
    results = list(db["order_events"].aggregate(pipeline))
    for r in results:
        r["daily_revenue"] = round(float(r.get("daily_revenue", 0.0)), 2)
    return results


def get_user_analytics(limit: int = 10) -> list:
    """
    Query de Analytics: Usuarios más activos y gasto total.
    """
    db = MongoDBManager.get_db()
    if db is None:
        return []

    pipeline = [
        {
            "$match": {
                "event_type": "ORDER_CREATED",
                "payload.user_email": {"$exists": True}
            }
        },
        {
            "$group": {
                "_id": "$payload.user_email",
                "total_orders": {"$sum": 1},
                "total_spent": {"$sum": "$payload.total_price"},
                "total_hours": {"$sum": "$payload.hours"}
            }
        },
        {
            "$sort": {"total_spent": -1}
        },
        {
            "$limit": limit
        },
        {
            "$project": {
                "_id": 0,
                "user_email": "$_id",
                "total_orders": "$total_orders",
                "total_spent": "$total_spent",
                "total_hours": "$total_hours"
            }
        }
    ]
    results = list(db["order_events"].aggregate(pipeline))
    for r in results:
        r["total_spent"] = round(float(r.get("total_spent", 0.0)), 2)
    return results


def get_kpis_summary() -> dict:
    """
    Query de Analytics: Resumen general de KPIs de la plataforma.
    """
    db = MongoDBManager.get_db()
    if db is None:
        return {
            "total_orders": 0,
            "total_revenue": 0.0,
            "total_hours": 0,
            "unique_users": 0
        }

    pipeline = [
        {
            "$match": {
                "event_type": "ORDER_CREATED"
            }
        },
        {
            "$group": {
                "_id": None,
                "total_orders": {"$sum": 1},
                "total_revenue": {"$sum": "$payload.total_price"},
                "total_hours": {"$sum": "$payload.hours"},
                "users": {"$addToSet": "$payload.user_email"}
            }
        },
        {
            "$project": {
                "_id": 0,
                "total_orders": "$total_orders",
                "total_revenue": "$total_revenue",
                "total_hours": "$total_hours",
                "unique_users": {"$size": "$users"}
            }
        }
    ]
    result = list(db["order_events"].aggregate(pipeline))
    if result:
        res = result[0]
        res["total_revenue"] = round(float(res.get("total_revenue", 0.0)), 2)
        return res
    return {
        "total_orders": 0,
        "total_revenue": 0.0,
        "total_hours": 0,
        "unique_users": 0
    }
