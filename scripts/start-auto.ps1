param([switch]$Data, [switch]$BI, [switch]$Automation, [switch]$Replay)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (!(Test-Path data/local/mfcs/selection.csv)) {
    & .venv/Scripts/python.exe scripts/prepare_mfcs.py
    if ($LASTEXITCODE -ne 0) { throw 'Preparation des pieces impossible' }
}
function Invoke-StockVisionCompose {
    & docker compose -f docker-compose.yml -f compose.auto.yml -f compose.pieces.yml @args
    if ($LASTEXITCODE -ne 0) { throw "Echec Docker Compose : $args" }
}
Invoke-StockVisionCompose up -d --build --wait postgres api ui
Write-Host 'StockVision Auto : http://127.0.0.1:8503'
if ($Data) {
    Invoke-StockVisionCompose --profile stream up -d --wait kafka connect
    Invoke-StockVisionCompose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic stockvision.public.sales --partitions 1 --replication-factor 1
    Invoke-StockVisionCompose exec -T api python scripts/register_cdc.py
    Invoke-StockVisionCompose --profile spark build spark
    Invoke-StockVisionCompose --profile spark run --rm spark python -m stockvision.spark_jobs batch --pieces
    Invoke-StockVisionCompose --profile spark run --rm -T -v ./scripts/reconcile_auto.py:/workspace/reconcile_auto.py:ro spark python reconcile_auto.py
    Invoke-StockVisionCompose --profile spark run --rm spark python -m stockvision.ml
    Invoke-StockVisionCompose --profile spark run --rm spark python -m stockvision.pipeline export-decisions
    Invoke-StockVisionCompose --profile stream up -d consumer
}
if ($Replay) {
    if ($Data) {
        Invoke-StockVisionCompose exec -T api python -m stockvision.pipeline replay --destination cdc --count 1 --interval 0
    } else {
        Invoke-StockVisionCompose exec -T api python -m stockvision.pipeline replay --count 1 --interval 0
    }
}
if ($BI) {
    Invoke-StockVisionCompose --profile bi up -d --build --wait mlflow grafana superset
    & .venv/Scripts/python.exe scripts/setup_superset.py
    if ($LASTEXITCODE -ne 0) { throw 'Import Superset en echec' }
}
if ($Automation) {
    Invoke-StockVisionCompose --profile automation up -d --build --wait airflow
}
