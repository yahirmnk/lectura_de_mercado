---
tags: [adr]
estado: aceptada
fecha: 2026-11-28
---
# ADR-001 · Proyección probabilística con LightGBM cuantílico

## Contexto
Los rendimientos anuales del mercado son muy difíciles de predecir con exactitud: una cifra puntual fallaría casi siempre y no sería honesta para el usuario.

## Decisión
- Modelo supervisado de **regresión cuantílica** con LightGBM (un modelo por cuantil: 0.1, 0.5, 0.9) que estima la distribución del rendimiento a 12 meses según las condiciones actuales (tasas, inflación, volatilidad, momentum).
- Monte Carlo para traducir esa distribución al monto y plazo del usuario.
- K-Means como complemento no supervisado para segmentar instrumentos por riesgo-rendimiento.
- Validación walk-forward (`TimeSeriesSplit` con gap) y Optuna.

## Consecuencias
- El R² será bajo (es normal en rendimientos financieros); la evaluación se centra en la comparación contra el baseline y en la cobertura de los intervalos.
- Se cumplen las métricas que pide la rúbrica (RMSE, R², Silueta, Codo, Davies-Bouldin).
