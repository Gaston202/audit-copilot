// ITGC Testing & Evidence Collector — Azure infra (Tier A: ACA + Bicep).
// Deploys: ACR, Key Vault, Container Apps Managed Environment (with Log
// Analytics + Application Insights), and the two container apps (api, web).
//
// What this file does NOT do:
//   - It never writes secret VALUES (those go in Key Vault out-of-band).
//   - It never creates the GitHub OIDC identity (one-time operator setup).
// See infra/README.md for the one-time setup and the secret-writing steps.
//
// Re-running this template is safe and idempotent (Bicep is declarative).

@description('Short environment suffix used in resource names (e.g. dev, prod). Alphanumerics only — ACR names cannot contain hyphens.')
param envSuffix string

// NOTE: this subscription's "Allowed resource deployment regions" policy
// restricts to a European set (swedencentral, norwayeast, polandcentral,
// germanywestcentral, switzerlandnorth). westeurope/northeurope are NOT allowed.
// swedencentral keeps data in Europe (GDPR-adequate) and has full ACA/ACR/KV/App
// Insights availability. See infra/README.md.
@description('Azure region for all resources (must be on the subscription allowed-locations list).')
param location string = 'swedencentral'

@description('Image tag for the API container (pushed to ACR by the deploy workflow).')
param apiImageTag string = 'latest'

@description('Image tag for the web container (pushed to ACR by the deploy workflow).')
param webImageTag string = 'latest'

@description('Resource tags applied to every resource.')
param tags object = {
  project: 'itgc-audit'
  env: envSuffix
}

// Deterministic per (resource group, envSuffix) — keeps names stable across
// redeploys while still guaranteeing global uniqueness for ACR and KV.
var token = take(uniqueString(resourceGroup().id, envSuffix), 5)
var acrName = toLower('acritgc${envSuffix}${token}')
var keyVaultName = 'kv-itgc-${envSuffix}-${token}'
var caeName = 'cae-itgc-${envSuffix}'
var apiAppName = 'aca-itgc-api-${envSuffix}'
var webAppName = 'aca-itgc-web-${envSuffix}'

module acr 'modules/acr.bicep' = {
  name: 'acr-${envSuffix}'
  params: {
    name: acrName
    location: location
    tags: tags
  }
}

module keyvault 'modules/keyvault.bicep' = {
  name: 'keyvault-${envSuffix}'
  params: {
    name: keyVaultName
    location: location
    tags: tags
  }
}

module cae 'modules/cae.bicep' = {
  name: 'cae-${envSuffix}'
  params: {
    name: caeName
    location: location
    tags: tags
  }
}

// API app — needs ACR (pull image), KV (read secrets), and CAE (host).
module apiApp 'modules/containerapp-api.bicep' = {
  name: 'apiApp-${envSuffix}'
  params: {
    name: apiAppName
    location: location
    environmentId: cae.outputs.environmentId
    acrLoginServer: acr.outputs.loginServer
    acrName: acrName
    imageTag: apiImageTag
    keyVaultName: keyVaultName
    keyVaultUri: keyvault.outputs.uri
    tags: tags
  }
}

// Web app — needs ACR (pull image) and CAE (host). BACKEND_URL points at the
// API app's external HTTPS URL, proxied same-origin by the /api route handler.
module webApp 'modules/containerapp-web.bicep' = {
  name: 'webApp-${envSuffix}'
  params: {
    name: webAppName
    location: location
    environmentId: cae.outputs.environmentId
    acrLoginServer: acr.outputs.loginServer
    acrName: acrName
    imageTag: webImageTag
    backendUrl: apiApp.outputs.url
    tags: tags
  }
}

// Consumed by the deploy workflow (image push target) and the README.
output acrLoginServer string = acr.outputs.loginServer
// Consumed by the post-deploy smoke test and the README.
output apiUrl string = apiApp.outputs.url
output webUrl string = webApp.outputs.url
// Where the operator writes secret values out-of-band.
output keyVaultUri string = keyvault.outputs.uri
output keyVaultName string = keyVaultName
// The operator sets this into Key Vault as OTEL-CONNECTION-STRING (out-of-band).
output appInsightsConnectionString string = cae.outputs.appInsightsConnectionString
output acrName string = acrName
output caeName string = caeName