---
tags: [crisp-dm]
fase: 3
---
# 3 · Preparación de los datos

## Limpieza
- Nulos:
- Outliers (tratamiento y justificación):
- Alineación de calendarios EE. UU. / México:

## Ingeniería de atributos
| Variable | Descripción | Ventana |
|---|---|---|
| ret_1m, ret_3m, ret_6m, ret_12m | Rendimiento pasado | 21/63/126/252 días |
| vol_3m | Volatilidad anualizada | 63 días |
| drawdown | Caída desde máximo | 252 días |
| vix | Nivel del VIX | — |
| tasa_real_mx | CETES 28 - inflación anual | mensual |
| fed_funds, us10y | Tasas EE. UU. | mensual |
| **target_ret_12m** | Rendimiento 12 meses hacia adelante | 252 días |

## Partición
- Train / test temporal: _(ej. train hasta 2019, test 2020 en adelante)_
- Validación: TimeSeriesSplit con gap de 12 meses.

## Data Warehouse (S3)
`raw/<fuente>/` → `processed/features_<fecha>.parquet` → `models/<version>/`
