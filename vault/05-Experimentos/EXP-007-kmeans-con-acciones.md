---
tags: [experimento]
fecha: 2026-11-29
modelo: K-Means
vigente: false
---
# EXP-007 · K-Means con acciones (`acciones-v1-prod`)

## Configuración
- Las mismas variables y ventanas que [[EXP-004-kmeans-perfiles]]: 3 años, paso de 21 días, desde 2000. Ahora incluye MSFT, NVDA y WALMEX.MX, con 2 719 observaciones.

## Métricas
| k | Inercia | Silueta | Davies-Bouldin |
|---|---|---|---|
| 2 | 6543.6 | 0.431 | 1.056 |
| 3 | 4126.4 | **0.488** | 0.791 |
| 4 | 3180.9 | 0.433 | 0.746 |
| 5 | 2436.2 | 0.445 | 0.735 |
| 6 | 1943.2 | 0.455 | **0.699** |

**Se eligió k = 6**, con la regla automática: el rango combinado de Silueta y DB, desempatado por el codo. ⚠️ k = 6 está **en el borde** del rango probado, y la Silueta máxima y el codo apuntan a k = 3.

## Perfiles
| Perfil | Instrumentos |
|---|---|
| Conservador | CETES28 |
| Moderado-conservador | ^GSPC, ^IXIC, SPY, QQQ, VOO, MSFT (57 % de sus ventanas; 41 % moderado) y WALMEX.MX (61 %; 39 % moderado) |
| Agresivo | NVDA (39 % agresivo, 24 % muy agresivo, 19 % moderado-agresivo) |

## Conclusión
- NVDA forma sus propios clústeres de alta volatilidad. Con k = 3, todos los índices y ETFs se quedarían en el mismo clúster que CETES ("conservador"), lo que sería engañoso. Por eso k = 6 es defendible.
- **Cambian las etiquetas de los instrumentos existentes:** pasan de "moderado" en v2 a "moderado-conservador". **Lo debe revisar el equipo** antes de la exposición. Como alternativa, se puede fijar k = 3 o ampliar el rango de k.
- Limitaciones: ventanas traslapadas, y el Sharpe en USD calculado con la tasa CETES en MXN.

## Actualización 29 nov · reemplazado por [[ADR-009 K-Means con acciones k=3 por interpretabilidad]]
Se fijó **k = 3** por interpretabilidad, con los centroides ajustados sin acciones. k = 6 queda documentado como el óptimo por métricas. Las etiquetas de la tabla de arriba ya no son las vigentes: ahora índices, ETFs y acciones son "moderado" y CETES "conservador".

## Artefacto
`models/acciones-v1-prod/kmeans.joblib`, `perfiles_riesgo.csv` y `kmeans_metricas.csv`. Los de v2 no se modificaron.
