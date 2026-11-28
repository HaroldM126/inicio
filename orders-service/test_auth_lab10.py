"""
test_auth_lab10.py
Pruebas automatizadas para validar la implementación de LAB 10: Autenticación JWT + RBAC
"""

import sys
import os
import unittest
from datetime import timedelta
from fastapi.testclient import TestClient
from jose import jwt

# Agregar el directorio actual al path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from main import app
from database import init_db, SessionLocal, User
from auth import (
    get_password_hash, 
    verify_password, 
    create_access_token, 
    SECRET_KEY, 
    ALGORITHM,
    ACCESS_TOKEN_EXPIRE_MINUTES
)

client = TestClient(app)


class TestAuthLab10(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        init_db()
        db = SessionLocal()
        # Crear usuarios de prueba para cada rol si no existen
        roles_to_seed = [
            ("test_user@example.com", "Test User", "user", "UserPass123!"),
            ("test_admin@example.com", "Test Admin", "admin", "AdminPass123!"),
            ("test_superadmin@example.com", "Test SuperAdmin", "superadmin", "SuperPass123!")
        ]
        for email, full_name, role, password in roles_to_seed:
            u = db.query(User).filter(User.email == email).first()
            if not u:
                u = User(
                    email=email,
                    full_name=full_name,
                    role=role,
                    hashed_password=get_password_hash(password)
                )
                db.add(u)
            else:
                u.role = role
                u.hashed_password = get_password_hash(password)
        db.commit()
        db.close()

    def test_01_password_hashing_and_verification(self):
        """Punto 5 y 6: Verificar y generar hashes de contraseñas"""
        raw_pw = "MiSuperPasswordSegura123!"
        hashed = get_password_hash(raw_pw)
        self.assertNotEqual(raw_pw, hashed)
        self.assertTrue(hashed.startswith("$2b$") or hashed.startswith("$2a$"))
        self.assertTrue(verify_password(raw_pw, hashed))
        self.assertFalse(verify_password("PasswordErronea", hashed))

    def test_02_jwt_creation_and_expiration(self):
        """Punto 2, 7 y 11: Token JWT con tiempo unificado a 60 min y UTC"""
        data = {"sub": "token_test@example.com", "role": "admin"}
        token = create_access_token(data)
        decoded = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        self.assertEqual(decoded["sub"], "token_test@example.com")
        self.assertEqual(decoded["role"], "admin")
        self.assertIn("exp", decoded)

    def test_03_login_oauth2(self):
        """Punto 3 y 10: Inicio de sesión en /auth/login con OAuth2PasswordRequestForm"""
        response = client.post(
            "/auth/login",
            data={"username": "test_user@example.com", "password": "UserPass123!"}
        )
        self.assertEqual(response.status_code, 200)
        json_resp = response.json()
        self.assertIn("access_token", json_resp)
        self.assertEqual(json_resp.get("token_type"), "bearer")

    def test_04_login_json(self):
        """Inicio de sesión alternativo mediante payload JSON"""
        response = client.post(
            "/auth/login-json",
            json={"email": "test_admin@example.com", "password": "AdminPass123!"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("access_token", response.json())

    def test_05_login_invalid_credentials(self):
        """Prueba credenciales incorrectas que deben retornar 401 Unauthorized"""
        response = client.post(
            "/auth/login",
            data={"username": "test_user@example.com", "password": "BadPassword"}
        )
        self.assertEqual(response.status_code, 401)

    def test_06_get_current_user_me(self):
        """Punto 8: Identificar al usuario autenticado en /auth/me"""
        login_res = client.post(
            "/auth/login-json",
            json={"email": "test_user@example.com", "password": "UserPass123!"}
        )
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        
        me_res = client.get("/auth/me", headers=headers)
        self.assertEqual(me_res.status_code, 200)
        data = me_res.json()
        self.assertEqual(data["email"], "test_user@example.com")
        self.assertEqual(data["role"], "user")
        self.assertNotIn("hashed_password", data)  # Punto 11.4: jamás exponer hashed_password

    def test_07_rbac_user_role_restrictions(self):
        """Punto 9: Controlar permisos - rol 'user' bloqueado de /admin y /superadmin"""
        login_res = client.post(
            "/auth/login",
            data={"username": "test_user@example.com", "password": "UserPass123!"}
        )
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        admin_res = client.get("/admin", headers=headers)
        self.assertEqual(admin_res.status_code, 403)

        super_res = client.get("/superadmin", headers=headers)
        self.assertEqual(super_res.status_code, 403)

    def test_08_rbac_admin_role_permissions(self):
        """Punto 9: Rol 'admin' puede acceder a /admin pero NO a /superadmin"""
        login_res = client.post(
            "/auth/login",
            data={"username": "test_admin@example.com", "password": "AdminPass123!"}
        )
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        admin_res = client.get("/admin", headers=headers)
        self.assertEqual(admin_res.status_code, 200)
        self.assertEqual(admin_res.json()["mensaje"], "Acceso autorizado")

        super_res = client.get("/superadmin", headers=headers)
        self.assertEqual(super_res.status_code, 403)

    def test_09_rbac_superadmin_role_permissions(self):
        """Punto 9: Rol 'superadmin' tiene nivel 3 y puede acceder a /admin y /superadmin"""
        login_res = client.post(
            "/auth/login",
            data={"username": "test_superadmin@example.com", "password": "SuperPass123!"}
        )
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        admin_res = client.get("/admin", headers=headers)
        self.assertEqual(admin_res.status_code, 200)

        super_res = client.get("/superadmin", headers=headers)
        self.assertEqual(super_res.status_code, 200)
        self.assertEqual(super_res.json()["mensaje"], "Acceso de superadministrador autorizado")

    def test_10_expired_token(self):
        """Punto 10: Validar rechazo de token expirado con HTTP 401"""
        expired_token = create_access_token(
            {"sub": "test_user@example.com", "role": "user"},
            expires_delta=timedelta(seconds=-10)
        )
        headers = {"Authorization": f"Bearer {expired_token}"}
        res = client.get("/admin", headers=headers)
        self.assertEqual(res.status_code, 401)

    def test_11_user_registration(self):
        """Punto 10: Registro de usuario y encriptación de contraseña"""
        import uuid
        unique_email = f"nuevo_usuario_{uuid.uuid4().hex[:6]}@example.com"
        reg_res = client.post(
            "/auth/register",
            json={
                "email": unique_email,
                "full_name": "Nuevo Usuario",
                "password": "Password123!",
                "role": "user"
            }
        )
        self.assertEqual(reg_res.status_code, 201)
        data = reg_res.json()
        self.assertEqual(data["email"], unique_email)
        self.assertNotIn("hashed_password", data)

        # Iniciar sesión con el nuevo usuario
        login_res = client.post(
            "/auth/login-json",
            json={"email": unique_email, "password": "Password123!"}
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertIn("access_token", login_res.json())


if __name__ == "__main__":
    unittest.main()
