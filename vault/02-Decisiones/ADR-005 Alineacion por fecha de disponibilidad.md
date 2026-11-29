---
tags: [adr]
estado: aceptada
fecha: 2026-11-28
---
# ADR-005 · Alineación de series macro por fecha de disponibilidad

## Contexto
Las series macro (INPC, FEDFUNDS, DGS10) se publican después de su periodo de referencia. Si se unieran por fecha de referencia, el modelo "vería" datos que en la fecha *t* todavía no existían (*look-ahead bias*), y las métricas de validación saldrían infladas.

## Decisión
- Cada observación se coloca en su **fecha de disponibilidad**: INPC, fin de mes + 15 días; FEDFUNDS, fin de mes + 7 días; DGS10, + 1 día hábil; CETES, tasa objetivo, FIX y VIX, el mismo día. Los rezagos son parámetros en `core/config.py`.
- Las variables derivadas (inflación anual, cambios del FIX y del VIX) se calculan en el calendario propio de cada serie antes del desplazamiento.
- La unión al calendario bursátil se hace con `merge_asof` hacia atrás, sin interpolar.
- Los atípicos se marcan (5 MAD sobre los 252 días previos) y no se eliminan; se agrega una versión winsorizada como variable adicional.

## Consecuencias
- Las variables X son reproducibles "como se conocían en *t*". Hay una prueba en `tests/etl/` que lo garantiza.
- Rezagos conservadores: se pierden unos días de frescura del dato a cambio de no tener fuga.
- La historia común con todas las variables empieza en 2008, por la tasa objetivo. Ver [[2-Comprension-de-datos]].
