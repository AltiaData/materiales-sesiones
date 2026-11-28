targetScope = 'resourceGroup'

param location string = 'westeurope'
param registryName string = 'mallorcamcpgpkxgdo2dxo7s'
param vaultName string = 'kv-mcp-gpkxgdo2dxo7s'

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = { name: registryName }
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = { name: vaultName }
resource gatewaySecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = {
  parent: vault
  name: 'portal-gateway-client-secret'
}
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-mallorca-portal'
  location: location
  tags: { application: 'mallorca-unity-gateway', component: 'demo-portal' }
}
resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, identity.id, 'AcrPull')
  scope: registry
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')
  }
}
// ACA resolves only the portal's Databricks OAuth secret, never agent credentials.
resource gatewaySecretRead 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(gatewaySecret.id, identity.id, 'GatewaySecretRead')
  scope: gatewaySecret
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')
  }
}
output identityId string = identity.id
output identityClientId string = identity.properties.clientId
output identityPrincipalId string = identity.properties.principalId
output gatewaySecretId string = gatewaySecret.id
