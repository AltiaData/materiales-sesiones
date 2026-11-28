[CmdletBinding()]
param(
    [ValidateSet("Comprobar", "Revenue", "Atencion", "Herramienta", "Pruebas", "Offline", "Mcp", "Limites")]
    [string]$Accion = "Comprobar",
    [string]$Reserva = "900020001",
    [string]$Peticion = "Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?",
    [string]$PythonExecutable = (Join-Path $env:LOCALAPPDATA "ALTIA\MallorcaUnityGateway\.venv\Scripts\python.exe")
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)) {
    throw "Ejecutar preparar_entorno.ps1 -WithTests antes de continuar, o indicar -PythonExecutable."
}
# Resolver antes de Push-Location para admitir rutas relativas a la carpeta del usuario.
$DemoPython = (Resolve-Path -LiteralPath $PythonExecutable).ProviderPath
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
$ExitResult = 0
Push-Location -LiteralPath $PSScriptRoot
try {
    switch ($Accion) {
        "Comprobar" { & $DemoPython ".\comprobar_conexion.py" }
        "Revenue" { & $DemoPython ".\revenue_demo.py" }
        "Atencion" { & $DemoPython ".\atencion_demo.py" --booking-id $Reserva --request $Peticion }
        "Herramienta" { & $DemoPython ".\check_booking_mcp.py" --booking-id $Reserva }
        "Pruebas" { & $DemoPython -m unittest discover -s tests -v }
        "Mcp" { & $DemoPython ".\booking_mcp.py" }
        "Limites" { & $DemoPython ".\prueba_limites.py" }
        "Offline" {
            & $DemoPython ".\revenue_demo.py" --offline
            if ($LASTEXITCODE -ne 0) { $ExitResult = $LASTEXITCODE }
            & $DemoPython ".\atencion_demo.py" --offline --request $Peticion
        }
    }
    if ($LASTEXITCODE -ne 0) { $ExitResult = $LASTEXITCODE }
} finally {
    Pop-Location
}
exit $ExitResult
