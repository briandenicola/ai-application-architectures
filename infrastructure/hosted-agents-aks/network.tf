resource "azurerm_subnet" "inventory" {
  name                            = "inventory-api"
  resource_group_name             = module.cluster.AKS_RESOURCE_GROUP
  virtual_network_name            = module.cluster.VNET_NAME
  address_prefixes                = [cidrsubnet(module.cluster.VNET_CIDR, 8, 2)]
  default_outbound_access_enabled = false
}

resource "azurerm_network_security_rule" "foundry" {
  name                        = "FoundryRouterHttps"
  priority                    = 200
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  destination_port_range      = "443"
  source_address_prefix       = contains(["eastus2", "swedencentral"], local.location) ? "AzureCloud" : "AzureMachineLearning"
  destination_address_prefix  = "*"
  resource_group_name         = module.cluster.AKS_RESOURCE_GROUP
  network_security_group_name = module.cluster.AKS_NSG_NAME
}
