---
tags: [experimento]
fecha: 2026-11-28
modelo: K-Means
vigente: true
---
# EXP-004 · K-Means de perfiles de riesgo

## Configuración
- Observaciones: ventanas móviles de 3 años (756 días hábiles) por instrumento, con avance mensual desde 2000, para un total de 1 606. Instrumentos: ^GSPC, ^IXIC, SPY, QQQ, VOO y CETES 28 (como índice que capitaliza la tasa).
- Variables (escaladas con StandardScaler): CAGR, volatilidad anual, drawdown máximo y Sharpe (tasa libre de riesgo: CETES).
- Con ventanas de 1 año, el Codo, la Silueta y Davies-Bouldin no coincidían; con ventanas de 3 años sí.

## Métricas
| k | Inercia | Silueta | Davies-Bouldin |
|---|---|---|---|
| 2 | 3441.4 | 0.513 | 0.720 |
| **3** | 1940.5 | 0.510 | **0.621** |
| 4 | 1339.4 | 0.483 | 0.764 |
| 5 | 1086.6 | 0.441 | 0.824 |
| 6 | 855.9 | 0.452 | 0.768 |

**Se eligió k = 3:** el codo de la inercia cae en 3, tiene el mejor Davies-Bouldin y su Silueta prácticamente empata con k = 2.

Centroides:
- **Conservador:** 6.7 % de rendimiento, 2 % de volatilidad, drawdown de −2 %.
- **Moderado:** 15.1 %, 18 %, −21 %.
- **Agresivo:** −5.2 %, 28 %, −51 %.

| Instrumento | Perfil (moda) | % de ventanas en "agresivo" |
|---|---|---|
| CETES 28 | conservador | 0 % |
| ^GSPC / SPY | moderado | 23 % / 22 % |
| VOO | moderado | 1 % (sin la crisis de 2008) |
| ^IXIC / QQQ | moderado | 29 % / 23 % |

## Conclusión
- El K-Means separa **regímenes de mercado** más que instrumentos de renta variable entre sí. Todos los índices quedan como "moderados"; lo que los distingue es el porcentaje de tiempo en el régimen agresivo (más en el Nasdaq que en el S&P).
- Limitaciones: las ventanas traslapadas inflan la Silueta; el Sharpe usa una tasa mexicana para activos en USD; VOO no incluye 2008.

## Artefacto
`models/v1/kmeans.joblib`, `kmeans_metricas.csv`, `perfiles_riesgo.csv`.
