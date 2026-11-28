---
tags: [contexto]
---
# ProyectaIA

**Nombre completo:** ProyectaIA: Sistema de proyección probabilística de rendimientos en instrumentos financieros mediante machine learning.

**Materia:** Extracción de Conocimiento en Bases de Datos · 9° cuatrimestre · Ing. en Desarrollo y Gestión de Software · UTBIS Puebla.
**Exposición:** miércoles 2 de diciembre de 2026.
**Equipo:** _(agregar integrantes y quién lleva cada capa)_

## Problema
Gran parte de la población de Puebla no invierte su dinero o lo mantiene en instrumentos que pierden valor frente a la inflación, principalmente por falta de información sobre cuánto podría ganar o perder en distintas opciones de inversión.

## Solución
ProyectaIA analiza el comportamiento histórico de instrumentos como el S&P 500, el Nasdaq, ETFs y opciones bancarias (CETES), y mediante machine learning proyecta **escenarios realistas** (P10 / P50 / P90 y probabilidad de pérdida) para un monto y plazo elegidos por el usuario.

> No predice una cifra exacta: proyecta el rango de resultados posibles con su probabilidad.

## Ficha para la rúbrica
| Campo | Valor |
|---|---|
| Ámbito territorial | Estatal (Puebla) |
| Enfoque de modelado | Supervisado (LightGBM cuantílico) + complemento no supervisado (K-Means) |
| Almacenamiento DW | Híbrido (S3 + PostgreSQL) |
| Criterio SEAES rector | Innovación social (apoyo: Vanguardia) |
| Tecnología emergente | LLM (Claude) que explica resultados en lenguaje natural |

## Enlaces
- [[Plan]] · [[Rubrica]]
- [[Fuentes]] · [[Arquitectura]] · [[Despliegue]]
- Decisiones: [[ADR-001 Proyeccion probabilistica con LightGBM cuantilico]] · [[ADR-002 Interfaz Streamlit con tema de terminal de trading]] · [[ADR-003 AWS Academy Learner Lab]] · [[ADR-004 Asistente LLM sin RAG en la primera version]]
