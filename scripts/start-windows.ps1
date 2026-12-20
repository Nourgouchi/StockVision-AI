param([int]$ApiPort = 8000, [int]$UiPort = 8501)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$stockvisionPython = (Resolve-Path '.venv/Scripts/python.exe').Path
$stockvisionLogs = 'data/local/logs'
New-Item -ItemType Directory -Force $stockvisionLogs | Out-Null
& $stockvisionPython -m stockvision.pipeline setup
if ($LASTEXITCODE -ne 0) { throw 'Initialisation StockVision en échec.' }

$env:API_URL = "http://127.0.0.1:$ApiPort"
$stockvisionApi = Start-Process -FilePath $stockvisionPython -ArgumentList @('-m','uvicorn','stockvision.api:app','--host','127.0.0.1','--port',$ApiPort) -WindowStyle Hidden -PassThru -RedirectStandardOutput "$stockvisionLogs/api-$ApiPort.out" -RedirectStandardError "$stockvisionLogs/api-$ApiPort.err"
try {
    $stockvisionReady = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if ($stockvisionApi.HasExited) { throw "API arrêtée. Consulter $stockvisionLogs/api-$ApiPort.err." }
        try {
            $stockvisionReady = (Invoke-RestMethod "$env:API_URL/health" -TimeoutSec 2).status -eq 'up'
            if ($stockvisionReady) { break }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $stockvisionReady) { throw 'API indisponible après la période de démarrage.' }
    & $stockvisionPython -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.headless true --server.port $UiPort
} finally {
    if (-not $stockvisionApi.HasExited) { Stop-Process -Id $stockvisionApi.Id }
}
