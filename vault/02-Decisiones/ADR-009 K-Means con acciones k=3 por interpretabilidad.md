---
tags: [adr]
estado: aceptada
fecha: 2026-11-29
---
# ADR-009 · K-Means con acciones: k = 3 fijado por interpretabilidad

## Contexto
Al agregar MSFT, NVDA y WALMEX.MX, la regla automática (rango combinado de Silueta y Davies-Bouldin, con el codo para desempatar) eligió **k = 6** ([[EXP-007-kmeans-con-acciones]]): Silueta 0.455 y DB 0.699, en el borde del rango probado (2-6). La Silueta máxima (0.488) y el codo estaban en k = 3. Con k = 6 los índices y ETFs pasaban de "moderado" a "moderado-conservador" y había seis etiquetas que no corresponden con el perfil de riesgo que el usuario elige (conservador, moderado, agresivo).

## Decisión
- **k = 3 fijo** (`kmeans_k_acciones = 3` en `core/config.py`): conservador, moderado y agresivo, para que los perfiles del K-Means coincidan con el perfil de riesgo del usuario.
- **Los centroides se ajustan solo con índices, ETFs y CETES** (`kmeans_ajuste_sin_acciones = True`, igual que en v2) y las acciones **solo se clasifican** con ese modelo. Motivo: con las acciones dentro del ajuste, k = 3 dedica un grupo a las ventanas tipo NVDA y junta a los índices con CETES en "conservador", lo que sería engañoso. Decisión del usuario, 29 nov.
- **El óptimo por métricas se sigue calculando y reportando** (`k_optimo_metricas = 6`) en la metadata, en `/modelo/metricas` (`kmeans_acciones`) y en la página Modelo: ★ = k usado, ◇ = óptimo por métricas.

## Resultado
- CETES28: conservador. ^GSPC, ^IXIC, SPY, QQQ, VOO: moderado (igual que en v2: **ninguna etiqueta cambia**).
- MSFT, NVDA, WALMEX.MX: moderado. Entre 27 % y 36 % de sus ventanas caen en "agresivo" (NVDA 36 %).

## Consecuencias
- (+) Etiquetas interpretables y estables respecto a v2. Se pueden comparar con el perfil del usuario.
- (−) Se renuncia al k con mejor métrica combinada. NVDA queda como "moderado" por la moda de sus ventanas, aunque es la más volátil (52 %): la proporción de ventanas agresivas se muestra en el Comparador.
- La métrica de k (Silueta, DB, codo) se sigue reportando completa para la rúbrica.
