---
tags: [crisp-dm]
fase: 3
actualizado: 2026-11-28
---
# 3 · Preparación de los datos

Código: `etl/extract.py` → `etl/clean.py` → `etl/features.py` → `etl/load.py`, orquestado por `etl/pipeline.py`. Parámetros en `core/config.py`.

## Limpieza
- **Fechas:** sin zona horaria y normalizadas; Banxico se lee como `dd/mm/yyyy`. Si una fecha se repite, se queda la última observación (no hubo duplicados).
- **Nulos:**
  - Banxico: "N/E", vacíos y valores fuera de un rango plausible pasan a NaN y se descartan, sin interpolar (9 en CETES 28).
  - FRED DGS10: 453 festivos sin dato, que se descartan.
  - Mercado: se descartan filas sin `close` o con `close` ≤ 0. Si falta `open`, `high` o `low`, se rellena con el `close` del mismo día.
  - Los NaN que quedan en las variables son a propósito: periodos de calentamiento de las ventanas y fechas anteriores al inicio de cada serie macro. No se imputan.
- **Outliers (tratamiento y justificación):** se **marcan** y no se borran.
  - `outlier_ret_1d` marca los días a más de 5 MAD de la mediana de los 252 días previos. La ventana se desplaza un día, así que no usa el dato del día.
  - `log_ret_1d_winsor` es una versión recortada a esos límites. Se conserva `log_ret_1d` original porque las crisis (1987, 2008, 2020) son información real del riesgo.
  - A las series macro no se les aplica winsorización.
- **Alineación de calendarios EE. UU. / México:**
  - La base es el calendario bursátil de cada instrumento.
  - Cada dato macro se coloca en su **fecha de disponibilidad** y se une con `merge_asof` hacia atrás, es decir, forward-fill solo hacia adelante.
  - Rezagos usados: INPC, fin de mes + 15 días; FEDFUNDS, fin de mes + 7 días; DGS10, + 1 día hábil; CETES, tasa objetivo, FIX y VIX, el mismo día.
  - Los festivos de México quedan cubiertos con el último valor publicado.

## Ingeniería de atributos
Todas las variables X usan solo información disponible en *t*. Una prueba lo verifica: alterar datos futuros no cambia ninguna X.

| Variable | Descripción | Ventana |
|---|---|---|
| log_ret_1d, log_ret_1d_winsor, outlier_ret_1d | Rendimiento log diario, versión recortada y marca de atípico | 1 día / 252 días |
| ret_1m, ret_3m, ret_6m, ret_12m | Rendimiento log pasado | 21/63/126/252 días |
| vol_1m, vol_3m, vol_12m | Volatilidad anualizada | 21/63/252 días |
| drawdown_12m, drawdown_max | Caída desde el máximo (12 m e histórico) | 252 días / expansiva |
| dist_sma50, dist_sma200 | Distancia a las medias móviles | 50/200 días |
| momentum_12_1 | Rendimiento de 12 meses excluyendo el último mes | 252−21 días |
| vix, vix_cambio_1m, vix_z_12m | Nivel, cambio y z-score del VIX | diaria / 21 / 252 días |
| inpc, inflacion_anual, inflacion_mensual | Inflación México (con rezago de publicación) | mensual |
| cetes28, tasa_objetivo | Tasas México | semanal / diaria |
| fed_funds, us10y | Tasas EE. UU. | mensual / diaria |
| tipo_cambio_fix, fix_ret_1m, fix_ret_12m | Peso/dólar y su variación | diaria |
| tasa_real_mx | CETES 28 − inflación anual | — |
| spread_cetes_objetivo, spread_mx_us | CETES − objetivo; CETES − Fed Funds | — |
| pendiente_us | US10Y − Fed Funds (aproximación de la curva) | — |
| **target_ret_1m/3m/6m/12m** | ln(close[t+h]/close[t]), **mira al futuro, no usar como X** | 21/63/126/252 días |

`columnas_explicativas(df)` regresa solo las X, sin `ticker` ni `target_*`.

Filas con todas las variables completas: 4 744 por índice o ETF desde 2008-01-22; VOO tiene 3 828, desde 2011-09-08.

## Partición
- Train / test temporal: _(se define en [[4-Modelado]]; propuesta: train hasta 2019, test de 2020 en adelante)_
- Validación: TimeSeriesSplit / walk-forward con gap ≥ horizonte del target (252 días para 12 m), para que los targets no se traslapen.

## Data Warehouse
- **Local (actual):** `data/raw/<fuente>/<serie>.parquet` → `data/processed/series/`, `macro_disponible.parquet`, `features/<ticker>.parquet` y `features_all.parquet`.
- **S3 (listo, desactivado con `s3_upload_enabled=False`):** `raw/<fuente>/<fecha>/` → `processed/<fecha>/` → `models/<version>/`.
