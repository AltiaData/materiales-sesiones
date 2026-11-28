[CmdletBinding(SupportsShouldProcess)]
param()
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
$dest=Join-Path $repo '.env'
if (Test-Path -LiteralPath $dest) {
    Write-Host "Ya existe $dest. Se conserva sin cambios."
    return
}
if ($PSCmdlet.ShouldProcess($dest, 'Crear configuración única desde .env.example')) {
    Copy-Item -LiteralPath (Join-Path $repo '.env.example') -Destination $dest
    Write-Host "Configuración preparada en $dest. No se han mostrado secretos."
}
