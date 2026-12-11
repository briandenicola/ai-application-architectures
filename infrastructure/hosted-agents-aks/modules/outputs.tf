output "AKS_RESOURCE_GROUP" {
  value     = azurerm_resource_group.this.name
  sensitive = false
}

output "AKS_NODE_RG_NAME" {
  value     = local.aks_node_rg_name
  sensitive = true
}

output "AKS_CLUSTER_NAME" {
  value     = azurerm_kubernetes_cluster.this.name
  sensitive = false
}

output "AKS_CLUSTER_ID" {
  value     = azurerm_kubernetes_cluster.this.id
  sensitive = false
}

output "AKS_OIDC_ISSUER_URL" {
  value     = azurerm_kubernetes_cluster.this.oidc_issuer_url
  sensitive = false
}

output "ALB_SUBNET_ID" {
  value     = azurerm_subnet.alb.id
  sensitive = false
}

output "VNET_ID" {
  value     = azurerm_virtual_network.this.id
  sensitive = false
}

output "VNET_NAME" {
  value     = azurerm_virtual_network.this.name
  sensitive = false
}

output "VNET_CIDR" {
  value     = local.vnet_cidr
  sensitive = false
}

output "AKS_NODES_SUBNET_ID" {
  value = azurerm_subnet.nodes.id
}

output "AKS_NSG_NAME" {
  value = azurerm_network_security_group.this.name
}

output "AKS_KUBELET_PRINCIPAL_ID" {
  value = azurerm_user_assigned_identity.aks_kubelet_identity.principal_id
}

output "AKS_KUBERNETES_VERSION" {
  value = azurerm_kubernetes_cluster.this.current_kubernetes_version
}