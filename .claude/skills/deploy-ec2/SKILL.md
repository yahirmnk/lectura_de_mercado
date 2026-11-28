---
name: deploy-ec2
description: Guía paso a paso para desplegar ProyectaIA en AWS EC2 desde AWS Academy Learner Lab con Docker Compose. Usar cuando el usuario quiera desplegar, actualizar el servidor o preparar la demo en vivo.
---

# Despliegue en EC2 (AWS Academy Learner Lab)

Acciones en la consola de AWS las hace el usuario; tú le das los pasos exactos y verificas lo que puedas por terminal. Nunca termines instancias ni borres recursos sin confirmación.

## Una sola vez
1. **Start Lab** en Learner Lab y esperar el indicador verde. Región `us-east-1`.
2. **S3:** crear bucket `proyectaia-<equipo>-dw` (si no existe).
3. **EC2 → Launch instance:**
   - Ubuntu Server 24.04 LTS, `t3.medium` (o `t3.small`), 20 GB.
   - Key pair `vockey` (descargar `labsuser.pem` desde AWS Details).
   - Security Group `proyectaia-sg`: SSH 22 (My IP), TCP 8000 y 8501 (0.0.0.0/0).
   - Advanced details → IAM instance profile: **LabInstanceProfile**.
4. **Elastic IP:** asignar y asociar a la instancia.
5. Conectarse: `ssh -i labsuser.pem ubuntu@<ELASTIC_IP>`
6. Instalar Docker:
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker ubuntu && newgrp docker
   ```
7. `git clone <repo> proyectaia && cd proyectaia`
8. `cp .env.example .env` y editar (sin llaves de AWS: el perfil de instancia da acceso a S3). `APP_ENV=prod`.
9. `docker compose up -d --build`
10. Verificar: `curl localhost:8000/salud`, abrir `http://<ELASTIC_IP>:8501`.

## Para actualizar
```bash
cd proyectaia && git pull && docker compose up -d --build
```

## Día de la exposición
- Iniciar el Lab **30 min antes**, prender la instancia, esperar ~2 min.
- Verificar `http://<ELASTIC_IP>:8000/docs` y `http://<ELASTIC_IP>:8501`.
- Tener el video de respaldo de la demo a la mano.

Documenta cualquier cambio en `vault/06-Arquitectura/Despliegue.md`.
