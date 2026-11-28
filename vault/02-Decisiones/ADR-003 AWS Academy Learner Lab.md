---
tags: [adr]
estado: aceptada
fecha: 2026-11-28
---
# ADR-003 · Despliegue en AWS Academy Learner Lab

## Contexto
La cuenta disponible es AWS Academy Learner Lab: sesiones de ~4 h, credenciales temporales, solo `us-east-1`, sin creación de usuarios IAM, y la instancia se detiene al terminar la sesión.

## Decisión
- EC2 Ubuntu 24.04 con perfil de instancia `LabInstanceProfile` (acceso a S3 sin llaves).
- Elastic IP para tener una URL fija en la demo.
- Docker Compose (db + api + app) con `restart: always`.
- PostgreSQL en contenedor dentro de la misma EC2 (RDS no es necesario y consume presupuesto).

## Consecuencias
- Hay que iniciar el Lab ~30 min antes de exponer.
- En local, las credenciales de `~/.aws/credentials` se renuevan cada sesión.
- Video de respaldo obligatorio por si falla el Lab.
