# Despliegue de ProyectaIA en AWS (Learner Lab)

Guía paso a paso desde Windows. Tiempo estimado: **45 a 60 minutos** la primera vez.
Arquitectura: S3 (Data Warehouse) + EC2 Ubuntu con Docker Compose (PostgreSQL + FastAPI + Streamlit).

> Las credenciales del Learner Lab duran unas 4 horas. Si aparece `ExpiredToken`, vuelve a copiarlas (paso A2).

---

## A. Laptop: subir el Data Warehouse a S3

**A1.** En AWS Academy abre el **Learner Lab** → **Start Lab** → espera el círculo **verde**.

**A2.** **AWS Details** → **AWS CLI: Show** → copia el bloque `[default]` completo. En PowerShell:

```powershell
mkdir $env:USERPROFILE\.aws -Force
notepad $env:USERPROFILE\.aws\credentials
```

Pega el bloque, guarda y cierra.

**A3.** En **AWS Details** → **Download PEM** → guarda `labsuser.pem` en `C:\Users\pyahi\.ssh\`.

**A4.** En la carpeta del proyecto, trae los últimos cambios (rama `main` ya con la rama `despliegue` fusionada) y sube los datos y modelos:

```powershell
cd C:\Development\Lectura-de-Mercado
git pull
.venv\Scripts\Activate.ps1
python -m scripts.s3_sync subir
```

Debe terminar con `Listo: N archivos (subir)`. Crea el bucket privado `proyectaia-yahir-dw-2026` si no existe
(el nombre sale de `S3_BUCKET` en tu `.env`).

---

## B. Consola de AWS: crear el servidor EC2

En la consola (botón **AWS** del Learner Lab), región **N. Virginia (us-east-1)**.

**B1. EC2 → Instances → Launch instances**
| Campo | Valor |
|---|---|
| Name | `proyectaia` |
| AMI | **Ubuntu Server 24.04 LTS** (64-bit x86) |
| Instance type | **t3.medium** (si no está permitido: t3.small) |
| Key pair | **vockey** |
| Storage | **20 GiB** gp3 |

**B2. Network settings → Edit → Create security group** `proyectaia-sg` con estas reglas de entrada:
| Tipo | Puerto | Origen |
|---|---|---|
| SSH | 22 | My IP |
| HTTP | 80 | Anywhere (0.0.0.0/0) |
| Custom TCP | 8000 | Anywhere (0.0.0.0/0) |
| Custom TCP | 8501 | Anywhere (0.0.0.0/0) |

PostgreSQL (5432/5433) **no** se abre: solo se usa dentro del servidor.

**B3. Advanced details → IAM instance profile:** **LabInstanceProfile**. Así el servidor lee S3 sin llaves.

**B4.** **Launch instance**.

**B5. Elastic IP** (URL fija): EC2 → **Elastic IPs** → **Allocate Elastic IP address** → **Allocate** →
**Actions → Associate Elastic IP address** → elige la instancia `proyectaia` → **Associate**. Anota la IP.

---

## C. Entrar al servidor por SSH (PowerShell)

**C1.** Arreglar permisos del `.pem` (Windows lo exige, una sola vez):

```powershell
icacls $env:USERPROFILE\.ssh\labsuser.pem /inheritance:r
icacls $env:USERPROFILE\.ssh\labsuser.pem /grant:r "$($env:USERNAME):(R)"
```

**C2.** Conectarse (cambia `IP` por tu Elastic IP; la primera vez responde `yes`):

```powershell
ssh -i $env:USERPROFILE\.ssh\labsuser.pem ubuntu@IP
```

---

## D. En el servidor: instalar y levantar

Ya dentro (la terminal dice `ubuntu@ip-...`):

**D1. Docker:**
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
exit
```
Vuelve a conectarte con el comando de C2 (para que se apliquen los permisos de Docker).

**D2. Código** (el repositorio es privado: GitHub pedirá usuario y un *Personal Access Token* como contraseña;
créalo en GitHub → Settings → Developer settings → Personal access tokens → Fine-grained, con acceso de
lectura a `lectura_de_mercado`):
```bash
git clone https://github.com/yahirmnk/lectura_de_mercado.git proyectaia
cd proyectaia
```

**D3. `.env` del servidor** (a mano, nunca en Git):
```bash
cp .env.example .env
nano .env
```
Cambia solo estas líneas y guarda con `Ctrl+O`, `Enter`, `Ctrl+X`:
```
APP_ENV=prod
POSTGRES_PASSWORD=una_contrasena_segura
S3_BUCKET=proyectaia-yahir-dw-2026
GEMINI_API_KEY=tu_key_de_gemini
```
No pongas llaves de AWS: el perfil `LabInstanceProfile` da acceso a S3.

**D4. Levantar todo:**
```bash
docker compose up -d --build
```
La primera vez tarda 5–10 minutos (construye la imagen y descarga de S3 los modelos y datos).

**D5. Verificar:**
```bash
docker compose ps
docker compose logs api --tail 30
curl -s localhost:8000/salud
```
`/salud` debe mostrar `"modelo_cargado": true`. En tu navegador:
- Página de presentación: `http://IP` (botón «Abrir simulador»)
- Interfaz: `http://IP:8501`
- API (Swagger): `http://IP:8000/docs`

---

## E. Día de la exposición

1. **30 min antes:** Learner Lab → **Start Lab** → EC2 → la instancia `proyectaia` → **Instance state → Start**.
2. Espera 2–3 minutos: Docker levanta todo solo (`restart: always`). La Elastic IP no cambia.
3. Abre `http://IP` (presentación), `http://IP:8501` y `http://IP:8000/docs`.
4. Usa el asistente (Gemini) **una sola vez** antes de exponer: la cuota gratuita es limitada.
5. Ten a la mano el video de respaldo.

## Actualizar el servidor después de un cambio

```bash
cd ~/proyectaia && git pull && docker compose up -d --build
```
Si cambiaron los modelos: súbelos desde la laptop (`python -m scripts.s3_sync subir`) y en el servidor
borra la carpeta local para forzar la descarga: `rm -rf models && docker compose restart api`.

## Problemas comunes

| Síntoma | Causa probable | Solución |
|---|---|---|
| `ExpiredToken` al subir a S3 | Credenciales del Lab caducadas | Repetir A2 |
| `Permission denied (publickey)` | Permisos del `.pem` o usuario equivocado | Repetir C1; el usuario es `ubuntu` |
| La página no carga desde el navegador | Security group sin 8501/8000 | Revisar B2 |
| `"modelo_cargado": false` | No se descargó de S3 | `docker compose logs api`; revisar que la instancia tenga `LabInstanceProfile` y que `S3_BUCKET` sea correcto |
| La instancia se apagó sola | Terminó la sesión del Lab | Start Lab y **Instance state → Start** |
