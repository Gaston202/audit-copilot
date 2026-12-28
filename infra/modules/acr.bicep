// Azure Container Registry — the private registry that holds our two images
// (itgc-api, itgc-web). We use a managed identity to pull (AcrPull), never the
// admin username/password, so `adminUserEnabled` stays false.
//
// ACR names are GLOBAL (a DNS name ending in .azurecr.io), 5-50 chars, lowercase
// alphanumerics only (no hyphens). main.bicep passes a name that already embeds a
// uniqueness token so redeploys are stable.

@description('Globally-unique, lowercase, alphanumeric ACR name (5-50 chars).')
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object = {}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: 'Basic'
  }
  properties: {
    // Admin user OFF — we authenticate with managed identities, not admin creds.
    adminUserEnabled: false
  }
}

// The login server is what we tag images with (e.g. acritgcdevabc12.azurecr.io)
// and what the containerapp `registries[].server` points at.
output loginServer string = acr.properties.loginServer
output id string = acr.id
output name string = acr.name