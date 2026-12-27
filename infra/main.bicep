// Everything the public demo needs on Azure, in one resource group.
// Deploy it with infra/setup.py, which checks the subscription first.
param location string = resourceGroup().location
@description('First day of the month in which the budget started.')
param budgetStart string
@description('False for the first step, before the GitHub sign-in app exists.')
param withApp bool = false
param image string = ''
param githubClientId string = ''
@secure()
param githubClientSecret string = ''
@secure()
param signingKey string = ''
@description('Numeric ID of the GitHub user pufacz.')
param ownerId string = '5475751'
param siteUrl string = 'https://pufacz.github.io/memory-map/'
@description('GitHub puts the owner and repository IDs in this name. The README shows how to check it.')
param subjectPrefix string = 'repo:pufacz@5475751/memory-map@1513492252'

var appName = 'memory-map-api'
var apiUrl = 'https://${appName}.${environment.properties.defaultDomain}'

func role(id string) string => subscriptionResourceId('Microsoft.Authorization/roleDefinitions', id)
var blobContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var appsContributor = '358470bc-b998-42bd-ab17-a7e34c199c0f'
var identityOperator = 'f1a07417-d97a-45cb-824c-7a7467783830'

resource apiIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'memory-map-api'
  location: location
}

resource deployIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'memory-map-deploy'
  location: location
  resource github 'federatedIdentityCredentials' = {
    name: 'github-production'
    properties: {
      issuer: 'https://token.actions.githubusercontent.com'
      subject: '${subjectPrefix}:environment:production'
      audiences: ['api://AzureADTokenExchange']
    }
  }
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'memorymap${uniqueString(resourceGroup().id)}'
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
  resource blobs 'blobServices' = {
    name: 'default'
    properties: {
      isVersioningEnabled: true
      deleteRetentionPolicy: { enabled: true, days: 7 }
      containerDeleteRetentionPolicy: { enabled: true, days: 7 }
    }
    resource journal 'containers' = {
      name: 'journal'
      properties: { publicAccess: 'None' }
    }
  }
  resource cleanup 'managementPolicies' = {
    name: 'default'
    dependsOn: [blobs]
    properties: {
      policy: {
        rules: [
          {
            name: 'remove-old-versions'
            type: 'Lifecycle'
            enabled: true
            definition: {
              filters: { blobTypes: ['blockBlob'] }
              actions: { version: { delete: { daysAfterCreationGreaterThan: 7 } } }
            }
          }
        ]
      }
    }
  }
}

// The API can use this one container and nothing else.
resource apiStorage 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: storage::blobs::journal
  name: guid(storage.id, apiIdentity.id, blobContributor)
  properties: {
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: role(blobContributor)
  }
}

// No log destination, so there is no log storage to pay for. Live logs still work.
resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'memory-map'
  location: location
  properties: {
    workloadProfiles: [{ name: 'Consumption', workloadProfileType: 'Consumption' }]
  }
}

resource app 'Microsoft.App/containerApps@2024-03-01' = if (withApp) {
  name: appName
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${apiIdentity.id}': {} }
  }
  dependsOn: [apiStorage]
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: { external: true, targetPort: 8000, allowInsecure: false }
      secrets: [
        { name: 'github-client-secret', value: githubClientSecret }
        { name: 'signing-key', value: signingKey }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: image
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'MEMORY_SITE_URL', value: siteUrl }
            { name: 'MEMORY_API_URL', value: apiUrl }
            { name: 'MEMORY_OWNER_ID', value: ownerId }
            { name: 'MEMORY_GITHUB_CLIENT_ID', value: githubClientId }
            { name: 'MEMORY_GITHUB_CLIENT_SECRET', secretRef: 'github-client-secret' }
            { name: 'MEMORY_SIGNING_KEY', secretRef: 'signing-key' }
            { name: 'MEMORY_STORAGE_URL', value: '${storage.properties.primaryEndpoints.blob}journal' }
            { name: 'AZURE_CLIENT_ID', value: apiIdentity.properties.clientId }
          ]
          probes: [
            { type: 'Startup', httpGet: { path: '/health', port: 8000 }, periodSeconds: 6, failureThreshold: 10 }
            { type: 'Liveness', httpGet: { path: '/health', port: 8000 }, periodSeconds: 30, failureThreshold: 5 }
          ]
        }
      ]
      // More than one copy would work on different versions of the database.
      scale: { minReplicas: 0, maxReplicas: 1 }
    }
  }
}

resource deployApp 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (withApp) {
  scope: app
  name: guid(resourceGroup().id, deployIdentity.id, appsContributor)
  properties: {
    principalId: deployIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: role(appsContributor)
  }
}

// Updating an app that uses an identity needs the right to assign that identity.
resource deployUsesIdentity 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: apiIdentity
  name: guid(apiIdentity.id, deployIdentity.id, identityOperator)
  properties: {
    principalId: deployIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: role(identityOperator)
  }
}

resource budget 'Microsoft.Consumption/budgets@2023-11-01' = {
  name: 'memory-map'
  properties: {
    category: 'Cost'
    amount: 2
    timeGrain: 'Monthly'
    timePeriod: { startDate: budgetStart }
    notifications: {
      half: { enabled: true, operator: 'GreaterThan', threshold: 50, contactEmails: [], contactRoles: ['Owner'] }
      full: { enabled: true, operator: 'GreaterThan', threshold: 100, contactEmails: [], contactRoles: ['Owner'] }
    }
  }
}

output apiUrl string = apiUrl
output callbackUrl string = '${apiUrl}/auth/callback'
output deployClientId string = deployIdentity.properties.clientId
output tenantId string = tenant().tenantId
