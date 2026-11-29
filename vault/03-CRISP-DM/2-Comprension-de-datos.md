---
tags: [crisp-dm]
fase: 2
actualizado: 2026-11-28
---
# 2 · Comprensión de los datos

Fuentes: [[Fuentes]]. Pipeline: `python -m etl.pipeline` (corrida del 2026-11-28). Resumen en `data/processed/etl_resumen.csv`.

## Exploración
### Rango de fechas, frecuencia y nulos por serie
| Fuente | Serie | Frecuencia | Registros | Desde | Hasta | Nulos (crudos) |
|---|---|---|---|---|---|---|
| yfinance | ^GSPC (S&P 500) | diaria | 24 845 | 1927-12-30 | 2026-11-27 | 0 |
| yfinance | ^IXIC (Nasdaq) | diaria | 14 071 | 1971-02-05 | 2026-11-27 | 0 |
| yfinance | SPY | diaria | 8 516 | 1993-01-29 | 2026-11-27 | 0 |
| yfinance | QQQ | diaria | 6 974 | 1999-03-10 | 2026-11-27 | 0 |
| yfinance | VOO | diaria | 4 080 | 2010-09-09 | 2026-11-27 | 0 |
| yfinance | ^VIX | diaria | 9 298 | 1990-01-02 | 2026-11-27 | 0 |
| Banxico | SF43936 CETES 28 | semanal (subasta) | 2 178 | 1985-02-28 | 2026-11-26 | 9 ("N/E") |
| Banxico | SF61745 Tasa objetivo | diaria | 6 784 | 2008-01-21 | 2026-11-21 | 0 |
| Banxico | SF43718 Tipo de cambio FIX | diaria | 8 808 | 1991-11-12 | 2026-11-27 | 0 |
| Banxico | SP1 INPC | mensual | 502 | 1985-01-01 | 2026-10-01 | 0 |
| FRED | FEDFUNDS | mensual | 502 | 1985-01-01 | 2026-10-01 | 0 |
| FRED | DGS10 (Treasury 10Y) | diaria | 10 479 | 1985-01-02 | 2026-11-25 | 453 (días festivos) |

No hubo fechas duplicadas en ninguna serie.

### Estadísticos de rendimientos log diarios (historia completa de cada serie)
| Instrumento | Media anualizada | Volatilidad anualizada | Asimetría | Curtosis (exceso) |
|---|---|---|---|---|
| ^GSPC | 6.11 % | 18.94 % | -0.47 | 18.71 |
| ^IXIC | 9.83 % | 20.20 % | -0.33 | 9.50 |
| SPY | 10.09 % | 18.56 % | -0.25 | 11.35 |
| QQQ | 9.82 % | 26.93 % | 0.00 | 6.53 |
| VOO | 13.44 % | 17.07 % | -0.62 | 14.03 |

^GSPC no incluye dividendos (es un índice de precio); SPY, QQQ y VOO están ajustados (`auto_adjust=True`). Por eso la media de ^GSPC sale menor.

### Outliers detectados
Se marcan cuando el rendimiento diario queda a más de 5 MAD de la mediana de los 252 días previos. Años con más marcas: 2020 (90, COVID), 2018 (66, Volmageddon), 2011 (23), 2008 (22), 2007 (19), 1987 (15, Lunes Negro).

En 2008 hay relativamente pocas marcas porque el umbral se adapta: la volatilidad de la ventana previa ya era alta. Esto refleja la intención de la regla, que marca choques *relativos* al régimen.

## Hallazgos
- Las colas son pesadas: la curtosis va de 6 a 19 y la asimetría suele ser negativa. Esto justifica proyectar **cuantiles** (P10/P50/P90) en vez de suponer normalidad ([[ADR-001 Proyeccion probabilistica con LightGBM cuantilico]]).
- La historia común con todas las variables empieza el **2008-01-22**, porque la tasa objetivo de Banxico arranca en 2008. Sin `tasa_objetivo` ni `spread_cetes_objetivo` se tiene historia desde aproximadamente 1993 (el límite lo ponen el FIX y el VIX). Hay que decidirlo en [[4-Modelado]].
- Las series macro tienen rezago de publicación: el INPC sale alrededor del día 10 del mes siguiente, FEDFUNDS se publica después del cierre de mes y DGS10 con un día hábil de rezago. Se tratan en [[3-Preparacion-de-datos]].
