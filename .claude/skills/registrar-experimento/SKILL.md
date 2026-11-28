---
name: registrar-experimento
description: Guarda en vault/05-Experimentos los resultados de cada entrenamiento de modelo (parámetros, métricas, comparación con baseline). Usar cada vez que se entrene o ajuste un modelo.
---

# Registrar experimento

1. Obtén la información del entrenamiento: `metadata.json` del modelo o la salida de `ml/train.py`.
2. Crea `vault/05-Experimentos/EXP-<NNN>-<nombre-corto>.md` (NNN = siguiente número consecutivo) copiando `vault/_plantillas/Experimento.md`.
3. Llena: modelo, variables usadas, periodo de entrenamiento/prueba, esquema de validación, hiperparámetros, métricas (RMSE, R², pinball loss por cuantil, cobertura P10-P90; Silueta y Davies-Bouldin si es K-Means), comparación con baseline y conclusión honesta.
4. Actualiza la tabla de `vault/05-Experimentos/Resumen.md` con una fila nueva.
5. Si este experimento pasa a ser el modelo vigente, indícalo en `vault/03-CRISP-DM/5-Evaluacion.md`.
