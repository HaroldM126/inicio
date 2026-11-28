"""
ai_service
Módulo de servicios de Inteligencia Artificial para la plataforma Coworking (LAB 12).
"""

from .openai_client import (
    recommend_space,
    generate_space_description,
    analyze_booking_pattern,
)

__all__ = [
    "recommend_space",
    "generate_space_description",
    "analyze_booking_pattern",
]
