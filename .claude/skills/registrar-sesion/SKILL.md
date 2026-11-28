---
name: registrar-sesion
description: Registra en la bóveda de Obsidian (vault/01-Bitacora) lo que se hizo en la sesión, decisiones y pendientes. Usar al terminar una tarea relevante o cuando el usuario diga "guarda la sesión", "registra lo que hicimos" o similar.
---

# Registrar sesión en Obsidian

1. Revisa lo hecho en la sesión: `git status`, `git diff --stat` y `git log --oneline -10`.
2. Abre (o crea) `vault/01-Bitacora/AAAA-MM-DD.md` con la fecha de hoy. Si ya existe, agrega una sección nueva con la hora; no borres lo anterior.
3. Usa esta estructura:

```markdown
---
fecha: AAAA-MM-DD
tags: [bitacora]
bloque: <ETL | Modelo | API | Interfaz | Despliegue | Documento>
---
# Sesión AAAA-MM-DD HH:MM

## Hecho
- ...

## Decisiones
- ... (si es una decisión técnica importante, crea también un ADR en [[02-Decisiones]])

## Problemas encontrados
- ...

## Pendientes / siguiente paso
- [ ] ...

## Archivos tocados
- `ruta/archivo.py`
```

4. Actualiza las casillas de `vault/00-Contexto/Plan.md` que se hayan completado.
5. Responde al usuario con un resumen de 2-3 líneas y el siguiente paso.
