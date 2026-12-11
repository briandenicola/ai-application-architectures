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
  tags = {
    Application = var.tags
    Environment = local.environment_type
  }
  project_endpoint = "https://${azapi_resource.foundry.name}.services.ai.azure.com/api/projects/${azapi_resource.project.name}"
  model_name       = "gpt-5.5-mini"
  model_sku        = "GlobalStandard"
  model_capacity   = 10
  model_versions = sort(distinct([
    for entry in data.azapi_resource_list.models.output.value : entry.model.version
    if(
      entry.model.format == "OpenAI" && entry.model.name == local.model_name
      && !contains(["Deprecated", "Deprecating"], try(entry.model.lifecycleStatus, ""))
      && contains([for sku in entry.model.skus : sku.name], local.model_sku)
    )
  ]))
  model_version = length(local.model_versions) > 0 ? reverse(local.model_versions)[0] : null
  api_ip        = cidrhost(azurerm_subnet.inventory.address_prefixes[0], 4)
}

resource "azurerm_resource_group" "this" {
  name     = "${local.resource_name}_rg"
  location = local.location

  tags = merge(local.tags, { Components = "Foundry; Storage; Registry" })
}

