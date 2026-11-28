"""
orders-service/auth.py
Módulo de Autenticación JWT y Control de Acceso Basado en Roles (RBAC)
Taller 4 - LAB 10: Autenticación JWT + RBAC
"""

from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, Callable
import os
import logging
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

# Importación de dependencias del proyecto (base de datos y modelo de usuario)
from database import get_db, User

logger = logging.getLogger("orders-auth")

# 2. Configurar la seguridad
SECRET_KEY = os.getenv("JWT_SECRET", "change-me-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

# 3. Configurar el cifrado de contraseñas
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

# Jerarquía de roles para RBAC
ROLE_HIERARCHY: Dict[str, int] = {
    "user": 1,
    "admin": 2,
    "superadmin": 3
}


# 4. Crear los modelos de datos
class Token(BaseModel):
    """Define la información que recibe el usuario cuando inicia sesión correctamente."""
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Almacena los datos que se extraen del token JWT."""
    email: Optional[str] = None
    role: Optional[str] = "user"


class UserInDB(BaseModel):
    """Define la información del usuario consultada o persistida en la base de datos."""
    email: str
    full_name: str
    role: str = "user"
    hashed_password: str


class UserCreate(BaseModel):
    """Modelo para registro de nuevos usuarios."""
    email: str = Field(..., examples=["usuario@coworking.com"], description="Correo electrónico único")
    full_name: str = Field(..., examples=["Carlos Mendoza"], description="Nombre completo del usuario")
    password: str = Field(..., examples=["User123!"], description="Contraseña en texto plano")
    role: Optional[str] = Field("user", examples=["user"], description="Rol: 'user', 'admin' o 'superadmin'")


class UserResponse(BaseModel):
    """Modelo de respuesta para usuario (nunca expone hashed_password)."""
    id: Optional[int] = Field(None, examples=[1])
    email: str = Field(..., examples=["usuario@coworking.com"])
    full_name: Optional[str] = Field(None, examples=["Carlos Mendoza"])
    role: str = Field("user", examples=["user"])

    class Config:
        from_attributes = True


class LoginJsonRequest(BaseModel):
    """Modelo para inicio de sesión enviando JSON."""
    email: Optional[str] = Field("admin@coworking.com", examples=["admin@coworking.com"], description="Correo del usuario")
    username: Optional[str] = Field(None, examples=["admin@coworking.com"], description="Alias de correo (opcional)")
    password: str = Field("Admin123!", examples=["Admin123!"], description="Contraseña del usuario")


def seed_demo_users(db: Session):
    """
    Crea o actualiza los 3 usuarios de prueba iniciales (uno por cada rol)
    para poder iniciar sesión y probar inmediatamente desde Swagger UI.
    """
    demo_users = [
        ("user@coworking.com", "Usuario Básico", "user", "User123!"),
        ("admin@coworking.com", "Administrador", "admin", "Admin123!"),
        ("superadmin@coworking.com", "Super Administrador", "superadmin", "SuperAdmin123!")
    ]
    for email, full_name, role, password in demo_users:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                email=email,
                full_name=full_name,
                role=role,
                hashed_password=get_password_hash(password)
            )
            db.add(user)
        else:
            user.role = role
            user.hashed_password = get_password_hash(password)
    try:
        db.commit()
        logger.info("Usuarios de prueba para Swagger inicializados exitosamente.")
    except Exception as e:
        db.rollback()
        logger.warning(f"Aviso al sembrar usuarios demo: {e}")


# 5. Verificar las contraseñas
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Compara una contraseña en texto plano contra el hash almacenado en la DB.
    Retorna True si coincide y False en caso contrario.
    """
    if not hashed_password:
        return False
    return pwd_context.verify(plain_password, hashed_password)


# 6. Generar hashes de contraseñas
def get_password_hash(password: str) -> str:
    """
    Convierte una contraseña en texto plano a un hash seguro mediante bcrypt.
    """
    return pwd_context.hash(password)


# 7. Crear el token de acceso JWT
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Genera y firma un token JWT con tiempo de expiración unificado a 60 minutos por defecto
    y utilizando fecha UTC con zona horaria.
    """
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# 8. Identificar al usuario autenticado
async def get_current_user(
    token: str = Depends(oauth2_scheme), 
    db: Session = Depends(get_db)
) -> User:
    """
    Valida el token JWT Bearer, extrae el identificador del usuario y consulta la base de datos
    para verificar que el usuario exista y obtener su información y rol actualizado.
    Si el token es inválido o el usuario no existe, lanza un error HTTP 401 Unauthorized.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciales de autenticación inválidas o expiradas",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: Optional[str] = payload.get("sub") or payload.get("email")
        if email is None:
            raise credentials_exception
        token_role: Optional[str] = payload.get("role", "user")
        token_data = TokenData(email=email, role=token_role)
    except JWTError:
        raise credentials_exception

    # Consultar base de datos para verificar que el usuario siga existiendo
    user = db.query(User).filter(User.email == token_data.email).first()
    if user is None:
        raise credentials_exception

    return user


# 9. Controlar los permisos según el rol
def require_role(required_role: str):
    """
    Dependencia de FastAPI para control de acceso basado en roles jerárquicos (RBAC).
    Jerarquía:
      - user: nivel 1 (usuario básico)
      - admin: nivel 2 (administrador)
      - superadmin: nivel 3 (administrador principal)
    Si el usuario tiene un nivel inferior al requerido, retorna HTTP 403 Forbidden.
    """
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        user_role = (current_user.role or "user").lower()
        user_level = ROLE_HIERARCHY.get(user_role, 1)
        required_level = ROLE_HIERARCHY.get(required_role.lower(), 1)

        if user_level < required_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permisos insuficientes. Se requiere rol '{required_role}' o superior (rol actual: '{user_role}')."
            )
        return current_user
    return role_checker


# Router de autenticación
router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(user_in: UserCreate, db: Session = Depends(get_db)):
    """
    Registra un nuevo usuario en la base de datos guardando su contraseña como hash con bcrypt.
    Valida que el correo no esté previamente registrado y asigna el rol correspondiente.
    """
    role = (user_in.role or "user").lower()
    if role not in ROLE_HIERARCHY:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Rol no válido. Los roles permitidos son: {list(ROLE_HIERARCHY.keys())}"
        )

    existing_user = db.query(User).filter(User.email == user_in.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe un usuario registrado con este correo electrónico."
        )

    hashed_pw = get_password_hash(user_in.password)
    new_user = User(
        email=user_in.email,
        full_name=user_in.full_name,
        role=role,
        hashed_password=hashed_pw
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@router.post("/login", response_model=Token)
def login_oauth2(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    """
    Inicio de sesión estándar OAuth2 (compatible con Swagger UI 'Authorize').
    Recibe username (correo) y password en formato application/x-www-form-urlencoded.
    """
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not user.hashed_password or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        data={"sub": user.email, "role": user.role or "user"}
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/login-json", response_model=Token)
def login_json(
    credentials: LoginJsonRequest,
    db: Session = Depends(get_db)
):
    """
    Inicio de sesión alternativo para clientes HTTP que envían payload JSON.
    Acepta 'email' o 'username' y 'password'.
    """
    identifier = credentials.email or credentials.username
    if not identifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debe proporcionar 'email' o 'username'"
        )

    user = db.query(User).filter(User.email == identifier).first()
    if not user or not user.hashed_password or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        data={"sub": user.email, "role": user.role or "user"}
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: User = Depends(get_current_user)):
    """
    Retorna la información del usuario autenticado actual a partir del token JWT.
    """
    return current_user
