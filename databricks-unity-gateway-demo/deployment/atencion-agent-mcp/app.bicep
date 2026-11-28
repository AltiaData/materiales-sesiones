targetScope = 'resourceGroup'
param imageDigest string
resource environment 'Microsoft.App/managedEnvironments@2024-03-01' existing = { name: 'cae-mallorca-mcp' }
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = { name: 'id-atencion-adapter' }
resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'atencion-agent-mcp'
  location: 'westeurope'
  tags: { application: 'mallorca-unity-gateway', component: 'atencion-agent-mcp' }
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  properties: {
    managedEnvironmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: { external: true, targetPort: 8080, transport: 'http', allowInsecure: false }
      registries: [{ server: 'mallorcamcpgpkxgdo2dxo7s.azurecr.io', identity: identity.id }]
      secrets: [{ name: 'provider-bearer', keyVaultUrl: 'https://kv-mcp-gpkxgdo2dxo7s.vault.azure.net/secrets/atencion-adapter-bearer', identity: identity.id }]
    }
    template: {
      containers: [{
        name: 'adapter'
        image: 'mallorcamcpgpkxgdo2dxo7s.azurecr.io/atencion-agent-mcp@${imageDigest}'
        resources: { cpu: json('0.5'), memory: '1Gi' }
        env: [
          { name: 'FOUNDRY_PROJECT_ENDPOINT', value: 'https://cog-47pfytwexb54e.services.ai.azure.com/api/projects/mallorca-demo' }
          { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
          { name: 'MCP_PUBLIC_HOST', value: 'atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io' }
          { name: 'MCP_PROVIDER_BEARER', secretRef: 'provider-bearer' }
        ]
        probes: [
          { type: 'Liveness', httpGet: { path: '/healthz', port: 8080 }, initialDelaySeconds: 10, periodSeconds: 15 }
          { type: 'Readiness', httpGet: { path: '/readyz', port: 8080 }, initialDelaySeconds: 5, periodSeconds: 10 }
          { type: 'Startup', httpGet: { path: '/readyz', port: 8080 }, initialDelaySeconds: 5, periodSeconds: 5, failureThreshold: 30 }
        ]
      }]
      scale: { minReplicas: 0, maxReplicas: 2, rules: [{ name: 'http', http: { metadata: { concurrentRequests: '5' } } }] }
    }
  }
}
output mcpUrl string = 'https://${app.properties.configuration.ingress.fqdn}/mcp'
output appId string = app.id
