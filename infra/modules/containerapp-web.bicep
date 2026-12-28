// Web container app — runs the Next.js frontend (standalone server.js) from an
// ACR image.
//
// Key design points:
//   - System-assigned managed identity, used ONLY to pull the image from ACR.
//     The web app holds no secrets — it talks to the API over HTTPS through its
//     runtime BACKEND_URL env var (read per-request by the /api route handler).
//   - BACKEND_URL is a plain env var (a public ACA HTTPS URL), NOT a Key Vault
//     reference, because it is not a secret. It is read at runtime, so the same
//     image works in any environment without rebuilding.
//   - min=1 (warm) to avoid the Next.js cold-start lag on first hit
//     (spec §12 mitigation). max=3 caps spend.
//   - External HTTPS ingress on port 3000.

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

@description('Public HTTPS URL of the API container app, proxied same-origin by /api.')
param backendUrl string

@description('Container port the Next.js server listens on.')
param webPort int = 3000

@description('Resource tags.')
param tags object = {}

var imageName = '${acrLoginServer}/itgc-web:${imageTag}'

resource acrExisting 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = {
  name: acrName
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
        targetPort: webPort
        transport: 'http'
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
          identity: 'system'
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'web'
          image: imageName
          env: [
            // Runtime env read by /api/[...path]/route.ts per-request. Plain
            // value (public URL) — not a secret, so no Key Vault reference.
            { name: 'BACKEND_URL', value: backendUrl }
            { name: 'PORT', value: string(webPort) }
            { name: 'NODE_ENV', value: 'production' }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: { path: '/', port: webPort }
              initialDelaySeconds: 10
              periodSeconds: 30
              timeoutSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: { path: '/', port: webPort }
              initialDelaySeconds: 5
              periodSeconds: 15
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 3
        rules: [
          {
            name: 'http-concurrency'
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

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: acrExisting
  // name must be start-computable — base it on app.id, not the runtime principalId.
  name: guid(app.id, acrExisting.id, 'AcrPull')
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

output url string = 'https://${app.properties.configuration.ingress.fqdn}'