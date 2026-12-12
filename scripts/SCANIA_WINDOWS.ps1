param([ValidateSet('install','download','prepare','train','evaluate','test','docker')][string]$Step='install')
$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Step -eq 'install') {
    py -3.12 -m venv .venv-scania
    & .\.venv-scania\Scripts\python.exe -m pip install -r scania\requirements.lock
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    & .\.venv-scania\Scripts\python.exe -m pip install pytest==9.2.0 ruff==0.17.7 'dvc>=3,<4' build matplotlib
    exit $LASTEXITCODE
}
$python = Join-Path (Get-Location) '.venv-scania\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Run -Step install first (Python 3.12 required).' }
$env:PYTHONUTF8='1'
$env:MLFLOW_DISABLE_TELEMETRY='true'
$env:DO_NOT_TRACK='1'
$env:OMP_NUM_THREADS='2'
$env:OPENBLAS_NUM_THREADS='2'
if ($Step -eq 'download') { & $python -m scania.download }
if ($Step -eq 'prepare') { & $python -m scania.data --max-vehicles 5000 }
if ($Step -eq 'train') { & $python -m scania.train }
if ($Step -eq 'evaluate') { & $python -m scania.train --evaluate }
if ($Step -eq 'test') { & $python -m pytest -q tests\test_scania.py }
if ($Step -eq 'docker') { docker compose -f compose.scania.yml up -d --build --wait mlflow }
if ($LASTEXITCODE -ne 0) { throw "Step failed: $Step" }
