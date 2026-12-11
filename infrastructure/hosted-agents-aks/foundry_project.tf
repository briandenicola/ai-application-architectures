resource "azapi_resource" "project" {
  type      = "Microsoft.CognitiveServices/accounts/projects@2026-09-01"
  name      = "${local.resource_name}-project"
  parent_id = azapi_resource.foundry.id
  location  = local.location
  body = {
    identity   = { type = "SystemAssigned" }
    properties = { displayName = "AKS hosted inventory assistant" }
  }
  response_export_values = ["identity.principalId", "properties.endpoints"]
}