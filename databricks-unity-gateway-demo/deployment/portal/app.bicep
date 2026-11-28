targetScope = 'resourceGroup'

param location string = 'westeurope'
param registryServer string = 'mallorcamcpgpkxgdo2dxo7s.azurecr.io'
param imageDigest string
param environmentName string = 'cae-mallorca-mcp'
param identityName string = 'id-mallorca-portal'
param portalClientId string
param allowedObjectIds string
param tenantId string = tenant().tenantId
param portalOrigin string = 'https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io'
param portalDbClientId string
param workspaceHost string = 'https://adb-7405608238709314.14.azuredatabricks.net'

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' existing = { name: environmentName }
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = { name: identityName }
resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'mallorca-demo-portal'
  location: location
  tags: { application: 'mallorca-unity-gateway', component: 'demo-portal' }
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identity.id}': {} }
  }
  properties: {
    managedEnvironmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: { external: true, targetPort: 8080, transport: 'http', allowInsecure: false }
      registries: [{ server: registryServer, identity: identity.id }]
      secrets: [{ name: 'gateway-oauth', keyVaultUrl: 'https://kv-mcp-gpkxgdo2dxo7s.vault.azure.net/secrets/portal-gateway-client-secret', identity: identity.id }]
    }
    template: {
      containers: [{
        name: 'portal'
        image: '${registryServer}/demo-portal@${imageDigest}'
        resources: { cpu: json('0.5'), memory: '1Gi' }
        env: [
          { name: 'TENANT_ID', value: tenantId }
          { name: 'PORTAL_CLIENT_ID', value: portalClientId }
          { name: 'PORTAL_ALLOWED_OBJECT_IDS', value: allowedObjectIds }
          { name: 'PORTAL_ORIGIN', value: portalOrigin }
          { name: 'PORTAL_DB_HOST', value: workspaceHost }
          { name: 'PORTAL_DB_CLIENT_ID', value: portalDbClientId }
          { name: 'PORTAL_DB_CLIENT_SECRET', secretRef: 'gateway-oauth' }
          { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
          { name: 'PYTHONNOUSERSITE', value: '1' }
        ]
        probes: [
          { type: 'Liveness', httpGet: { path: '/healthz', port: 8080 }, initialDelaySeconds: 10, periodSeconds: 15 }
          { type: 'Readiness', httpGet: { path: '/healthz', port: 8080 }, initialDelaySeconds: 5, periodSeconds: 10 }
          { type: 'Startup', httpGet: { path: '/healthz', port: 8080 }, initialDelaySeconds: 5, periodSeconds: 5, failureThreshold: 30 }
        ]
      }]
      scale: {
        minReplicas: 0
        maxReplicas: 2
        rules: [{ name: 'http', http: { metadata: { concurrentRequests: '5' } } }]
      }
    }
  }
}
output portalUrl string = 'https://${app.properties.configuration.ingress.fqdn}'
output appId string = app.id
