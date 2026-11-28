from fastapi import FastAPI, HTTPException 
from pydantic import BaseModel
from typing import List, Optional

app = FastAPI(title="Coworking Catalog Service", version="1.0.0")

class Space(BaseModel):
    id: int
    name: str
    capacity: int
    price_per_hour: float
    location: str
    is_available: bool = True

# Datos iniciales de espacios de coworking
spaces_db = [
    {
        "id": 1,
        "name": "Sala de Innovacion",
        "capacity": 8,
        "price_per_hour": 25.0,
        "location": "Piso 2 - Modulo A",
        "is_available": True
    },
    {
        "id": 2,
        "name": "Escritorio Flex",
        "capacity": 1,
        "price_per_hour": 8.0,
        "location": "Piso 1 - Open Space",
        "is_available": True
    },
    {
        "id": 3,
        "name": "Oficina Privada Ejecutiva",
        "capacity": 4,
        "price_per_hour": 35.0,
        "location": "Piso 3 - Suite 301",
        "is_available": True
    }
]

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "catalog-service"}

@app.get("/spaces")
def get_spaces():
    return spaces_db

@app.get("/spaces/{space_id}")
def get_space(space_id: int):
    for space in spaces_db:
        if space["id"] == space_id:
            return space
    raise HTTPException(status_code=404, detail="Space not found")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
