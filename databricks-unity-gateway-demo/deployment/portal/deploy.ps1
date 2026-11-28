param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^sha256:[a-f0-9]{64}$')]
    [string]$ImageDigest,
    [switch]$WhatIfOnly
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$stateDirectory = Join-Path $repoRoot '.local/portal'
$identity = Get-Content -Raw (Join-Path $stateDirectory 'identity.json') | ConvertFrom-Json
$gateway = Get-Content -Raw (Join-Path $repoRoot '.local/hybrid/gateway.json') | ConvertFrom-Json
$parameters = @{
    '$schema' = 'https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#'
    contentVersion = '1.0.0.0'
    parameters = @{
        imageDigest = @{ value = $ImageDigest }
        portalClientId = @{ value = $identity.client_id }
        tenantId = @{ value = $identity.tenant_id }
        allowedObjectIds = @{ value = ($identity.allowed_object_ids -join ',') }
        portalOrigin = @{ value = $identity.origin }
        portalDbClientId = @{ value = $gateway.portal.client_id }
    }
}
$parameterPath = Join-Path $stateDirectory 'app-parameters.json'
$parameters | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 $parameterPath
$templatePath = Join-Path $PSScriptRoot 'app.bicep'
az deployment group what-if --resource-group rg-databricks --name mallorca-demo-portal --template-file $templatePath --parameters "@$parameterPath"
if ($LASTEXITCODE -ne 0) { throw 'Azure what-if failed' }
if ($WhatIfOnly) { return }
az deployment group create --resource-group rg-databricks --name mallorca-demo-portal --template-file $templatePath --parameters "@$parameterPath" --query properties.outputs -o json | Set-Content -Encoding utf8 (Join-Path $stateDirectory 'app-outputs.json')
if ($LASTEXITCODE -ne 0) { throw 'Azure deployment failed' }
az containerapp show --resource-group rg-databricks --name mallorca-demo-portal --query '{name:name,provisioningState:properties.provisioningState,runningStatus:properties.runningStatus,fqdn:properties.configuration.ingress.fqdn,latestReadyRevisionName:properties.latestReadyRevisionName,image:properties.template.containers[0].image,identity:identity,scale:properties.template.scale}' -o json | Set-Content -Encoding utf8 (Join-Path $stateDirectory 'app-status.json')
if ($LASTEXITCODE -ne 0) { throw 'Unable to verify Azure Container App' }
Get-Content (Join-Path $stateDirectory 'app-outputs.json')
$healthReady = $false
for ($attempt = 1; $attempt -le 12; $attempt++) {
    try {
        $health = Invoke-RestMethod -Uri ($identity.origin + '/healthz') -TimeoutSec 10
        if ($health.status -eq 'ok') { $healthReady = $true; break }
    } catch {
        Write-Host "Waiting for portal readiness (attempt $attempt/12)"
    }
    if ($attempt -lt 12) { Start-Sleep -Seconds 5 }
}
@{ ready = $healthReady; checkedAt = (Get-Date).ToUniversalTime().ToString('o'); url = ($identity.origin + '/healthz') } | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $stateDirectory 'deployment-health.json')
if (-not $healthReady) { throw 'Azure deployment completed but portal health did not become ready. Inspect Container App console/system logs.' }
Write-Host 'Portal health is ready'
