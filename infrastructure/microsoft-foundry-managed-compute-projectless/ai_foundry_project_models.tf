resource "azapi_resource" "nemotron_managed_compute" {
  type                      = "Microsoft.CognitiveServices/accounts/managedComputeDeployments@2026-05-15-preview"
  name                      = "nvidia--nvidia-nemotron-3-nano-30b-a3b-fp8"
  parent_id                 = azapi_resource.ai_foundry.id
  schema_validation_enabled = false

  body = {
    sku = {
      name     = "GlobalManagedCompute"
      capacity = 1
    }
    properties = {
      model              = "azureml://registries/azure-huggingface/models/nvidia--nvidia-nemotron-3-nano-30b-a3b-fp8/versions/3"
    }
  }

  response_export_values = ["*"]

  timeouts {
    create = "60m"
    update = "60m"
    delete = "60m"
  }
}

resource "azapi_resource" "nemotron_managed_compute_2" {
  type                      = "Microsoft.CognitiveServices/accounts/managedComputeDeployments@2026-05-15-preview"
  name                      = "nemotron3-nano"
  parent_id                 = azapi_resource.ai_foundry.id
  schema_validation_enabled = false
  depends_on = [
   azapi_resource.nemotron_managed_compute
  ]
  body = {
    sku = {
      name     = "GlobalManagedCompute"
      capacity = 1
    }
    properties = {
      model              = "azureml://registries/azure-huggingface/models/nvidia--nvidia-nemotron-3.5-bolt-74b-a9b-bf16/versions/1"
      deploymentTemplate = "azureml://registries/azure-huggingface/deploymenttemplates/nvidia--nvidia-nemotron-3-5-bolt-74b-a9b-bf16--256k-nvidia-2xa100/labels/latest"
    }
  }

  response_export_values = ["*"]

  timeouts {
    create = "60m"
    update = "60m"
    delete = "60m"
  }
}
