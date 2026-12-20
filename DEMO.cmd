@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1 || (echo Demarrez Docker Desktop puis reessayez. & pause & exit /b 1)
if not exist .env (
  where py >nul 2>&1
  if errorlevel 1 (python configurer.py) else (py -3 configurer.py)
  if not exist .env (echo Installez Python 3.12 puis reessayez. & pause & exit /b 1)
)
docker compose -f compose.demo.yml up -d --build --wait || (pause & exit /b 1)
echo Identifiant admin. Mot de passe dans .env, ligne ADMIN_PASSWORD.
start "" "http://127.0.0.1:8503"
pause
