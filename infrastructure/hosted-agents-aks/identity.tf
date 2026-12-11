resource "azurerm_user_assigned_identity" "hosting" {
  name                = "${local.resource_name}-hosting-identity"
  resource_group_name = azurerm_resource_group.this.name
  location            = local.location
  tags                = local.tags
}

resource "azurerm_user_assigned_identity" "workload" {
  name                = "${local.resource_name}-workload-identity"
  resource_group_name = azurerm_resource_group.this.name
  location            = local.location
  tags                = local.tags
}