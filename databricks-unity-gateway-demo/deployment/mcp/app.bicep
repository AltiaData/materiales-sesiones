targetScope = 'resourceGroup'
param location string = 'westeurope'
param registryServer string
param imageDigest string
param vaultUri string
param environmentId string
param identityId string
param mcpHost string
param backendHost string
param backendClientId string
param backendSqlHttpPath string

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'booking-mcp'
  location: location
  tags: { application: 'mallorca-unity-gateway', component: 'booking-mcp' }
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identityId}': {} }
  }
  properties: {
    managedEnvironmentId: environmentId
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8080
        transport: 'http'
        allowInsecure: false
      }
      registries: [{ server: registryServer, identity: identityId }]
      secrets: [
        { name: 'backend-client-secret', keyVaultUrl: '${vaultUri}secrets/backend-db-client-secret', identity: identityId }
        { name: 'provider-bearer', keyVaultUrl: '${vaultUri}secrets/provider-bearer', identity: identityId }
      ]
    }
    template: {
      containers: [
        {
          name: 'backend'
          image: '${registryServer}/booking-mcp@${imageDigest}'
          command: ['python', '/app/backend.py']
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'MALLORCA_AUTH_MODE', value: 'oauth-m2m' }
            { name: 'MCP_BIND_HOST', value: '127.0.0.1' }
            { name: 'MCP_PUBLIC_HOST', value: mcpHost }
            { name: 'BACKEND_DB_HOST', value: backendHost }
            { name: 'BACKEND_DB_CLIENT_ID', value: backendClientId }
            { name: 'BACKEND_DB_CLIENT_SECRET', secretRef: 'backend-client-secret' }
            { name: 'BACKEND_SQL_HTTP_PATH', value: backendSqlHttpPath }
            { name: 'BOOKING_CATALOG', value: 'mallorca_hospitality' }
          ]
        }
        {
          name: 'proxy'
          image: '${registryServer}/booking-mcp@${imageDigest}'
          command: ['python', '/app/proxy.py']
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'MCP_PUBLIC_HOST', value: mcpHost }
            { name: 'MCP_PROVIDER_BEARER', secretRef: 'provider-bearer' }
          ]
          probes: [
            { type: 'Liveness', httpGet: { path: '/healthz', port: 8080 }, initialDelaySeconds: 10, periodSeconds: 15 }
            { type: 'Readiness', httpGet: { path: '/readyz', port: 8080 }, initialDelaySeconds: 5, periodSeconds: 10 }
            { type: 'Startup', httpGet: { path: '/readyz', port: 8080 }, initialDelaySeconds: 5, periodSeconds: 5, failureThreshold: 60 }
          ]
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 2
        rules: [{ name: 'http', http: { metadata: { concurrentRequests: '10' } } }]
      }
    }
  }
}
output mcpUrl string = 'https://${app.properties.configuration.ingress.fqdn}/mcp'
output appId string = app.id
