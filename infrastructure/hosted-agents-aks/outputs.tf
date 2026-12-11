output "AKS_RESOURCE_GROUP" {
  description = "Resource group containing the cluster"
  value       = module.cluster.AKS_RESOURCE_GROUP
  sensitive   = false
}

output "AKS_CLUSTER_NAME" {
  description = "AKS cluster name"
  value       = module.cluster.AKS_CLUSTER_NAME
  sensitive   = false
}

output "AKS_CLUSTER_ID" {
  description = "AKS resource ID"
  value       = module.cluster.AKS_CLUSTER_ID
  sensitive   = false
}

output "AKS_OIDC_ISSUER_URL" {
  description = "OIDC issuer for workload identity federation"
  value       = module.cluster.AKS_OIDC_ISSUER_URL
}

output "platform" {
  description = "Nonsecret deployment conventions consumed directly by Task and the agent Terraform root."
  value = {
    subscription_id  = data.azurerm_client_config.current.subscription_id
    tenant_id        = data.azurerm_client_config.current.tenant_id
    location         = local.location
    resource_group   = module.cluster.AKS_RESOURCE_GROUP
    cluster_name     = module.cluster.AKS_CLUSTER_NAME
    cluster_id       = module.cluster.AKS_CLUSTER_ID
    foundry_id       = azapi_resource.foundry.id
    project_id       = azapi_resource.project.id
    project_endpoint = local.project_endpoint
    registry_name    = azurerm_container_registry.this.name
    registry_server  = azurerm_container_registry.this.login_server
    model_deployment = azapi_resource.model.name
    model_version    = local.model_version
    api_ip           = local.api_ip
    api_subnet       = azurerm_subnet.inventory.name
    agent_name       = "aks-inventory-assistant"
  }
}
