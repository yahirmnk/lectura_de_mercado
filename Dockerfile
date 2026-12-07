# Imagen de ProyectaIA: la misma imagen corre la API (FastAPI) y la interfaz (Streamlit).
# docker-compose.yml decide qué comando ejecuta cada servicio.

# 1) Base: Python oficial en su versión "slim" (ligera, Debian sin extras).
FROM python:3.13-slim

# 2) Ajustes de Python y de uv:
#    - no escribir archivos .pyc sueltos y mostrar los logs al instante (sin búfer);
#    - uv compila el código al instalar (arranque más rápido) y copia en lugar de enlazar.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# 3) Librerías del sistema operativo:
#    - libgomp1: la necesita LightGBM para entrenar/predecir en paralelo (OpenMP);
#    - curl: lo usa el healthcheck de la API en docker-compose.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

# 4) uv: gestor de dependencias de Python (mucho más rápido que pip).
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# 5) Dependencias primero (solo pyproject.toml y uv.lock). Docker guarda esta capa en caché:
#    si solo cambias código, no se vuelven a instalar las librerías y el build es rápido.
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --no-install-project

# 6) El código del proyecto. .dockerignore deja fuera .env (secretos), .venv, datos y modelos:
#    los datos y modelos se montan como volúmenes o se descargan de S3 al arrancar.
COPY . .

# 7) Usar el entorno virtual creado por uv sin tener que activarlo.
ENV PATH="/app/.venv/bin:$PATH"

# 8) Comando por defecto (API). En docker-compose.yml el servicio "api" usa
#    scripts/entrypoint_api.sh y el servicio "app" usa streamlit.
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
