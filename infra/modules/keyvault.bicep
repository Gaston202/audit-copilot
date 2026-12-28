// Key Vault holding the app's runtime secrets (DATABASE_URL, OLLAMA_*,
// CORS_ORIGINS, REDACT_PII, OTEL_CONNECTION_STRING).
//
// IMPORTANT (spec §5): Bicep only declares the vault and grants the app's
// identity the right to READ. The secret *values* are NEVER written here — the
// operator writes them out-of-band with `az keyvault secret set`. This keeps
// secret values out of git, out of the Bicep parameter file, and out of the
// deployment principal's day-to-day flow.
//
// We use RBAC data plane (enableRbacAuthorization: true) instead of legacy
// access policies. The app's system-assigned identity gets "Key Vault Secrets
// User" (granted in containerapp-api.bicep, scoped to this vault).

@description('Globally-unique vault name (3-24 chars, alphanumerics + hyphens, must start with a letter).')
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object = {}

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    sku: {
      family: 'A'
      name: 'standard'
    }
    // RBAC data plane — access controlled by Azure role assignments, not vault
    // access policies. The deploying principal still needs "Key Vault Secrets
    // Officer" to write secret values out-of-band.
    enableRbacAuthorization: true
    enableSoftDelete: true
    enablePurgeProtection: true
    tenantId: subscription().tenantId
  }
}

// The vaultUri (e.g. https://kv-itgc-dev-abc12.vault.azure.net/) is the base used
// by the containerapp's keyVaultUrl references: {vaultUri}/secrets/<NAME>.
// Azure returns vaultUri WITH a trailing slash, which would yield a double slash
// (//secrets) and ACA rejects that format. Strip the trailing slash here so
// every consumer can safely build '{uri}/secrets/<NAME>'.
//
// BCP329 ("value can be as small as -1") is a false positive: Azure always
// returns vaultUri non-empty with a trailing '/', so `sub(length(...), 1)` is
// always >= 0. Suppress the diagnostic on the next line.
#disable-next-line BCP329
output uri string = endsWith(kv.properties.vaultUri, '/') ? substring(kv.properties.vaultUri, 0, length(kv.properties.vaultUri) - 1) : kv.properties.vaultUri
output id string = kv.id
output name string = kv.name