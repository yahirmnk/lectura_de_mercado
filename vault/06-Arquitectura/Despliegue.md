---
tags: [arquitectura, despliegue]
---
# Despliegue (manual técnico)

Guía completa en el skill `deploy-ec2` (`.claude/skills/deploy-ec2/SKILL.md`). Decisión: [[ADR-003 AWS Academy Learner Lab]].

## Datos de la instancia (llenar)
| Dato | Valor |
|---|---|
| Instance ID | (ver consola EC2) |
| Tipo | t3.medium |
| AMI | Ubuntu 24.04 LTS |
| Elastic IP | 100.63.236.173 |
| Security Group | proyectaia-sg (22 My IP; 80, 8000, 8501 Anywhere) |
| Perfil IAM | LabInstanceProfile |
| Bucket S3 | proyectaia-yahir-dw-2026 |

## Historial de despliegues
| Fecha | Commit | Notas |
|---|---|---|
| 2026-12-07 | 10250d0 | Primer despliegue: 4 servicios arriba (db, api, app, web); /salud con modelo v2, BD conectada, horizontes 12m/3m/1m, acciones y estrategia disponibles. Modelos y datos descargados de S3 con LabInstanceProfile. |
| | | |
