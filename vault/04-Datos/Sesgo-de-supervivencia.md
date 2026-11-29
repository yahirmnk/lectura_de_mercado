---
tags: [datos, sesgos, etica]
fecha: 2026-11-29
---
# Sesgo de supervivencia en las acciones individuales

## Qué es
El **sesgo de supervivencia** aparece cuando se analizan solo los casos que "sobrevivieron" hasta hoy y se ignoran los que desaparecieron. En inversiones: si hoy elegimos acciones que *sabemos* que existen y son grandes, su historia se ve mejor que la de una acción típica, porque las empresas que quebraron, salieron de bolsa o se quedaron pequeñas no aparecen en la muestra.

## Por qué afecta a ProyectaIA
- **MSFT, NVDA y WALMEX.MX se eligieron en 2026**, sabiendo que son empresas exitosas. NVDA es el caso extremo: su rendimiento histórico es excepcional precisamente porque fue una de las ganadoras de la década.
- Un modelo entrenado con esa historia tiende a **sobreestimar el rendimiento esperado** y a **subestimar el riesgo** de "invertir en una acción individual", porque nunca vio a las perdedoras.
- Los **índices** (S&P 500, Nasdaq) tienen menos sesgo, porque su composición se renueva y en su historia sí están las empresas que salieron. Aun así, el índice de hoy no es el de 1990.
- La **concentración** también agrava el riesgo: una sola empresa puede caer 70-90 % y no recuperarse, algo que no se ve en estas tres.

## Cómo se mitiga
1. **Nota visible en la interfaz** (Simulador y Comparador) cuando el instrumento es una acción individual: los resultados históricos de empresas exitosas no garantizan que una acción elegida hoy se comporte igual.
2. Las acciones **no se mezclan con los índices** para entrenar el modelo de índices. Si se usan, se reporta por separado.
3. Se recomienda comparar siempre contra el índice correspondiente (MSFT/NVDA contra el S&P 500 o el Nasdaq; WALMEX contra CETES y la inflación).
4. En el reporte final se menciona como **limitación** del criterio de gobernanza ética (rúbrica, criterio 2: mitigación de sesgos).

## Relación con otras notas
- [[Mejoras-noche]] · [[ADR-008 Regla de validacion tras usar el test]] · [[3-Preparacion-de-datos]]
