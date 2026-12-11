resource "random_id" "this" {
  byte_length = 2
}

resource "random_pet" "this" {
  length    = 1
  separator = ""
}

locals {
  resource_name        = "${random_pet.this.id}-${random_id.this.dec}"
  authorized_ip_ranges = ["${chomp(data.http.myip.response_body)}/32"]
  environment_type     = "dev"
  location             = var.region
  tags                 = var.tags
  model_format          = ""
  model_name            = ""
  model_version         = "1"
  model_sku             = ""
  model_capacity        = 10
}

resource "azurerm_resource_group" "this" {
  name     = "${local.resource_name}_rg"
  location = local.location

  tags = {
    Application = local.tags
    Components  = "Foundry; Storage; Users"
    Environment = local.environment_type
  }
}

