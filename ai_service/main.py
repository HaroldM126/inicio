"""
ai_service/main.py
Microservicio FastAPI para APIs de Inteligencia Artificial (LAB 12).
Expone endpoints con ejemplos preconfigurados en Swagger UI para:
- Recomendar espacios de coworking
- Generar descripciones comerciales
- Analizar patrones de reservas
"""

from typing import List, Dict, Any, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .openai_client import (
    recommend_space,
    generate_space_description,
    analyze_booking_pattern,
)

app = FastAPI(
    title="Coworking AI Service",
    description="Servicio de recomendaciones y análisis con OpenAI (LAB 12)",
    version="1.0.0",
)


class UserPreferencesInput(BaseModel):
    need: str = Field("Sala de reuniones", examples=["Sala de reuniones"])
    hours: int = Field(3, gt=0, examples=[3])
    budget: float = Field(150000, gt=0, examples=[150000])
    people: int = Field(5, gt=0, examples=[5])
    notes: Optional[str] = Field(
        "Buena conexión a internet y ambiente tranquilo",
        examples=["Buena conexión a internet y ambiente tranquilo"]
    )


class SpaceItemInput(BaseModel):
    id: str = Field(..., examples=["ESP001"])
    name: str = Field(..., examples=["Sala Ejecutiva"])
    capacity: int = Field(..., gt=0, examples=[6])
    price_per_hour: float = Field(..., gt=0, examples=[40000])
    wifi: Optional[bool] = Field(True, examples=[True])


class RecommendRequest(BaseModel):
    user_preferences: UserPreferencesInput
    available_spaces: List[SpaceItemInput] = Field(
        default=[
            SpaceItemInput(id="ESP001", name="Sala Ejecutiva", capacity=6, price_per_hour=40000, wifi=True),
            SpaceItemInput(id="ESP002", name="Oficina Privada", capacity=2, price_per_hour=25000, wifi=True),
            SpaceItemInput(id="ESP003", name="Sala de Conferencias", capacity=10, price_per_hour=60000, wifi=True),
        ]
    )


class SpaceDescriptionRequest(BaseModel):
    name: str = Field("Sala Ejecutiva", examples=["Sala Ejecutiva"])
    capacity: int = Field(6, gt=0, examples=[6])
    price_per_hour: float = Field(40000, gt=0, examples=[40000])


class UsageRecordInput(BaseModel):
    space_id: str = Field(..., examples=["ESP001"])
    date: Optional[str] = Field("2026-11-10", examples=["2026-11-10"])
    hour: int = Field(..., ge=0, le=23, examples=[10])
    bookings: int = Field(..., ge=0, examples=[8])


class AnalyzePatternRequest(BaseModel):
    usage_data: List[UsageRecordInput] = Field(
        default=[
            UsageRecordInput(space_id="ESP001", date="2026-11-10", hour=8, bookings=5),
            UsageRecordInput(space_id="ESP001", date="2026-11-10", hour=10, bookings=12),
            UsageRecordInput(space_id="ESP002", date="2026-11-10", hour=14, bookings=2),
        ]
    )


@app.get("/health", tags=["Salud"])
def health_check():
    return {"status": "ok", "service": "ai-service"}


@app.post("/ai/recommend", tags=["Inteligencia Artificial"], summary="Recomendar espacio de coworking")
async def ai_recommend_space(payload: RecommendRequest) -> Dict[str, Any]:
    """
    Analiza las preferencias del usuario y los espacios disponibles para recomendar
    la mejor opción utilizando OpenAI (`gpt-4o-mini`).
    """
    try:
        spaces_list = [space.model_dump() for space in payload.available_spaces]
        return await recommend_space(payload.user_preferences.model_dump(), spaces_list)
    except ValueError as ve:
        raise HTTPException(status_code=500, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error al consultar OpenAI: {str(e)}")


@app.post("/ai/generate-description", tags=["Inteligencia Artificial"], summary="Generar descripción comercial")
async def ai_generate_description(payload: SpaceDescriptionRequest) -> Dict[str, str]:
    """
    Genera automáticamente una descripción atractiva (máximo 100 palabras) para un espacio.
    """
    try:
        description = await generate_space_description(payload.model_dump())
        return {"description": description}
    except ValueError as ve:
        raise HTTPException(status_code=500, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error al consultar OpenAI: {str(e)}")


@app.post("/ai/analyze-patterns", tags=["Inteligencia Artificial"], summary="Analizar patrones de reservas")
async def ai_analyze_patterns(payload: AnalyzePatternRequest) -> Dict[str, Any]:
    """
    Analiza el historial de uso de los espacios y devuelve horas pico, espacios subutilizados,
    recomendaciones y estimación de demanda.
    """
    try:
        records = [item.model_dump() for item in payload.usage_data]
        return await analyze_booking_pattern(records)
    except ValueError as ve:
        raise HTTPException(status_code=500, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error al consultar OpenAI: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("ai_service.main:app", host="0.0.0.0", port=8004, reload=True)
