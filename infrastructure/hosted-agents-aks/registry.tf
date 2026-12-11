resource "azurerm_container_registry" "this" {
  name                                         = "${replace(local.resource_name, "-", "")}acr"
  resource_group_name                          = azurerm_resource_group.this.name
  location                                     = local.location
  sku                                          = "Basic"
  admin_enabled                                = false
  anonymous_pull_enabled                       = false
  azuread_authentication_as_arm_policy_enabled = true
  tags                                         = local.tags
}
