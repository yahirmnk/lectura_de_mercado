---
name: nuevo-endpoint
description: Crea un endpoint de FastAPI siguiendo el patrón del proyecto (schema Pydantic + router + servicio + prueba + documentación OpenAPI). Usar cuando se pida agregar una ruta o endpoint a la API.
---

# Nuevo endpoint

Para un endpoint `<recurso>`:

1. **Schema** en `api/schemas/<recurso>.py`: modelos `<Recurso>In` y `<Recurso>Out` con `Field(..., description=..., examples=[...])` y validaciones.
2. **Servicio** en `api/services/<recurso>.py`: la lógica, sin dependencias de FastAPI, para poder probarla aislada.
3. **Router** en `api/routers/<recurso>.py`:
   - `router = APIRouter(prefix="/<recurso>", tags=["<Recurso>"])`
   - Cada ruta con `summary`, `description`, `response_model` y `status_code`.
   - Sesión de BD inyectada con `Depends(get_db)`.
4. Registrar el router en `api/main.py`.
5. **Prueba** en `tests/api/test_<recurso>.py` con `TestClient`: caso válido, caso inválido (422) y caso no encontrado (404) si aplica.
6. Correr `uv run pytest tests/api -q` y `uv run ruff check api`.
7. Verificar que aparezca bien documentado en `http://localhost:8000/docs`.
