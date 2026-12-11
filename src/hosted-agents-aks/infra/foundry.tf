resource "azurerm_user_assigned_identity" "hosting" {
  name                = "${local.name}-hosting-identity"
  resource_group_name = azurerm_resource_group.this.name
  location            = var.location
  tags                = local.tags
}

resource "azurerm_user_assigned_identity" "workload" {
  name                = "${local.name}-workload-identity"
  resource_group_name = azurerm_resource_group.this.name
  location            = var.location
  tags                = local.tags
}

resource "random_uuid" "storage" {}

resource "azurerm_storage_account" "sessions" {
  name                            = "${substr(replace(random_uuid.storage.result, "-", ""), 0, 22)}sa"
  resource_group_name             = azurerm_resource_group.this.name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  account_kind                    = "StorageV2"
  access_tier                     = "Hot"
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false
  allow_nested_items_to_be_public = false
  is_hns_enabled                  = false
  tags                            = local.tags
}

resource "azurerm_role_assignment" "hosting_cluster" {
  for_each = toset([
    "Reader",
    "Kubernetes Extension Contributor",
    "Azure Kubernetes Service Cluster Admin Role",
    "Azure Kubernetes Service RBAC Cluster Admin"
  ])
  scope                = azurerm_kubernetes_cluster.this.id
  role_definition_name = each.value
  principal_id         = azurerm_user_assigned_identity.hosting.principal_id
}

resource "azurerm_role_assignment" "hosting_federation" {
  scope                = azurerm_user_assigned_identity.workload.id
  role_definition_name = "Managed Identity Federated Identity Credential Contributor"
  principal_id         = azurerm_user_assigned_identity.hosting.principal_id
}

resource "azurerm_role_assignment" "workload_storage" {
  scope                = azurerm_storage_account.sessions.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.workload.principal_id
}

resource "azapi_resource" "foundry" {
  type                      = "Microsoft.CognitiveServices/accounts@2026-11-15-preview"
  name                      = "${local.name}-foundry"
  parent_id                 = azurerm_resource_group.this.id
  location                  = var.location
  schema_validation_enabled = false
  tags                      = local.tags
  body = {
    kind     = "AIServices"
    sku      = { name = "S0" }
    identity = { type = "SystemAssigned" }
    properties = {
      allowProjectManagement = true
      disableLocalAuth       = true
      customSubDomainName    = "${local.name}-foundry"
      publicNetworkAccess    = "Enabled"
      agentHostingConfigurations = [{
        name                                = "aks"
        hostingType                         = "ManagedCluster"
        clusterResourceId                   = azurerm_kubernetes_cluster.this.id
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
    azurerm_role_assignment.workload_storage
  ]
}

resource "azapi_resource" "project" {
  type      = "Microsoft.CognitiveServices/accounts/projects@2026-09-01"
  name      = "${local.name}-project"
  parent_id = azapi_resource.foundry.id
  location  = var.location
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
  principal_id         = var.operator_object_id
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
      authType      = "ProjectManagedIdentity"
      target        = azurerm_container_registry.this.login_server
      isSharedToAll = false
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
      name     = var.model_sku
      capacity = var.model_capacity
    }
    properties = {
      model = {
        format  = var.model_format
        name    = var.model_name
        version = var.model_version
      }
    }
  }
}
