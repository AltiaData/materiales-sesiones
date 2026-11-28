targetScope = 'resourceGroup'
resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = { name: 'mallorcamcpgpkxgdo2dxo7s' }
resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = { name: 'cog-47pfytwexb54e' }
resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' existing = {
  parent: account
  name: 'mallorca-demo'
}
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = { name: 'kv-mcp-gpkxgdo2dxo7s' }
resource bearer 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = { parent: vault, name: 'atencion-adapter-bearer' }
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-atencion-adapter'
  location: 'westeurope'
  tags: { application: 'mallorca-unity-gateway', component: 'atencion-agent-mcp' }
}
resource pull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, identity.id, 'AcrPull')
  scope: registry
  properties: { principalId: identity.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d') }
}
resource consumer 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(project.id, identity.id, 'FoundryAgentConsumer')
  scope: project
  properties: { principalId: identity.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'eed3b665-ab3a-47b6-8f48-c9382fb1dad6') }
}
resource bearerRead 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(bearer.id, identity.id, 'KeyVaultSecretsUser')
  scope: bearer
  properties: { principalId: identity.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6') }
}
output identityId string = identity.id
output identityClientId string = identity.properties.clientId
output identityPrincipalId string = identity.properties.principalId
