param([string]$Python='python')
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
Push-Location $repo
try {
    & $Python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Fallan las pruebas Python' }
    & node --test tests/scenarios.test.mjs
    if ($LASTEXITCODE -ne 0) { throw 'Fallan las pruebas de escenarios' }
    & $Python scripts/check_repository.py
    if ($LASTEXITCODE -ne 0) { throw 'Fallan las comprobaciones estáticas' }
} finally { Pop-Location }
