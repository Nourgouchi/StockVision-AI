@echo off
setlocal
cd /d "%~dp0"
if not exist "StockVision-AI.zip" (
  echo Telechargez le depot complet avec Code - Download ZIP, puis extrayez-le.
  pause
  exit /b 1
)
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; if ((Get-FileHash -LiteralPath './StockVision-AI.zip').Hash -ne '76A246996701A87D90098478BDCC473CAE41CAD674D09BCA752D33F8EF90B769') {throw 'Archive differente de la version attendue'}; if (-not (Test-Path -LiteralPath './StockVision-AI')) {Expand-Archive -LiteralPath './StockVision-AI.zip' -DestinationPath .}; if (-not (Test-Path -LiteralPath './StockVision-AI/DEMO.cmd')) {throw 'Extraction incomplete'}"
if errorlevel 1 (
  pause
  exit /b 1
)
call "StockVision-AI\DEMO.cmd"
