terraform {
  required_version = ">= 1.7, < 2.0"
  required_providers {
    azapi = {
      source  = "Azure/azapi"
      version = ">= 2.9, < 3.0"
    }
  }
}

data "terraform_remote_state" "platform" {
  backend   = "local"
  workspace = terraform.workspace
  config = {
    path          = "${path.module}/../terraform.tfstate"
    workspace_dir = "${path.module}/../terraform.tfstate.d"
  }
}

locals {
  platform = data.terraform_remote_state.platform.outputs.platform
}

provider "azapi" {
  subscription_id            = local.platform.subscription_id
  skip_provider_registration = true
}

variable "image_uri" {
  type        = string
  description = "Agent image pinned to an immutable ACR digest."
  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.image_uri))
    error_message = "Supply an immutable image digest, not a mutable tag."
  }
}

resource "azapi_data_plane_resource" "agent" {
  type      = "Microsoft.Foundry/agents@v1"
  name      = local.platform.agent_name
  parent_id = trimprefix(trimsuffix(local.platform.project_endpoint, "/"), "https://")
  body = {
    name = local.platform.agent_name
    definition = {
      kind                    = "hosted"
      container_configuration = { image = var.image_uri }
      cpu                     = "0.5"
      memory                  = "1Gi"
      protocol_versions       = [{ protocol = "responses", version = "2.0.0" }]
      environment_variables = {
        PYTHONNOUSERSITE               = "1"
        FOUNDRY_PROJECT_ENDPOINT       = local.platform.project_endpoint
        AZURE_AI_MODEL_DEPLOYMENT_NAME = local.platform.model_deployment
        INVENTORY_API_URL              = "https://${local.platform.api_ip}"
      }

      session_configuration = { idle_timeout_seconds = 300 }
    }
  }
  response_export_values = ["versions.latest.version"]
}

output "agent_version" {
  value = tostring(azapi_data_plane_resource.agent.output.versions.latest.version)
}

output "agent_image" {
  value = var.image_uri
}
