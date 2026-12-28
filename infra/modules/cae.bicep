// Container Apps Managed Environment (CAE) — the secure "sandbox" that hosts
// both container apps. It also wires up centralized logging (Log Analytics) and
// distributed tracing (Application Insights) for everything that runs inside it.
//
// We create three resources here:
//   1. Log Analytics Workspace (LAW) — where container stdout/stderr logs land.
//   2. Application Insights (workspace-based) — where OpenTelemetry traces land.
//      Its connection string is emitted as a deployment OUTPUT (NOT a Bicep-managed
//      secret) so the operator can set it into Key Vault as OTEL-CONNECTION-STRING
//      out-of-band — keeping Bicep entirely free of secret values.
//   3. The CAE itself, pointed at the LAW for app logs.

@description('Managed environment name (region-unique).')
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object = {}

var lawName = 'law-${name}'
var appiName = 'appi-${name}'

// 1) Log Analytics Workspace
resource law 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: lawName
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

// 2) Application Insights — workspace-based (recommended; stores data in the LAW).
resource appi 'Microsoft.Insights/components@2020-02-02' = {
  name: appiName
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: law.id
  }
}

// 3) Container Apps Managed Environment — streams logs to the LAW.
resource cae 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: law.properties.customerId
        sharedKey: law.listKeys().primarySharedKey
      }
    }
  }
}

output environmentId string = cae.id
output appInsightsConnectionString string = appi.properties.ConnectionString
output logAnalyticsCustomerId string = law.properties.customerId