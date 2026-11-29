@echo off
chcp 65001 >nul
REM Reanuda el plan de mejoras nocturno de ProyectaIA en la rama "mejoras".
REM Se ejecuta desde el Programador de tareas (tarea "ProyectaIA-reanudar", 4:40 a.m.).
REM Modo no interactivo (-p) + continuar la ultima conversacion (--continue).
REM Permisos: "dontAsk" niega todo lo no permitido; git push queda prohibido
REM explicitamente (ademas de estar en "ask" en .claude/settings.json).

cd /d "C:\Development\Lectura-de-Mercado" || exit /b 1
if not exist "logs" mkdir "logs"

REM Seguridad: solo trabajar en la rama "mejoras".
git checkout mejoras >> "logs\reanudar.log" 2>&1

echo ===== %DATE% %TIME% inicio ===== >> "logs\reanudar.log"

"C:\Users\pyahi\AppData\Local\Microsoft\WinGet\Links\claude.exe" ^
  "Continúa con el plan de mejoras nocturno desde donde te quedaste. Revisa vault/00-Contexto/Mejoras-noche.md para saber el avance." ^
  -p --continue ^
  --permission-mode dontAsk ^
  --allowedTools "Read" "Glob" "Grep" "Edit" "Write" "Agent" "Skill" "ToolSearch" ^
    "Bash(uv run:*)" "Bash(uv sync:*)" "Bash(uv add:*)" "Bash(uv lock:*)" ^
    "Bash(git status:*)" "Bash(git diff:*)" "Bash(git log:*)" "Bash(git add:*)" ^
    "Bash(git commit:*)" "Bash(git restore:*)" "Bash(git checkout:*)" "Bash(git branch:*)" ^
    "Bash(git rev-parse:*)" "Bash(git stash:*)" "Bash(git show:*)" ^
    "Bash(python:*)" "Bash(cd:*)" "Bash(ls:*)" ^
    "Bash(grep:*)" "Bash(wc:*)" "Bash(date:*)" "Bash(echo:*)" "Bash(mkdir:*)" ^
    "Bash(curl localhost:*)" "Bash(curl -s localhost:*)" "Bash(docker compose ps:*)" ^
  --disallowedTools "Bash(git push:*)" "Bash(aws:*)" "Bash(git checkout main:*)" "Read(./.env)" ^
  >> "logs\reanudar.log" 2>&1

echo ===== %DATE% %TIME% fin (codigo %ERRORLEVEL%) ===== >> "logs\reanudar.log"
