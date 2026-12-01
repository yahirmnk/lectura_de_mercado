#!/bin/sh
# Arranque de la API en Docker (local y EC2).
# 1) Si faltan datos procesados o modelos, los descarga de S3 (en EC2 con LabInstanceProfile).
# 2) Aplica las migraciones de la base de datos.
# 3) Inicia uvicorn.
set -e

if [ -n "$S3_BUCKET" ]; then
  python -m scripts.s3_sync bajar --si-falta || echo "AVISO: no se pudo descargar de S3; la API arranca con lo que haya en models/ y data/"
fi

# La BD puede tardar unos segundos aunque el healthcheck ya pase.
intentos=0
until alembic upgrade head; do
  intentos=$((intentos + 1))
  if [ "$intentos" -ge 10 ]; then
    echo "ERROR: alembic upgrade head falló 10 veces" >&2
    exit 1
  fi
  echo "Esperando a la base de datos ($intentos/10)..."
  sleep 3
done

exec uvicorn api.main:app --host 0.0.0.0 --port 8000
