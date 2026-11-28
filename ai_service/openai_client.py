"""
ai_service/openai_client.py
Cliente asíncrono de OpenAI para recomendaciones inteligentes, generación de descripciones
y análisis de patrones de reservas en la plataforma de coworking (LAB 12).
"""

import os
import json
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv
from openai import AsyncOpenAI

# Cargar variables de entorno desde .env (raíz del proyecto y directorio actual)
load_dotenv()
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))


def get_openai_client() -> AsyncOpenAI:
    """
    Inicializa y retorna el cliente asíncrono de OpenAI leyendo OPENAI_API_KEY.
    """
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key or api_key in ("tu_clave_api", "tu_clave_api_aqui"):
        raise ValueError(
            "OPENAI_API_KEY no está configurada. "
            "Agrega tu clave real en el archivo .env (OPENAI_API_KEY=sk-...)."
        )
    return AsyncOpenAI(api_key=api_key)


# Cliente por defecto (se inicializa con AsyncOpenAI para ejecución asíncrona correcta)
client: Optional[AsyncOpenAI] = None
_env_key = os.getenv("OPENAI_API_KEY", "").strip()
if _env_key and _env_key not in ("tu_clave_api", "tu_clave_api_aqui"):
    client = AsyncOpenAI(api_key=_env_key)


def _resolve_client() -> AsyncOpenAI:
    """Retorna el cliente activo o lo crea validando la variable de entorno."""
    global client
    if client is not None:
        return client
    client = get_openai_client()
    return client


async def recommend_space(
    user_preferences: Dict[str, Any],
    available_spaces: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Recomienda el espacio de coworking más adecuado según las preferencias del usuario
    y la lista de espacios disponibles.
    """
    ai_client = _resolve_client()

    prompt = f"""
Eres un asistente experto en recomendar espacios de coworking.

Preferencias del usuario:
- Necesidad: {user_preferences.get('need', 'trabajo general')}
- Duración: {user_preferences.get('hours', 2)} horas
- Presupuesto máximo: ${user_preferences.get('budget', 100)}
- Número de personas: {user_preferences.get('people', 1)}
- Preferencias adicionales: {user_preferences.get('notes', 'ninguna')}

Espacios disponibles:
{json.dumps(available_spaces, indent=2, ensure_ascii=False)}

Responde en formato JSON con esta estructura:
{{
  "recommended_space_id": "id del espacio recomendado",
  "confidence": 0.0-1.0,
  "reasoning": "explicación breve de por qué",
  "alternatives": ["id1", "id2"],
  "tips": ["consejo1", "consejo2"]
}}
"""

    response = await ai_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": "Eres un asistente de coworking. Responde SOLO en JSON válido."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.3,
        response_format={"type": "json_object"}
    )

    result = json.loads(response.choices[0].message.content)

    # Validar que el identificador recomendado pertenezca a los espacios disponibles
    valid_ids = {str(s.get("id")) for s in available_spaces if s.get("id") is not None}
    rec_id = str(result.get("recommended_space_id", ""))
    result["is_valid_space_id"] = rec_id in valid_ids

    return result


async def generate_space_description(space: Dict[str, Any]) -> str:
    """
    Genera automáticamente una descripción comercial y atractiva para un espacio de coworking.
    """
    ai_client = _resolve_client()

    prompt = f"""
Genera una descripción atractiva y profesional para este espacio de coworking:
- Nombre: {space.get('name')}
- Capacidad: {space.get('capacity')} personas
- Precio: ${space.get('price_per_hour')}/hora

La descripción debe ser:
- Máximo 100 palabras
- Destacar beneficios
- Tono profesional pero amigable
"""

    response = await ai_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
        max_tokens=150
    )

    return response.choices[0].message.content.strip()


async def analyze_booking_pattern(usage_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Analiza datos históricos de uso/reservas de espacios de coworking y genera insights
    en formato JSON estructurado.
    """
    ai_client = _resolve_client()

    # Incluir resumen estadístico completo si hay más de 20 registros para no perder representatividad
    sample_data = usage_data[:20]
    summary_note = ""
    if len(usage_data) > 20:
        total_bookings = sum(int(item.get("bookings", 0)) for item in usage_data)
        summary_note = (
            f"\nNota estadística sobre el total de {len(usage_data)} registros: "
            f"total de reservas acumuladas = {total_bookings}.\n"
        )

    prompt = f"""
Analiza estos datos de uso de espacios de coworking y proporciona insights:
{summary_note}
{json.dumps(sample_data, indent=2, ensure_ascii=False)}

Responde en JSON:
{{
  "peak_hours": [lista de horas pico],
  "underutilized_spaces": ["ids"],
  "recommendations": ["sugerencia1", "sugerencia2"],
  "predicted_demand_next_week": "alta/media/baja"
}}
"""

    response = await ai_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        response_format={"type": "json_object"}
    )

    return json.loads(response.choices[0].message.content)
