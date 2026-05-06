# Dot-source from project root:  . .\scripts\activate-dev.ps1
# Puts ./src on PYTHONPATH so `python -m historic_simulator.cli ...` works without `pip install -e .`.
$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $ProjectRoot
$src = Join-Path $ProjectRoot "src"
$env:PYTHONPATH = $src
Write-Host "PYTHONPATH=$src" -ForegroundColor Cyan
Write-Host "Tip: for normal use run: pip install -r requirements.txt  then  pip install -e ." -ForegroundColor DarkGray
