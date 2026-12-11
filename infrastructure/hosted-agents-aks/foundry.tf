resource "azapi_resource" "foundry" {
  type                      = "Microsoft.CognitiveServices/accounts@2026-11-15-preview"
  name                      = "${local.resource_name}-foundry"
  parent_id                 = azurerm_resource_group.this.id
  location                  = local.location
  schema_validation_enabled = false
  tags                      = local.tags
  body = {
    kind     = "AIServices"
    sku      = { name = "S0" }
    identity = { type = "SystemAssigned" }
    properties = {
      allowProjectManagement = true
      disableLocalAuth       = true
      customSubDomainName    = "${local.resource_name}-foundry"
      publicNetworkAccess    = "Enabled"
      agentHostingConfigurations = [{
        name                                = "aks"
        hostingType                         = "ManagedCluster"
        clusterResourceId                   = module.cluster.AKS_CLUSTER_ID
        hostingManagementIdentityResourceId = azurerm_user_assigned_identity.hosting.id
        workloadIdentityResourceId          = azurerm_user_assigned_identity.workload.id
        storageAccountResourceId            = azurerm_storage_account.sessions.id
      }]
    }
  }
  depends_on = [
    azurerm_kubernetes_cluster_node_pool.sandbox,
    azurerm_role_assignment.hosting_cluster,
    azurerm_role_assignment.hosting_federation,
    azurerm_role_assignment.workload_storage,
    azurerm_network_security_rule.foundry
  ]
}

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

resource "azurerm_role_assignment" "project_model" {
  scope                = azapi_resource.foundry.id
  role_definition_name = "Foundry User"
  principal_id         = azapi_resource.project.output.identity.principalId
}

resource "azurerm_role_assignment" "operator_project" {
  scope                = azapi_resource.project.id
  role_definition_name = "Foundry Project Manager"
  principal_id         = data.azurerm_client_config.current.object_id
}

resource "azurerm_role_assignment" "project_pull" {
  scope                = azurerm_container_registry.this.id
  role_definition_name = "AcrPull"
  principal_id         = azapi_resource.project.output.identity.principalId
}

resource "azapi_resource" "registry_connection" {
  type      = "Microsoft.CognitiveServices/accounts/projects/connections@2026-09-01"
  name      = "container-registry"
  parent_id = azapi_resource.project.id
  body = {
    properties = {
      category      = "ContainerRegistry"
      authType      = "ManagedIdentity"
      target        = azurerm_container_registry.this.login_server
      isSharedToAll = false
      credentials = {
        clientId   = azapi_resource.project.output.identity.principalId
        resourceId = azurerm_container_registry.this.id
      }
      metadata = {
        ApiType    = "Azure"
        ResourceId = azurerm_container_registry.this.id
      }
    }
  }
}

resource "azapi_resource" "model" {
  type      = "Microsoft.CognitiveServices/accounts/deployments@2026-09-01"
  name      = "demo-model"
  parent_id = azapi_resource.foundry.id
  body = {
    sku = {
      name     = local.model_sku
      capacity = local.model_capacity
    }
    properties = {
      model = {
        format  = "OpenAI"
        name    = local.model_name
        version = local.model_version
      }
      versionUpgradeOption = "OnceCurrentVersionExpired"
    }
  }
  lifecycle {
    precondition {
      condition     = local.model_version != null
      error_message = "No deployable gpt-5.5-mini GlobalStandard version was returned for this subscription/region. Run task models to inspect availability; no substitute model is selected."
    }
  }
}
