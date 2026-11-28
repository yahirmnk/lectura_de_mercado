---
tags: [datos]
---
# Fuentes de datos

## Mercado (yfinance / Yahoo Finance)
| Ticker | Instrumento |
|---|---|
| ^GSPC | S&P 500 |
| ^IXIC | Nasdaq Composite |
| SPY | ETF S&P 500 |
| VOO | ETF S&P 500 (bajo costo) |
| QQQ | ETF Nasdaq-100 |
| ^VIX | Índice de volatilidad (variable explicativa) |

Usar precios ajustados (`auto_adjust=True`) para incluir dividendos.

## México (API SIE de Banxico)
Token gratuito: https://www.banxico.org.mx/SieAPIRest/service/v1/token
Endpoint: `https://www.banxico.org.mx/SieAPIRest/service/v1/series/{ids}/datos/{inicio}/{fin}` con header `Bmx-Token`.

| Serie (verificar ID en el catálogo SIE) | Descripción |
|---|---|
| SF43936 | CETES 28 días, tasa de rendimiento |
| SF61745 | Tasa objetivo Banxico |
| SF43718 | Tipo de cambio FIX |
| SP1 | INPC (inflación) |

## EE. UU. (FRED)
API key gratuita en https://fred.stlouisfed.org/
| Serie | Descripción |
|---|---|
| FEDFUNDS | Tasa de fondos federales |
| DGS10 | Bono del Tesoro 10 años |

## Instrumentos bancarios
Tasas de pagarés / cuentas de inversión: capturar manualmente en `data/instrumentos_bancarios.csv` con fecha y fuente (sitio del banco o CONDUSEF).

## Contexto Puebla (solo para el documento)
- ENIF (INEGI / CNBV) — microdatos por entidad.
- CNBV — reportes de inclusión financiera por estado.
- CONDUSEF — quejas y alertas de fraude.
