"""
ai_service/test_ai_lab12.py
Pruebas unitarias automatizadas para validar LAB 12 (AsyncOpenAI + FastAPI endpoints)
sin consumir cuota real de OpenAI.
"""

import os
import sys
import json
import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

import ai_service.openai_client as openai_client_mod  # noqa: E402
from ai_service.main import app  # noqa: E402

client = TestClient(app)


def _mock_openai_response(content_text: str):
    """Construye un objeto de respuesta simulado compatible con openai ChatCompletion."""
    message = MagicMock()
    message.content = content_text
    choice = MagicMock()
    choice.message = message
    resp = MagicMock()
    resp.choices = [choice]
    return resp


class TestAILab12(unittest.TestCase):

    def test_01_recommend_space_async(self):
        """Verifica recommend_space() con AsyncOpenAI y validación de ID"""
        fake_json = json.dumps({
            "recommended_space_id": "ESP001",
            "confidence": 0.95,
            "reasoning": "Tiene capacidad para 6 personas, wifi y entra en el presupuesto.",
            "alternatives": ["ESP003"],
            "tips": ["Confirma disponibilidad antes de reservar."]
        })
        mock_ai = MagicMock()
        mock_ai.chat.completions.create = AsyncMock(return_value=_mock_openai_response(fake_json))

        preferences = {"need": "Sala de reuniones", "hours": 3, "budget": 150000, "people": 5}
        spaces = [
            {"id": "ESP001", "name": "Sala Ejecutiva", "capacity": 6, "price_per_hour": 40000, "wifi": True},
            {"id": "ESP002", "name": "Oficina Privada", "capacity": 2, "price_per_hour": 25000, "wifi": True},
        ]

        with patch.object(openai_client_mod, "_resolve_client", return_value=mock_ai):
            result = asyncio.run(openai_client_mod.recommend_space(preferences, spaces))

        self.assertEqual(result["recommended_space_id"], "ESP001")
        self.assertTrue(result["is_valid_space_id"])
        self.assertEqual(result["confidence"], 0.95)
        mock_ai.chat.completions.create.assert_awaited_once()

    def test_02_generate_space_description_async(self):
        """Verifica generate_space_description() con AsyncOpenAI y limpieza de espacios"""
        mock_ai = MagicMock()
        mock_ai.chat.completions.create = AsyncMock(
            return_value=_mock_openai_response("  Sala Ejecutiva ideal para equipos de 6 personas.  ")
        )
        space = {"name": "Sala Ejecutiva", "capacity": 6, "price_per_hour": 40000}

        with patch.object(openai_client_mod, "_resolve_client", return_value=mock_ai):
            desc = asyncio.run(openai_client_mod.generate_space_description(space))

        self.assertEqual(desc, "Sala Ejecutiva ideal para equipos de 6 personas.")
        mock_ai.chat.completions.create.assert_awaited_once()

    def test_03_analyze_booking_pattern_async(self):
        """Verifica analyze_booking_pattern() con AsyncOpenAI y estructura JSON"""
        fake_json = json.dumps({
            "peak_hours": ["10:00"],
            "underutilized_spaces": ["ESP002"],
            "recommendations": ["Promocionar ESP002 en horas valle."],
            "predicted_demand_next_week": "alta"
        })
        mock_ai = MagicMock()
        mock_ai.chat.completions.create = AsyncMock(return_value=_mock_openai_response(fake_json))

        usage = [
            {"space_id": "ESP001", "hour": 10, "bookings": 12},
            {"space_id": "ESP002", "hour": 14, "bookings": 2},
        ]

        with patch.object(openai_client_mod, "_resolve_client", return_value=mock_ai):
            analysis = asyncio.run(openai_client_mod.analyze_booking_pattern(usage))

        self.assertEqual(analysis["peak_hours"], ["10:00"])
        self.assertEqual(analysis["underutilized_spaces"], ["ESP002"])
        self.assertEqual(analysis["predicted_demand_next_week"], "alta")
        mock_ai.chat.completions.create.assert_awaited_once()

    def test_04_fastapi_endpoints_with_mock(self):
        """Verifica los endpoints HTTP de ai_service/main.py"""
        health = client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["service"], "ai-service")

        mock_ai = MagicMock()
        mock_ai.chat.completions.create = AsyncMock(
            side_effect=[
                _mock_openai_response(json.dumps({
                    "recommended_space_id": "ESP001",
                    "confidence": 0.9,
                    "reasoning": "Adecuada",
                    "alternatives": [],
                    "tips": []
                })),
                _mock_openai_response("Descripción comercial de prueba."),
                _mock_openai_response(json.dumps({
                    "peak_hours": ["10:00"],
                    "underutilized_spaces": ["ESP002"],
                    "recommendations": ["Descuento tarde"],
                    "predicted_demand_next_week": "media"
                })),
            ]
        )

        with patch.object(openai_client_mod, "_resolve_client", return_value=mock_ai):
            r1 = client.post("/ai/recommend", json={
                "user_preferences": {"need": "Reunión", "hours": 3, "budget": 150000, "people": 5},
                "available_spaces": [
                    {"id": "ESP001", "name": "Sala Ejecutiva", "capacity": 6, "price_per_hour": 40000, "wifi": True}
                ]
            })
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r1.json()["recommended_space_id"], "ESP001")

            r2 = client.post("/ai/generate-description", json={
                "name": "Sala Ejecutiva", "capacity": 6, "price_per_hour": 40000
            })
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.json()["description"], "Descripción comercial de prueba.")

            r3 = client.post("/ai/analyze-patterns", json={
                "usage_data": [{"space_id": "ESP001", "hour": 10, "bookings": 12}]
            })
            self.assertEqual(r3.status_code, 200)
            self.assertEqual(r3.json()["predicted_demand_next_week"], "media")


if __name__ == "__main__":
    unittest.main()
