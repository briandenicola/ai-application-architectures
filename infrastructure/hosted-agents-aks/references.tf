data "http" "myip" {
  url = "https://checkip.amazonaws.com/"

  lifecycle {
    postcondition {
      condition     = self.status_code == 200 && can(cidrnetmask("${chomp(self.response_body)}/32"))
      error_message = "Public IPv4 discovery failed; refusing to configure API access."
    }
  }
}

data "azurerm_client_config" "current" {}

data "azapi_client_config" "current" {}

data "azapi_resource_list" "models" {
  type                   = "Microsoft.CognitiveServices/locations/models@2025-06-01"
  parent_id              = "${data.azapi_client_config.current.subscription_resource_id}/providers/Microsoft.CognitiveServices/locations/${local.location}"
  response_export_values = ["value"]
}