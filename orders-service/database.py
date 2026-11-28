import os
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Enum as SQLEnum, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import enum
import time
import logging
from dotenv import load_dotenv

# Cargar variables de entorno desde .env
load_dotenv()
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

logger = logging.getLogger("orders-database")

# Configuración de URL de conexión a PostgreSQL RDS / Local
DATABASE_URL = os.getenv(
    "DATABASE_URL", 
    "postgresql://postgres:root@localhost:5432/orders_db"
)

# Manejo de pool de conexiones optimizado para AWS RDS
connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    engine = create_engine(
        DATABASE_URL,
        connect_args=connect_args
    )
else:
    # Pool de conexiones para PostgreSQL (RDS)
    engine = create_engine(
        DATABASE_URL,
        pool_size=10,          # Tamaño base del pool de conexiones
        max_overflow=20,       # Conexiones adicionales permitidas bajo carga
        pool_timeout=30,       # Segundos de espera antes de error por timeout de pool
        pool_recycle=300,      # Recicla conexiones cada 5 min para evitar timeouts de RDS
        pool_pre_ping=True     # Verifica que la conexión siga viva antes de usarla (liveness check)
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class OrderStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    space_id = Column(Integer, nullable=False, index=True)
    user_email = Column(String(255), nullable=False, index=True)
    hours = Column(Integer, nullable=False)
    space_name = Column(String(255), nullable=False)
    total_price = Column(Float, nullable=False)
    status = Column(SQLEnum(OrderStatus), default=OrderStatus.CONFIRMED, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "space_id": self.space_id,
            "user_email": self.user_email,
            "hours": self.hours,
            "space_name": self.space_name,
            "total_price": self.total_price,
            "status": self.status.value if hasattr(self.status, "value") else str(self.status),
            "created_at": self.created_at.isoformat() if self.created_at else None
        }


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=True)
    role = Column(String(50), default="user", nullable=False)
    hashed_password = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }


def get_db():
    """
    Generador de sesión SQLAlchemy para inyección de dependencias en FastAPI.
    Garantiza el cierre adecuado de la sesión y retorno al pool.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_connection(retries: int = 3, delay: float = 2.0) -> bool:
    """
    Verifica conectividad contra la base de datos con reintentos exponenciales.
    Útil para health checks y arranque de contenedores.
    """
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                return True
        except Exception as e:
            logger.warning(f"Intento {attempt}/{retries} de conexión a DB falló: {e}")
            if attempt < retries:
                time.sleep(delay * attempt)
    return False


def init_db():
    """Crea las tablas en la base de datos si no existen y asegura las columnas necesarias."""
    try:
        Base.metadata.create_all(bind=engine)
        # Asegurar columnas role y hashed_password en users si la tabla ya existía
        try:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(50) DEFAULT 'user';"))
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS hashed_password VARCHAR(255);"))
                conn.commit()
        except Exception as col_err:
            logger.warning(f"Aviso al verificar columnas en users (puede ser ignorado si no aplica): {col_err}")
        logger.info("Tablas y columnas inicializadas exitosamente.")
    except Exception as e:
        logger.error(f"Error al inicializar tablas en la base de datos: {e}")
