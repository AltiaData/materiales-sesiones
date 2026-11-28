targetScope = 'resourceGroup'
param vaultName string
param identityName string = 'id-mallorca-mcp'
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = { name: vaultName }
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = { name: identityName }
resource backendSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = {
  parent: vault
  name: 'backend-db-client-secret'
}
resource bearerSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = {
  parent: vault
  name: 'provider-bearer'
}
resource backendRead 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(backendSecret.id, identity.id, 'KeyVaultSecretsUser')
  scope: backendSecret
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')
  }
}
resource bearerRead 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(bearerSecret.id, identity.id, 'KeyVaultSecretsUser')
  scope: bearerSecret
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')
  }
}
