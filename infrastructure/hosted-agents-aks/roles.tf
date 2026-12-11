
resource "azurerm_role_assignment" "hosting_cluster" {
  for_each = toset([
    "Reader",
    "Kubernetes Extension Contributor",
    "Azure Kubernetes Service Cluster Admin Role",
    "Azure Kubernetes Service RBAC Cluster Admin"
  ])
  scope                = module.cluster.AKS_CLUSTER_ID
  role_definition_name = each.value
  principal_id         = azurerm_user_assigned_identity.hosting.principal_id
}

resource "azurerm_role_assignment" "kubelet_pull" {
  scope                = azurerm_container_registry.this.id
  role_definition_name = "AcrPull"
  principal_id         = module.cluster.AKS_KUBELET_PRINCIPAL_ID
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