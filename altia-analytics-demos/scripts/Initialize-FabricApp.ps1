param([string]$Python='python',[string]$ScaffolderVersion='latest',[switch]$Execute)
$ErrorActionPreference='Stop'
if ($ScaffolderVersion -notmatch '^(latest|\d+\.\d+\.\d+([-+][A-Za-z0-9.-]+)?)$') { throw 'Versión del scaffold inválida' }
$repo=Split-Path -Parent $PSScriptRoot
$json=& $Python (Join-Path $PSScriptRoot 'public_config.py')
if ($LASTEXITCODE -ne 0) { throw 'Falta configuración pública de Fabric' }
$cfg=($json -join "`n") | ConvertFrom-Json
$parent=Join-Path $repo 'apps\fabric\generated'
$project=Join-Path $parent 'liquidity-app'
if (Test-Path -LiteralPath $project) { throw 'El scaffold ya existe. No se sobrescribe.' }
Write-Host "Plantilla oficial dataapp, workspace $($cfg.FABRIC_WORKSPACE_NAME), destino $project"
if (-not $Execute) { Write-Host 'Plan únicamente. Añade -Execute para crear el scaffold y registrar su conector.'; exit 0 }
New-Item -ItemType Directory -Path $parent -Force | Out-Null
Push-Location $parent
try {
    & npm create "@microsoft/rayfin@$ScaffolderVersion" -- liquidity-app --template dataapp --workspace $cfg.FABRIC_WORKSPACE_NAME
    if ($LASTEXITCODE -ne 0) { throw 'Falló el scaffold oficial' }
    Set-Location -LiteralPath $project
    & npx rayfin connector add --type fabric-semanticmodel --workspace-id $cfg.FABRIC_WORKSPACE_ID --item-id $cfg.FABRIC_SEMANTIC_MODEL_ID --name liquidityModel --operations executeQuery
    if ($LASTEXITCODE -ne 0) { throw 'Falló el registro del conector; revisar login y permisos' }
    # Do not guess SDK versions: the CLI prints the required version-matched install command.
    Copy-Item -LiteralPath (Join-Path $repo 'apps\fabric\feature') -Destination (Join-Path $project 'liquidity-feature') -Recurse
    if (Test-Path -LiteralPath (Join-Path $repo 'artifacts\powerbi\demo-context.json')) {
        Copy-Item -LiteralPath (Join-Path $repo 'artifacts\powerbi\demo-context.json') -Destination (Join-Path $project 'liquidity-feature\demo-context.json')
    }
    Write-Host 'Scaffold creado. Ejecuta la instalación de paquetes indicada por el CLI y sigue demos/02-fabric-app.md para integrar la feature y publicar.'
} finally { Pop-Location }
