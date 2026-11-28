targetScope = 'resourceGroup'

param vaultName string
param revenuePrincipalId string
param attentionPrincipalId string

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: vaultName
}
resource revenueSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = {
  parent: vault
  name: 'revenue-db-client-secret'
}
resource attentionSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = {
  parent: vault
  name: 'atencion-db-client-secret'
}
var secretsUser = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')

resource revenueAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(revenueSecret.id, revenuePrincipalId, 'SecretsUser')
  scope: revenueSecret
  properties: {
    principalId: revenuePrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: secretsUser
  }
}
resource attentionAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(attentionSecret.id, attentionPrincipalId, 'SecretsUser')
  scope: attentionSecret
  properties: {
    principalId: attentionPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: secretsUser
  }
}
