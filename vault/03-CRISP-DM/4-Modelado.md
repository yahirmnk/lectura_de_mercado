---
tags: [crisp-dm]
fase: 4
---
# 4 · Modelado

Decisión: [[ADR-001 Proyeccion probabilistica con LightGBM cuantilico]].

## Supervisado: LightGBM cuantílico
- Función de pérdida: pinball loss  L_τ(y, ŷ) = max(τ(y − ŷ), (τ − 1)(y − ŷ)), τ ∈ {0.1, 0.5, 0.9}
- Supuestos: rendimientos no normales (colas pesadas), no estacionariedad → por eso validación walk-forward y cuantiles en lugar de media ± σ.
- Hiperparámetros optimizados (Optuna):

## No supervisado: K-Means
- Variables: rendimiento anual, volatilidad, drawdown máximo, Sharpe (estandarizadas).
- k elegido y justificación (Codo / Silueta / Davies-Bouldin):

## Monte Carlo
- Número de simulaciones:
- Método (cuantiles del modelo / bootstrap condicionado):
