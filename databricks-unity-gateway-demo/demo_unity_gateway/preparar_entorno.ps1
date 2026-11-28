[CmdletBinding()]
param(
    [string]$PythonExecutable = "py",
    [string]$EnvironmentDirectory = (Join-Path $env:LOCALAPPDATA "ALTIA\MallorcaUnityGateway\.venv"),
    [switch]$WithTests
)
$ErrorActionPreference = "Stop"
$launcherArgs = @()
if ([IO.Path]::GetFileNameWithoutExtension($PythonExecutable) -eq "py") {
    $launcherArgs = @("-3.12")
}
& $PythonExecutable @launcherArgs -c "import sys; assert sys.version_info[:2] == (3, 12), 'Se requiere Python 3.12 para el entorno ensayado'"
if ($LASTEXITCODE -ne 0) { throw "Indica una instalación de Python 3.12 mediante -PythonExecutable." }

$targetEnvironment = [IO.Path]::GetFullPath($EnvironmentDirectory)
$demoPython = Join-Path $targetEnvironment "Scripts\python.exe"
if (Test-Path -LiteralPath $targetEnvironment) {
    if (-not (Test-Path -LiteralPath (Join-Path $targetEnvironment "pyvenv.cfg"))) {
        throw "El destino existe y no es un entorno virtual. Usa otro -EnvironmentDirectory."
    }
} else {
    & $PythonExecutable @launcherArgs -m venv $targetEnvironment
    if ($LASTEXITCODE -ne 0) { throw "No se pudo crear el entorno virtual." }
}
& $demoPython -c "import sys; assert sys.version_info[:2] == (3, 12)"
if ($LASTEXITCODE -ne 0) { throw "El entorno existente no utiliza Python 3.12." }
$requirementsName = if ($WithTests) { "requirements-dev.txt" } else { "requirements.txt" }
& $demoPython -m pip install -r (Join-Path $PSScriptRoot $requirementsName)
if ($LASTEXITCODE -ne 0) { throw "La instalación de dependencias no terminó correctamente." }
& $demoPython -m pip check
if ($LASTEXITCODE -ne 0) { throw "Hay dependencias incompatibles." }
Write-Output "Entorno preparado: $demoPython"
Write-Output "No se han leído credenciales ni realizado llamadas a Databricks."
