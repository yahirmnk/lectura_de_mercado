# Reporte ejecutivo · ProyectaIA

**Sistema de proyección probabilística de rendimientos en instrumentos financieros mediante machine learning**
UTBIS Puebla · Extracción de Conocimiento en Bases de Datos · 9° cuatrimestre · Diciembre 2026

| Campo | Valor |
|---|---|
| Ámbito territorial | Estatal (Puebla) |
| Enfoque de modelado | Supervisado (LightGBM cuantílico) + no supervisado (K-Means) |
| Almacenamiento | Híbrido: AWS S3 (Data Warehouse) + PostgreSQL |
| Criterio SEAES rector | **Innovación social** (apoyo: Vanguardia) |
| Tecnología emergente | LLM (Gemini) que explica los resultados en lenguaje natural |
| Equipo | _(agregar integrantes)_ |

---

## 1. Problema
Gran parte de la población no invierte su dinero o lo mantiene en instrumentos que pierden valor frente a la inflación, principalmente por falta de información sobre cuánto podría ganar o perder en cada opción. Eso la deja expuesta a fraudes que prometen rendimientos imposibles.

Datos oficiales (ENIF 2024, INEGI–CNBV, población de 18 a 70 años):
- Solo el **63.0 %** tiene una cuenta de ahorro formal, con una brecha de género: **58.6 % de las mujeres** contra **68 % de los hombres**.
- El ahorro informal (tandas, guardar en casa) sigue siendo el mecanismo más usado.
- Con una inflación anual de **3.75 %** (INPC, octubre 2026), $10,000 guardados desde 2015 equivalen hoy a unos **$5,925** de poder de compra, mientras que reinvertidos en CETES 28 equivaldrían a unos **$13,415** (cálculo del propio sistema con datos de Banxico).

_Para Puebla: agregar el indicador estatal de la ENIF 2024 (microdatos por entidad) o del Panorama de Inclusión Financiera de la CNBV._

## 2. Solución
ProyectaIA es una plataforma web gratuita donde cualquier persona elige **monto, plazo e instrumento** (S&P 500, Nasdaq, ETFs, acciones o CETES) y obtiene, en lugar de una promesa:
- **Tres escenarios**: pesimista (P10), central (P50) y optimista (P90).
- La **probabilidad de perder dinero**.
- La comparación contra **CETES** y contra la **inflación**.
- Su **perfil de riesgo** (conservador, moderado, agresivo).
- Una **explicación en lenguaje sencillo** generada por IA, en español o inglés.

## 3. Cómo funciona
1. **Datos**: 15 series oficiales y de mercado (Yahoo Finance, Banxico, FRED) desde 1985, procesadas sin usar información del futuro.
2. **Machine learning**: LightGBM de regresión cuantílica estima el rango de rendimientos según las condiciones económicas actuales; K-Means agrupa los instrumentos por riesgo; Monte Carlo simula 10 000 escenarios del monto del usuario.
3. **Validación estricta**: walk-forward en orden cronológico y un periodo de prueba (2022–2025) evaluado una sola vez.
4. **Plataforma**: API FastAPI + PostgreSQL + Streamlit, desplegada en AWS (S3 + EC2).

## 4. Resultados

| Hallazgo | Resultado |
|---|---|
| Riesgo extremo a 12 meses | El modelo **estima mejor que el método histórico los escenarios malo y bueno** (P10 y P90), con rangos más angostos y cobertura de 85 % (meta 80 %) |
| Mediana a 12 meses | No supera al método histórico: predecir la tendencia central del mercado es muy difícil, y por eso el sistema muestra rangos y no cifras exactas |
| Corto plazo | A 1 mes el modelo **gana** al método histórico; a 3 meses empata |
| Perfiles de riesgo | 3 perfiles con K-Means (Silueta 0.51, Davies-Bouldin 0.62) |
| Estrategia cuantitativa | Usar el escenario pesimista como filtro de crisis igualó a "comprar y mantener" en 2022–2025 y lo superó en el periodo histórico gracias a la crisis de 2008 |

**Conclusión:** el aporte del sistema no es adivinar el mercado, sino **medir el riesgo de forma honesta** y comunicarlo de manera comprensible.

## 5. Criterio SEAES: Innovación social
Solución original, de **bajo costo** (todas las herramientas son gratuitas o de nivel educativo) y **replicable** por cajas de ahorro, cooperativas, programas municipales de educación financiera u organizaciones civiles de Puebla.

**Métricas de impacto** (registradas por el sistema en PostgreSQL):
| Indicador | Cómo se mide |
|---|---|
| Simulaciones realizadas | Registros en la tabla `simulaciones` |
| Instrumentos comparados por usuario | Simulaciones distintas por usuario anónimo |
| Comparaciones contra la inflación | Simulaciones con la comparación activada |

**Apoyo: Vanguardia** (LLM que explica resultados, regresión cuantílica, despliegue en la nube) y **Equidad** (brecha de ahorro formal entre mujeres y hombres; el sistema no usa género ni datos personales en sus cálculos).

## 6. Ética y gobernanza
- Aviso permanente: herramienta educativa, no asesoría financiera.
- Usuarios anónimos y datos personales mínimos (LFPDPPP).
- Al LLM solo se envían números de la simulación.
- Sesgos y limitaciones visibles en la interfaz: sesgo de supervivencia en acciones, diferencia de moneda (USD vs MXN) y ausencia de dividendos.

## 7. Limitaciones y trabajo futuro
- Las proyecciones de índices de EE. UU. no incluyen tipo de cambio ni dividendos.
- La cuota gratuita del LLM es limitada; si se agota, el sistema usa una explicación de plantilla.
- Futuro: modelar el tipo de cambio peso–dólar, incluir más instrumentos mexicanos (FIBRAS, ETFs de la BMV) y un cuestionario de perfil de riesgo del usuario.

## Fuentes
- INEGI y CNBV. *Encuesta Nacional de Inclusión Financiera (ENIF) 2024*. https://www.inegi.org.mx/programas/enif/2024/
- Banxico. *Sistema de Información Económica (SIE)*: CETES 28, INPC, tipo de cambio. https://www.banxico.org.mx/SieInternet/
- Federal Reserve Bank of St. Louis. *FRED*: FEDFUNDS, DGS10. https://fred.stlouisfed.org/
