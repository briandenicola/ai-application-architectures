resource "random_pet" "this" {
  length    = 1
  separator = ""
}

resource "random_id" "this" {
  byte_length = 2
}

locals {
  name        = "${random_pet.this.id}-${random_id.this.dec}"
  compact     = "${random_pet.this.id}${random_id.this.dec}"
  api_ip      = "10.42.1.4"
  api_role    = "Inventory.Read"
  api_role_id = "8194b2ef-5a9c-4c54-a017-6d3ad69da3cd"
  tags = {
    Application = "Foundry hosted agents on AKS"
    Environment = "demo"
  }
}

resource "azurerm_resource_group" "this" {
  name     = "${local.name}-ai_rg"
  location = var.location
  tags     = local.tags
}

resource "azurerm_virtual_network" "this" {
  name                = "${local.name}-network"
  location            = var.location
  resource_group_name = azurerm_resource_group.this.name
  address_space       = ["10.42.0.0/16"]
  tags                = local.tags
}

resource "azurerm_subnet" "nodes" {
  name                            = "nodes"
  resource_group_name             = azurerm_resource_group.this.name
  virtual_network_name            = azurerm_virtual_network.this.name
  address_prefixes                = ["10.42.0.0/24"]
  default_outbound_access_enabled = false
}

resource "azurerm_subnet" "api" {
  name                            = "internal-api"
  resource_group_name             = azurerm_resource_group.this.name
  virtual_network_name            = azurerm_virtual_network.this.name
  address_prefixes                = ["10.42.1.0/27"]
  default_outbound_access_enabled = false
}

resource "azurerm_network_security_group" "nodes" {
  name                = "${local.name}-nodes-nsg"
  location            = var.location
  resource_group_name = azurerm_resource_group.this.name
  tags                = local.tags
}

resource "azurerm_network_security_rule" "foundry" {
  name                        = "FoundryRouterHttps"
  priority                    = 200
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  destination_port_range      = "443"
  source_address_prefix       = contains(["eastus2", "swedencentral"], var.location) ? "AzureCloud" : "AzureMachineLearning"
  destination_address_prefix  = "*"
  resource_group_name         = azurerm_resource_group.this.name
  network_security_group_name = azurerm_network_security_group.nodes.name
}

resource "azurerm_subnet_network_security_group_association" "nodes" {
  subnet_id                 = azurerm_subnet.nodes.id
  network_security_group_id = azurerm_network_security_group.nodes.id
}

resource "azurerm_container_registry" "this" {
  name                          = "${local.compact}acr"
  resource_group_name           = azurerm_resource_group.this.name
  location                      = var.location
  sku                           = "Basic"
  admin_enabled                 = false
  anonymous_pull_enabled        = false
  authentication_as_arm_enabled = true
  tags                          = local.tags
}

resource "azuread_application" "api" {
  display_name     = "${local.name}-inventory-api"
  sign_in_audience = "AzureADMyOrg"
  owners           = [var.operator_object_id]
  api {
    requested_access_token_version = 2
  }
  app_role {
    allowed_member_types = ["Application"]
    description          = "Read the demo's synthetic inventory."
    display_name         = "Read synthetic inventory"
    enabled              = true
    id                   = local.api_role_id
    value                = local.api_role
  }
}

resource "azuread_application_identifier_uri" "api" {
  application_id = azuread_application.api.id
  identifier_uri = "api://${azuread_application.api.client_id}"
}

resource "azuread_service_principal" "api" {
  client_id                    = azuread_application.api.client_id
  app_role_assignment_required = true
  owners                       = [var.operator_object_id]
}
