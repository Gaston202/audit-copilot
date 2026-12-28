// API container app — runs the FastAPI backend from an ACR image.
//
// Key design points:
//   - System-assigned managed identity: the app gets its own identity, used both
//     to pull the image from ACR and to read secrets from Key Vault. No stored
//     credentials anywhere.
//   - Secrets are Key Vault REFERENCES, not inline values. ACA fetches them at
//     revision start via the identity; the values never touch Bicep, the image,
//     or git. Each secret maps: keyVaultUrl -> local secret name -> env var.
//   - External HTTPS ingress on the app's own port (8000).
//   - Scale to zero when idle (min=0, max=3) with an HTTP-concurrency scale rule.
//   - Liveness + readiness probes reuse the existing /health endpoint.
//
// Role assignments are done HERE (scoped to the ACR and KV passed by name as
// `existing` resources) to break the circular dependency: keyvault.bicep does not
// need to know the app's identity, and the app module grants itself access.

@description('Container app name (lowercase, alphanumerics + hyphens, max 32).')
param name string

@description('Azure region.')
param location string

@description('Resource ID of the Container Apps Managed Environment to deploy into.')
param environmentId string

@description('ACR login server (e.g. acritgcdevabc12.azurecr.io).')
param acrLoginServer string

@description('ACR resource name — used to scope the AcrPull role assignment.')
param acrName string

@description('Image tag to deploy (e.g. a git sha or latest).')
param imageTag string

@description('Key Vault resource name — used to scope the Key Vault Secrets User role.')
param keyVaultName string

@description('Key Vault base URI (e.g. https://kv-itgc-dev.vault.azure.net/). Secret URLs are built as {uri}/secrets/<NAME>.')
param keyVaultUri string

@description('Container port the FastAPI app listens on.')
param apiPort int = 8000

@description('Resource tags.')
param tags object = {}

var imageName = '${acrLoginServer}/itgc-api:${imageTag}'
// Role definition GUIDs (Azure built-in roles):
//   AcrPull              = 7f951dda-4ed3-4680-a7ca-43fe172d538d
//   Key Vault Secrets User = 4633458b-17de-408a-b874-0445c86b69e6

// `existing` references let us scope role assignments to resources created in
// sibling modules without re-declaring them.
resource acrExisting 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = {
  name: acrName
}

resource kvExisting 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: name
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    environmentId: environmentId
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: apiPort
        transport: 'http'
        // ACA terminates TLS at the ingress; the hop inside the env is HTTP.
        allowInsecure: false
        traffic: [
          {
            weight: 100
            latestRevision: true
          }
        ]
      }
      registries: [
        {
          server: acrLoginServer
          // 'system' = use this app's system-assigned identity to pull the image.
          // (ACA accepts the system-assigned identity literal; verified at deploy.)
          identity: 'system'
        }
      ]
      secrets: [
        { name: 'database-url', identity: 'system', keyVaultUrl: '${keyVaultUri}/secrets/DATABASE-URL' }
        { name: 'ollama-base-url', identity: 'system', keyVaultUrl: '${keyVaultUri}/secrets/OLLAMA-BASE-URL' }
        { name: 'ollama-api-key', identity: 'system', keyVaultUrl: '${keyVaultUri}/secrets/OLLAMA-API-KEY' }
        { name: 'ollama-model', identity: 'system', keyVaultUrl: '${keyVaultUri}/secrets/OLLAMA-MODEL' }
        { name: 'cors-origins', identity: 'system', keyVaultUrl: '${keyVaultUri}/secrets/CORS-ORIGINS' }
        { name: 'redact-pii', identity: 'system', keyVaultUrl: '${keyVaultUri}/secrets/REDACT-PII' }
        { name: 'otel-connection-string', identity: 'system', keyVaultUrl: '${keyVaultUri}/secrets/OTEL-CONNECTION-STRING' }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: imageName
          // Each env var references a secret declared above by its local name.
          env: [
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'OLLAMA_BASE_URL', secretRef: 'ollama-base-url' }
            { name: 'OLLAMA_API_KEY', secretRef: 'ollama-api-key' }
            { name: 'OLLAMA_MODEL', secretRef: 'ollama-model' }
            { name: 'CORS_ORIGINS', secretRef: 'cors-origins' }
            { name: 'REDACT_PII', secretRef: 'redact-pii' }
            { name: 'OTEL_CONNECTION_STRING', secretRef: 'otel-connection-string' }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: { path: '/health', port: apiPort }
              initialDelaySeconds: 10
              periodSeconds: 30
              timeoutSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: { path: '/health', port: apiPort }
              initialDelaySeconds: 5
              periodSeconds: 15
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
          resources: {
            cpu: json('0.5')
            memory: '1.0Gi'
          }
        }
      ]
      scale: {
        // Scale to zero when idle (spec §10 cost control). max=3 caps spend.
        minReplicas: 0
        maxReplicas: 3
        rules: [
          {
            name: 'http-concurrency'
            // Built-in HTTP scale rule: spin up a replica when concurrent
            // in-flight requests exceed 100.
            http: {
              metadata: {
                concurrentRequests: '100'
              }
            }
          }
        ]
      }
    }
  }
}

// Grant the app's identity AcrPull on the ACR (so it can pull its own image).
// NOTE: the role-assignment `name` must be calculable at deployment START, but
// app.identity.principalId is only known AFTER the app is created. So we base
// the deterministic guid() on app.id (start-known) + the scope. The principalId
// in `properties` is fine — it is evaluated at runtime with an implicit
// dependency on the app resource.
resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: acrExisting
  name: guid(app.id, acrExisting.id, 'AcrPull')
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// Grant the app's identity Key Vault Secrets User on the KV (so it can read
// the secret values it references at revision start).
resource kvSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: kvExisting
  name: guid(app.id, kvExisting.id, 'KVSecretsUser')
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// The external HTTPS URL the app is served on (e.g. https://aca-itgc-api.<env>.westeurope.azurecontainerapps.io).
output url string = 'https://${app.properties.configuration.ingress.fqdn}'
output principalId string = app.identity.principalId