output "platform" {
  description = "Nonsecret configuration consumed by the release stack and demo CLI."
  value = {
    subscription_id  = var.subscription_id
    tenant_id        = data.azurerm_client_config.current.tenant_id
    location         = var.location
    resource_group   = azurerm_resource_group.this.name
    cluster_name     = azurerm_kubernetes_cluster.this.name
    cluster_id       = azurerm_kubernetes_cluster.this.id
    foundry_id       = azapi_resource.foundry.id
    project_endpoint = "https://${azapi_resource.foundry.name}.services.ai.azure.com/api/projects/${azapi_resource.project.name}"
    registry_name    = azurerm_container_registry.this.name
    registry_server  = azurerm_container_registry.this.login_server
    model_deployment = azapi_resource.model.name
    api_ip           = local.api_ip
    api_subnet       = azurerm_subnet.api.name
    api_client_id    = azuread_application.api.client_id
    api_principal_id = azuread_service_principal.api.object_id
    api_role_id      = local.api_role_id
  }
}
