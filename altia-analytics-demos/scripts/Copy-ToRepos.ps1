param([string]$Destination='C:\repos\materiales-sesiones')
$ErrorActionPreference='Stop'
$source=[IO.Path]::GetFullPath((Split-Path -Parent (Split-Path -Parent $PSScriptRoot)))
if (-not (Test-Path -LiteralPath (Join-Path $source '.git'))) { throw 'No se encuentra la raíz Git de materiales-sesiones' }
$target=[IO.Path]::GetFullPath($Destination)
if ($target -eq $source -or $target.StartsWith($source+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'El destino debe ser externo al repositorio origen' }
if (Test-Path -LiteralPath $target) { throw 'El destino existe; no se sobrescribe ni mezcla' }
$parent=Split-Path -Parent $target
if (-not (Test-Path -LiteralPath $parent)) { throw 'La carpeta padre de destino no existe' }
New-Item -ItemType Directory -Path $target | Out-Null
Get-ChildItem -LiteralPath $source -Force | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $target $_.Name) -Recurse -Force
}
Write-Host "Repositorio copiado a $target"
