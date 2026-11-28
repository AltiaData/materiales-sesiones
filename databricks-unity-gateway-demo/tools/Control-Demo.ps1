[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Medium')]
param(
    [ValidateSet('Estado', 'Detener', 'Arrancar')]
    [string]$Accion = 'Estado',
    [switch]$IncluirWarehouse,
    [string]$PythonExecutable = (Join-Path $PSScriptRoot '../.venv/Scripts/python.exe')
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $PythonExecutable)) {
    throw 'No se encuentra Python. Preparar .venv o indicar -PythonExecutable.'
}
if ($IncluirWarehouse -and $Accion -ne 'Detener') {
    throw '-IncluirWarehouse solo se indica al detener. Arrancar recupera la seleccion guardada.'
}
$arguments = @((Join-Path $PSScriptRoot 'demo_power.py'), $Accion)
if ($IncluirWarehouse) { $arguments += '--include-warehouse' }
if ($Accion -ne 'Estado') {
    if ($WhatIfPreference) {
        $arguments += '--dry-run'
    } elseif (-not $PSCmdlet.ShouldProcess('Recursos de la demo Mallorca en rg-databricks', $Accion)) {
        return
    }
}
& $PythonExecutable @arguments
if ($LASTEXITCODE -ne 0) { throw "Control de la demo fallo con codigo $LASTEXITCODE. Ver detalle anterior." }
