param([switch]$Install)
$ErrorActionPreference='Stop'
$commands=@('copilot plugin marketplace add microsoft/skills-for-fabric','copilot plugin install powerbi-authoring@fabric-collection')
if (-not $Install) { $commands; Write-Host 'Ejecuta con -Install para instalar en tu cliente Copilot.'; exit 0 }
Get-Command copilot -ErrorAction Stop | Out-Null
& copilot plugin marketplace add microsoft/skills-for-fabric
if ($LASTEXITCODE -ne 0) { throw 'No se ha registrado el marketplace oficial' }
& copilot plugin install powerbi-authoring@fabric-collection
if ($LASTEXITCODE -ne 0) { throw 'No se ha instalado el plugin oficial' }
Write-Host 'En Copilot ejecuta /skills y confirma semantic-model-authoring y las skills de informes disponibles.'
