"""
test_resilience_lab11.py
Suite de pruebas automatizadas para validar LAB 11: Rate Limiting + Circuit Breaker + Retry with Backoff
"""

import sys
import os
import time
import asyncio
import unittest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from main import app
from middleware import (
    RateLimiter, 
    rate_limiter, 
    CircuitBreaker, 
    catalog_circuit, 
    call_catalog_with_breaker, 
    retry_with_backoff
)

client = TestClient(app)


class TestResilienceLab11(unittest.TestCase):

    def setUp(self):
        # Reiniciar estados antes de cada prueba
        rate_limiter.reset()
        catalog_circuit.reset()

    # ========================================================================
    # 1. Pruebas de Rate Limiter
    # ========================================================================
    def test_01_rate_limiter_allows_under_limit(self):
        """Verifica que RateLimiter permita solicitudes por debajo del umbral"""
        limiter = RateLimiter(max_requests=5, window_seconds=10)
        client_ip = "192.168.1.100"
        for _ in range(5):
            self.assertTrue(limiter.is_allowed(client_ip))

    def test_02_rate_limiter_blocks_over_limit(self):
        """Verifica que la solicitud número (max_requests + 1) sea bloqueada"""
        limiter = RateLimiter(max_requests=3, window_seconds=10)
        client_ip = "192.168.1.200"
        self.assertTrue(limiter.is_allowed(client_ip))
        self.assertTrue(limiter.is_allowed(client_ip))
        self.assertTrue(limiter.is_allowed(client_ip))
        # 4ta solicitud debe ser rechazada
        self.assertFalse(limiter.is_allowed(client_ip))

    def test_03_rate_limiter_distinct_ips(self):
        """Verifica que cada IP mantenga un contador independiente"""
        limiter = RateLimiter(max_requests=2, window_seconds=10)
        self.assertTrue(limiter.is_allowed("10.0.0.1"))
        self.assertTrue(limiter.is_allowed("10.0.0.1"))
        self.assertFalse(limiter.is_allowed("10.0.0.1"))

        # Otra IP diferente debe seguir teniendo acceso
        self.assertTrue(limiter.is_allowed("10.0.0.2"))
        self.assertTrue(limiter.is_allowed("10.0.0.2"))

    def test_04_rate_limit_middleware_http_429(self):
        """Verifica que el middleware devuelva HTTP 429 y cabecera Retry-After: 60"""
        # Configurar un límite bajo en el rate limiter global para la prueba
        old_max = rate_limiter.max_requests
        rate_limiter.max_requests = 3
        try:
            for _ in range(3):
                res = client.get("/health", headers={"x-forwarded-for": "172.16.0.50"})
                self.assertEqual(res.status_code, 200)

            # La 4ta llamada debe responder HTTP 429
            blocked_res = client.get("/health", headers={"x-forwarded-for": "172.16.0.50"})
            self.assertEqual(blocked_res.status_code, 429)
            self.assertEqual(blocked_res.headers.get("retry-after"), "60")
            self.assertIn("Too many requests", blocked_res.json().get("error"))
        finally:
            rate_limiter.max_requests = old_max

    # ========================================================================
    # 2. Pruebas de Circuit Breaker
    # ========================================================================
    def test_05_circuit_breaker_initial_state_closed(self):
        """El Circuit Breaker debe iniciar en estado CLOSED y permitir llamadas"""
        cb = CircuitBreaker(failure_threshold=5, recovery_timeout=60)
        self.assertEqual(cb.state, CircuitBreaker.STATE_CLOSED)
        self.assertTrue(cb.can_execute())

    def test_06_circuit_breaker_trips_to_open_after_5_failures(self):
        """Tras 5 fallos consecutivos, el circuito debe pasar a OPEN y bloquear"""
        cb = CircuitBreaker(failure_threshold=5, recovery_timeout=60)
        for i in range(4):
            cb.record_failure()
            self.assertEqual(cb.state, CircuitBreaker.STATE_CLOSED)
            self.assertTrue(cb.can_execute())

        # 5to fallo dispara apertura a OPEN
        cb.record_failure()
        self.assertEqual(cb.state, CircuitBreaker.STATE_OPEN)
        self.assertFalse(cb.can_execute())

    def test_07_circuit_breaker_half_open_transition(self):
        """Tras cumplirse el timeout de recuperación, pasa a HALF_OPEN para probar"""
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=0.1)  # 100ms para prueba
        cb.record_failure()
        cb.record_failure()
        self.assertEqual(cb.state, CircuitBreaker.STATE_OPEN)
        self.assertFalse(cb.can_execute())

        # Esperar que expire el timeout
        time.sleep(0.15)
        # can_execute debe cambiar estado a HALF_OPEN y permitir prueba
        self.assertTrue(cb.can_execute())
        self.assertEqual(cb.state, CircuitBreaker.STATE_HALF_OPEN)

        # Si la prueba tiene éxito, se cierra
        cb.record_success()
        self.assertEqual(cb.state, CircuitBreaker.STATE_CLOSED)
        self.assertEqual(cb.failure_count, 0)

    def test_08_call_catalog_with_breaker_when_open(self):
        """Verifica que call_catalog_with_breaker devuelva HTTP 503 inmediato si está OPEN"""
        catalog_circuit.trip()
        self.assertEqual(catalog_circuit.state, CircuitBreaker.STATE_OPEN)

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            from fastapi import HTTPException
            with self.assertRaises(HTTPException) as ctx:
                loop.run_until_complete(call_catalog_with_breaker("http://fake-catalog.com/spaces/1"))
            self.assertEqual(ctx.exception.status_code, 503)
            self.assertIn("Circuit Breaker", ctx.exception.detail)
        finally:
            loop.close()
            catalog_circuit.reset()

    # ========================================================================
    # 3. Pruebas de Retry with Exponential Backoff
    # ========================================================================
    def test_09_retry_with_backoff_success_on_first_try(self):
        """Una función que funciona a la primera retorna inmediatamente sin reintentos"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            attempts = 0
            async def successful_func():
                nonlocal attempts
                attempts += 1
                return "OK"

            result = loop.run_until_complete(retry_with_backoff(successful_func, max_retries=3, base_delay=0.01))
            self.assertEqual(result, "OK")
            self.assertEqual(attempts, 1)
        finally:
            loop.close()

    def test_10_retry_with_backoff_recovers_on_retry(self):
        """Una función que falla dos veces y triunfa en la tercera retorna éxito"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            attempts = 0
            async def flaky_func():
                nonlocal attempts
                attempts += 1
                if attempts < 3:
                    raise ConnectionError(f"Error temporal intento {attempts}")
                return "RECUPERADO"

            result = loop.run_until_complete(retry_with_backoff(flaky_func, max_retries=3, base_delay=0.01))
            self.assertEqual(result, "RECUPERADO")
            self.assertEqual(attempts, 3)
        finally:
            loop.close()

    def test_11_retry_with_backoff_raises_after_max_retries(self):
        """Una función que falla en los 3 intentos debe propagar el último error"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            attempts = 0
            async def failing_func():
                nonlocal attempts
                attempts += 1
                raise ValueError("Fallo permanente de conexión")

            with self.assertRaises(ValueError) as ctx:
                loop.run_until_complete(retry_with_backoff(failing_func, max_retries=3, base_delay=0.01))
            self.assertEqual(attempts, 3)
            self.assertIn("Fallo permanente", str(ctx.exception))
        finally:
            loop.close()

    # ========================================================================
    # 4. Pruebas de Endpoints de Monitoreo / Resiliencia en Swagger
    # ========================================================================
    def test_12_resilience_status_and_control_endpoints(self):
        """Prueba los endpoints /resilience/status, /resilience/circuit-breaker/trip y reset"""
        # 1. Consultar estado
        status_res = client.get("/resilience/status")
        self.assertEqual(status_res.status_code, 200)
        data = status_res.json()
        self.assertEqual(data["circuit_breaker"]["state"], "CLOSED")
        self.assertEqual(data["rate_limiter"]["max_requests"], 100)

        # 2. Forzar apertura de Circuit Breaker
        trip_res = client.post("/resilience/circuit-breaker/trip")
        self.assertEqual(trip_res.status_code, 200)
        self.assertEqual(trip_res.json()["state"], "OPEN")

        # 3. Verificar que status refleje OPEN
        status_open = client.get("/resilience/status").json()
        self.assertEqual(status_open["circuit_breaker"]["state"], "OPEN")

        # 4. Restablecer
        reset_res = client.post("/resilience/circuit-breaker/reset")
        self.assertEqual(reset_res.status_code, 200)
        self.assertEqual(reset_res.json()["state"], "CLOSED")


if __name__ == "__main__":
    unittest.main()
